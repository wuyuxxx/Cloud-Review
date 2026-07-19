"""LLM API 适配器 — 基于角色的模型路由 + 动态并发控制。

角色分布策略：
  - analyzer (Agent1): qwen2.5:7b    - 维度提取，需要理解复杂文本结构
  - vision (Agent2):   minicpm-v:8b   - 多模态内容提取，视觉能力
  - evidence (Agent3): qwen2.5:7b     - 证据映射，语义映射能力
  - scorer (Agent4):   qwen2.5:1.5b   - 单维度评分，并行量大追求速度
  - judge (Agent5):    qwen2.5:7b     - 汇总裁判，核心决策
  - summary (Agent6):  qwen2.5:7b     - 多实验汇总，综合判断
  - detector:          qwen2.5:1.5b   - 实验检测，快速扫描

并发控制：
  - small (1.5B): 20 并发
  - medium (7B/8B): 8 并发
  - vision: 2 并发

故障降级：
  - 小模型失败 → 降级到中模型
  - 中模型失败 → 降级到其他中模型
"""
from abc import ABC, abstractmethod
import asyncio
import base64
import json
import logging
import re
from typing import Optional

import httpx

from app.core.models import (
    ContentExtraction,
    Dimension,
    DimensionScore,
    ImageAnalysis,
    Report,
    ReportType,
    Rubric,
    ScoreResult,
)
from app.core.config import (
    LLM_API_KEY,
    LLM_API_BASE_URL,
    ROLE_MODEL_MAP,
    MODEL_CAPABILITY,
    CONCURRENCY_CONFIG,
)
from app.llm.experiment import extract_experiment_window, normalize_experiment_number, regex_extract_experiments, CHINESE_DIGITS

logger = logging.getLogger("uvicorn")


class LLMAdapter(ABC):
    @abstractmethod
    async def parse_rubric(self, rubric_text: str, report_type: ReportType) -> Rubric: ...
    @abstractmethod
    async def score(self, report: Report, rubric: Rubric, report_type: ReportType) -> ScoreResult: ...


class RoleBasedAdapter(LLMAdapter):
    """基于角色的 LLM 适配器，支持动态模型路由和并发控制。"""

    def __init__(self):
        self.api_key = LLM_API_KEY
        self.base_url = LLM_API_BASE_URL.rstrip("/")
        self._semaphores: dict[str, asyncio.Semaphore] = {}

    def _get_semaphore(self, model: str) -> asyncio.Semaphore:
        """根据模型能力获取对应的信号量。"""
        capability = MODEL_CAPABILITY.get(model, "medium")
        if capability not in self._semaphores:
            concurrency = CONCURRENCY_CONFIG.get(capability, 8)
            self._semaphores[capability] = asyncio.Semaphore(concurrency)
        return self._semaphores[capability]

    def _get_model_by_role(self, role: str) -> str:
        """根据角色获取对应的模型。"""
        model = ROLE_MODEL_MAP.get(role)
        if not model:
            logger.warning(f"[Role] 未知角色 '{role}'，使用默认模型")
            model = ROLE_MODEL_MAP["judge"]
        logger.debug(f"[Role] {role} -> {model}")
        return model

    def _get_fallback_model(self, model: str) -> str:
        """获取降级模型。"""
        capability = MODEL_CAPABILITY.get(model, "medium")
        if capability == "small":
            return ROLE_MODEL_MAP["evidence"]
        return ROLE_MODEL_MAP["judge"]

    async def _chat_json(self, role: str, system: str, user: str,
                         timeout: int = 120) -> dict:
        """调用指定角色的模型，返回 JSON。自动重试和降级。"""
        model = self._get_model_by_role(role)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user})

        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 16384,
        }

        max_retries = 3
        last_err = None

        for attempt in range(max_retries):
            try:
                async with self._get_semaphore(model):
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        resp = await client.post(
                            f"{self.base_url}/chat/completions",
                            json=payload,
                            headers={
                                "Authorization": f"Bearer {self.api_key}",
                                "Content-Type": "application/json",
                            },
                        )
                        if resp.status_code == 429:
                            wait = min(5 * (attempt + 1), 30)
                            logger.warning(
                                "[%s] 429 rate limited attempt %d, waiting %ds",
                                model, attempt + 1, wait,
                            )
                            await asyncio.sleep(wait)
                            continue
                        resp.raise_for_status()
                        data = resp.json()
                        content = data["choices"][0]["message"]["content"]
                        if not content or not content.strip():
                            raise ValueError("empty response")

                        cleaned = re.sub(r'^```(?:json)?\s*|\s*```$', '', content.strip())
                        try:
                            return json.loads(cleaned)
                        except json.JSONDecodeError:
                            try:
                                m = re.search(r'\{.*\}', cleaned, re.DOTALL)
                                if m:
                                    return json.loads(m.group())
                            except json.JSONDecodeError:
                                pass
                            
                            try:
                                from json_repair import repair_json
                                repaired = repair_json(cleaned)
                                logger.info(f"[{model}] JSON 修复成功")
                                return json.loads(repaired)
                            except Exception as repair_err:
                                logger.warning(f"[{model}] JSON 修复失败: {repair_err}")
                                raise ValueError(f"non-JSON response: {content[:200]}")

            except Exception as e:
                last_err = e
                wait = 2**attempt
                logger.warning(
                    "[%s] _chat_json attempt %d failed: %s, retry in %ds",
                    model, attempt + 1, e, wait,
                )
                if attempt < max_retries - 1:
                    await asyncio.sleep(wait)

        logger.warning("[%s] 全部重试失败，尝试降级到 %s", model, self._get_fallback_model(model))
        fallback_model = self._get_fallback_model(model)
        if fallback_model != model:
            ROLE_MODEL_MAP[role] = fallback_model
            logger.info("[%s] 降级到 %s，重新调用", model, fallback_model)
            result = await self._chat_json(role, system, user, timeout)
            logger.info("[%s] 降级调用成功", fallback_model)
            return result

        raise RuntimeError(f"{model} _chat_json failed after {max_retries} retries: {last_err}")

    async def _chat_vision(
        self, user: str,
        images_base64: list[tuple[str, str]] | None = None,
        timeout: int = 180,
    ) -> str:
        """调用视觉模型（vision角色）。"""
        model = self._get_model_by_role("vision")
        content_parts = [{"type": "text", "text": user}]
        if images_base64:
            for b64, mime in images_base64:
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{b64}"},
                })

        messages = [{"role": "user", "content": content_parts}]

        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 2048,
        }

        max_retries = 3
        last_err = None

        async with self._get_semaphore(model):
            for attempt in range(max_retries):
                try:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        resp = await client.post(
                            f"{self.base_url}/chat/completions",
                            json=payload,
                            headers={
                                "Authorization": f"Bearer {self.api_key}",
                                "Content-Type": "application/json",
                            },
                        )
                        resp.raise_for_status()
                        data = resp.json()
                        content = data["choices"][0]["message"]["content"]
                        if content and content.strip():
                            return content
                        raise ValueError("empty response")
                except Exception as e:
                    last_err = e
                    wait = 2**attempt
                    logger.warning(
                        "[Vision] attempt %d failed: %s, retry in %ds",
                        attempt + 1, e, wait,
                    )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(wait)

        raise RuntimeError(f"Vision failed after {max_retries} retries: {last_err}")

    async def _chat_text(self, role: str, system: str, user: str,
                         timeout: int = 120) -> str:
        """调用文本模型（指定角色），返回纯文本。"""
        model = self._get_model_by_role(role)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user})

        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 16384,
        }

        max_retries = 3
        last_err = None

        async with self._get_semaphore(model):
            for attempt in range(max_retries):
                try:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        resp = await client.post(
                            f"{self.base_url}/chat/completions",
                            json=payload,
                            headers={
                                "Authorization": f"Bearer {self.api_key}",
                                "Content-Type": "application/json",
                            },
                        )
                        resp.raise_for_status()
                        data = resp.json()
                        content = data["choices"][0]["message"]["content"]
                        if content and content.strip():
                            return content
                        raise ValueError("empty response")
                except Exception as e:
                    last_err = e
                    wait = 2**attempt
                    logger.warning(
                        "[%s] _chat_text attempt %d failed: %s, retry in %ds",
                        model, attempt + 1, e, wait,
                    )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(wait)

        logger.warning("[%s] 降级到备用模型", model)
        fallback_model = self._get_fallback_model(model)
        if fallback_model != model:
            ROLE_MODEL_MAP[role] = fallback_model
            return await self._chat_text(role, system, user, timeout)

        raise RuntimeError(f"{model} _chat_text failed after {max_retries} retries: {last_err}")

    @staticmethod
    def _clean_text(raw: str) -> str:
        """去除文本中的噪声行（页码、水印等）。"""
        lines = raw.split("\n")
        cleaned = []
        seen_paragraphs: set[str] = set()
        noise_patterns = [
            re.compile(p) for p in [
                r"^\d{1,4}\s*/\s*\d{1,4}\s*$",
                r"^\d{1,4}\s*[oO][fF]\s*\d{1,4}\s*$",
                r"^[-–—]{2,}\s*\d+\s*[-–—]{2,}$",
                r"^\s*第\s*\d+\s*页\s*$",
                r"^\s*共\s*\d+\s*页\s*$",
                r"^\s*[©®™]",
                r"^[\s\-—=*_~]{3,}$",
            ]
        ]

        for line in lines:
            s = line.strip()
            if not s:
                continue
            if any(p.match(s) for p in noise_patterns):
                continue
            if re.match(r"^[\w+/=]{40,}$", s) and not re.search(r"[一-鿿]", s):
                continue
            if re.match(r"^[\w.+-]+@[\w.-]+\.\w{2,}$", s):
                continue
            para = s[:60]
            if para in seen_paragraphs:
                continue
            seen_paragraphs.add(para)
            cleaned.append(line.rstrip())

        result = "\n".join(cleaned)
        return result[:50000]

    async def parse_rubric(self, rubric_text: str, report_type: ReportType) -> Rubric:
        """Agent1: 维度提取 — 使用 analyzer 角色（qwen2.5:7b）。"""
        from app.llm.prompts import get_agent1_prompt
        prompt = get_agent1_prompt(rubric_text[:2000], report_type)
        try:
            data = await self._chat_json("analyzer", "", prompt)
            dims = []
            for d in data.get("dimensions", []):
                dims.append(Dimension(
                    name=d.get("name", ""),
                    weight=d.get("weight", 0),
                    criteria=d.get("criteria", ""),
                ))
            if len(dims) < 2:
                raise ValueError(f"提取到的维度不足: {len(dims)}")
            total = data.get("total_score", 100)
            return Rubric(dimensions=dims, total_score=total)
        except Exception as e:
            logger.error("[Analyzer] parse_rubric failed: %s", e)
            raise

    async def extract_content(self, report: Report, report_type: ReportType) -> dict:
        """Agent2: 多模态内容提取 — 使用 vision 角色（minicpm-v:8b）。"""
        from app.llm.prompts import get_agent2_prompt
        prompt = get_agent2_prompt(report_type)

        text_content = self._clean_text(report.text)
        text_block = f"文件名: {report.filename}\n\n报告全文:\n{text_content}"

        image_descriptions: list[dict] = []
        batch_size = 3

        for batch_start in range(0, len(report.images), batch_size):
            batch = report.images[batch_start:batch_start + batch_size]
            images_b64 = []
            for img in batch:
                try:
                    with open(img.path, "rb") as f:
                        b64 = base64.b64encode(f.read()).decode("utf-8")
                    images_b64.append((b64, img.mime_type or "image/png"))
                except Exception as e:
                    logger.warning("[Vision] skip image %s: %s", img.path, e)

            if not images_b64:
                continue

            img_prompt = (
                f"这是报告中的第 {batch_start + 1}-{batch_start + len(batch)} 张图片（共 {len(report.images)} 张）。"
                f"\n请用一句话概括每张图片的内容和类型（如：架构图、数据图表、代码截图、效果图）。"
                f"\n输出 JSON 格式：{{'images': [{{'index': 0, 'description': '...', 'type': '...'}}]}}"
            )

            try:
                raw = await self._chat_vision(img_prompt, images_base64=images_b64)
                if raw.strip().startswith("{"):
                    parsed = json.loads(raw)
                    for img_data in parsed.get("images", []):
                        img_data["index"] = batch_start + img_data.get("index", 0)
                        image_descriptions.append(img_data)
                else:
                    logger.warning("[Vision] batch %d returned non-JSON", batch_start)
            except Exception as e:
                logger.warning("[Vision] batch %d failed: %s", batch_start, e)

        image_summary = ""
        if image_descriptions:
            lines = [
                f"  图{d.get('index', i) + 1}: {d.get('description', '')} ({d.get('type', '截图')})"
                for i, d in enumerate(image_descriptions)
            ]
            image_summary = "报告中包含以下图片：\n" + "\n".join(lines)

        structured_prompt = (
            f"你是一个报告内容分析专家。请基于以下内容完成结构化提取。\n\n"
            f"{text_block}\n\n{image_summary}\n\n{prompt}"
        )

        return await self._chat_json("vision", "", structured_prompt)

    async def map_evidence(self, rubric: Rubric, extraction: dict,
                           report_type: ReportType) -> list[dict]:
        """Agent3: 证据映射 — 使用 evidence 角色（qwen2.5:7b）。"""
        from app.llm.prompts import get_agent3_prompt
        prompt = get_agent3_prompt(rubric, extraction, report_type)
        try:
            data = await self._chat_json("evidence", "", prompt)
            return data.get("mappings", [])
        except Exception as e:
            logger.error("[Evidence] map_evidence failed: %s", e)
            raise

    async def map_experiment_evidence(self, rubric: Rubric, extraction: dict,
                                      experiment_number: str,
                                      report_text: str,
                                      report_type: ReportType) -> list[dict]:
        """Agent3 变体：实验证据映射 — 使用 evidence 角色。"""
        from app.llm.prompts import get_agent3_experiment_prompt
        prompt = get_agent3_experiment_prompt(
            rubric, extraction, experiment_number, report_text, report_type,
        )
        try:
            data = await self._chat_json("evidence", "", prompt)
            return data.get("mappings", [])
        except Exception as e:
            logger.error("[Evidence] map_experiment_evidence (%s) failed: %s",
                         experiment_number, e)
            raise

    async def score_dimension(self, dim_name: str, max_score: float,
                              criteria: str, evidences: list,
                              support_level: str,
                              report_type: ReportType) -> dict:
        """Agent4: 单维度评分 — 使用 scorer 角色（qwen2.5:1.5b），快速并行。"""
        from app.llm.prompts import get_agent4_prompt
        prompt = get_agent4_prompt(
            dim_name, max_score, criteria, evidences, support_level, report_type,
        )
        try:
            data = await self._chat_json("scorer", "", prompt)
            return {
                "dimension": dim_name,
                "score": float(data.get("score", 0)),
                "max_score": max_score,
                "reason": data.get("reason", ""),
            }
        except Exception as e:
            logger.error("[Scorer] score_dimension '%s' failed: %s", dim_name, e)
            return {
                "dimension": dim_name,
                "score": 0.0,
                "max_score": max_score,
                "reason": f"评分异常（{str(e)[:100]}）",
                "error": str(e)[:200],
            }

    async def judge(self, student_id: str, filename: str,
                    dim_scores: list[dict], total_max: float,
                    text_summary: str, image_summary: str,
                    report_type: ReportType) -> ScoreResult:
        """Agent5: 汇总裁判 — 使用 judge 角色（qwen2.5:7b），核心决策。"""
        from app.llm.prompts import get_agent5_prompt
        prompt = get_agent5_prompt(
            student_id, filename, dim_scores, total_max,
            text_summary, image_summary, report_type,
        )
        try:
            data = await self._chat_json("judge", "", prompt)
            dim_scores_out = []
            for ds in data.get("dimension_scores", []):
                dim_scores_out.append(DimensionScore(
                    dimension=ds.get("dimension", ""),
                    score=float(ds.get("score", 0)),
                    max_score=float(ds.get("max_score", 0)),
                    reason=ds.get("reason", ""),
                ))
            return ScoreResult(
                student_id=student_id,
                student_name=student_id,
                filename=filename,
                dimension_scores=dim_scores_out or dim_scores,
                total_score=float(data.get("total_score", 0)),
                total_max=total_max,
                summary_comment=data.get("summary_comment", ""),
            )
        except Exception as e:
            logger.error("[Judge] failed: %s", e)
            return ScoreResult(
                student_id=student_id,
                filename=filename,
                dimension_scores=[DimensionScore(**s) for s in dim_scores],
                total_max=total_max,
                summary_comment=f"汇总裁判异常（{str(e)[:100]}），已直接汇总各维度分数。",
            )

    async def judge_experiment(self, experiment_number: str,
                               dim_scores: list[dict], total_max: float,
                               report_text: str,
                               report_type: ReportType) -> dict:
        """Agent5 变体：实验级汇总裁判 — 使用 judge 角色。"""
        from app.llm.prompts import get_agent5_experiment_prompt
        prompt = get_agent5_experiment_prompt(
            experiment_number, dim_scores, total_max, report_text, report_type,
        )
        try:
            data = await self._chat_json("judge", "", prompt)
            return data
        except Exception as e:
            logger.warning("[Judge] judge_experiment (%s) failed: %s",
                           experiment_number, e)
            return {
                "total_score": sum(s.get("score", 0) for s in dim_scores),
                "summary_comment": f"({experiment_number}汇总裁判异常)",
                "dimension_scores": dim_scores,
            }

    async def detect_experiments(self, report_text: str) -> list[str]:
        """双线路实验检测（正则 + 专用 LLM）— 使用 detector 角色（qwen2.5:1.5b）。"""
        from app.llm.prompts import get_detect_experiments_prompt

        regex_nums = regex_extract_experiments(report_text)
        logger.info("[Detect] regex found: %s", regex_nums)

        try:
            llm_prompt = get_detect_experiments_prompt()
            llm_result = await self._chat_json(
                "detector", "",
                f"{llm_prompt}\n\n【报告全文】\n{report_text[:15000]}",
            )
            llm_nums = llm_result.get("experiment_numbers", [])
            if not isinstance(llm_nums, list):
                llm_nums = []
            llm_nums = [normalize_experiment_number(n) for n in llm_nums]
            logger.info("[Detect] LLM found: %s", llm_nums)
        except Exception as e:
            logger.warning("[Detect] LLM failed: %s", e)
            llm_nums = []

        combined = list(dict.fromkeys(regex_nums + llm_nums))
        if not combined:
            fallback = re.findall(
                rf"实验[\s]{{0,3}}?[{CHINESE_DIGITS}\d]", report_text,
            )
            fallback = [
                normalize_experiment_number(re.sub(r"\s+", "", m))
                for m in fallback if m
            ]
            if not fallback:
                for marker in [f"[{CHINESE_DIGITS}]", "[123456789]"]:
                    chapter_nums = re.findall(
                        rf"({marker})[、．\s]\s*(?:实验|实验目的|实验内容)", report_text,
                    )
                    if not chapter_nums:
                        chapter_nums = re.findall(
                            rf"(?:实验|实验目的|实验内容)\s*[：:（(]?\s*({marker})",
                            report_text,
                        )
                    if chapter_nums:
                        fallback = [
                            normalize_experiment_number(f"实验{cn}")
                            for cn in chapter_nums if cn.strip()
                        ]
                        break
            combined = list(dict.fromkeys(fallback))

        logger.info("[Detect] union result: %s", combined)
        return combined

    async def parse_project_format(self, report_text: str) -> dict:
        """项目报告格式拆解：提取标题层级、章节结构、参考文献格式等。"""
        system_prompt = """你是一个专业的项目报告格式分析专家。请分析以下报告的格式结构，提取关键信息。

分析内容包括：
1. 标题层级结构（章节标题列表）
2. 是否包含摘要/引言
3. 是否包含正文（问题描述、方案设计、实现过程等）
4. 是否包含参考文献
5. 是否包含附录
6. 格式规范程度（良好/一般/较差）

请严格按照以下JSON格式返回：
{
  "has_abstract": true/false,
  "has_introduction": true/false,
  "has_main_body": true/false,
  "has_conclusion": true/false,
  "has_references": true/false,
  "has_appendix": true/false,
  "chapter_count": 章节数量,
  "format_score": 0-100之间的格式评分,
  "format_comments": "格式分析评论"
}"""

        try:
            result = await self._chat_json(
                "analyzer", system_prompt,
                f"请分析以下项目报告的格式结构：\n\n【报告内容】\n{report_text[:8000]}",
            )
            if not isinstance(result, dict):
                result = {}
            return {
                "has_abstract": result.get("has_abstract", False),
                "has_introduction": result.get("has_introduction", False),
                "has_main_body": result.get("has_main_body", False),
                "has_conclusion": result.get("has_conclusion", False),
                "has_references": result.get("has_references", False),
                "has_appendix": result.get("has_appendix", False),
                "chapter_count": result.get("chapter_count", 0),
                "format_score": result.get("format_score", 0),
                "format_comments": result.get("format_comments", ""),
            }
        except Exception as e:
            logger.warning("[ParseFormat] failed: %s", e)
            return {
                "has_abstract": False,
                "has_introduction": False,
                "has_main_body": False,
                "has_conclusion": False,
                "has_references": False,
                "has_appendix": False,
                "chapter_count": 0,
                "format_score": 0,
                "format_comments": f"格式分析失败: {str(e)[:100]}",
            }

    async def summarize_multi_experiment(self, experiment_scores: list[dict],
                                         report_text: str, student_id: str,
                                         total_max: float) -> dict:
        """Agent6: 多实验汇总 — 使用 summary 角色（qwen2.5:7b）。"""
        from app.llm.prompts import get_agent6_summary_prompt
        prompt = get_agent6_summary_prompt(
            experiment_scores, report_text, student_id, total_max,
        )
        try:
            return await self._chat_json("summary", "", prompt)
        except Exception as e:
            logger.warning("[Summary] failed: %s", e)
            return {}

    async def score(self, report: Report, rubric: Rubric,
                    report_type: ReportType) -> ScoreResult:
        """兼容旧接口：调用 AgentOrchestrator。"""
        from app.services.agent_orchestrator import AgentOrchestrator
        orchestrator = AgentOrchestrator(self)
        return await orchestrator.score_single(report, rubric, report_type)


def get_llm_adapter() -> RoleBasedAdapter:
    """返回基于角色的 LLM 适配器实例。"""
    return RoleBasedAdapter()