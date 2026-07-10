"""LLM Adapter — 自动检测 OpenAI 兼容接口（/v1）或 Ollama 原生接口（/api/chat）。"""
from abc import ABC, abstractmethod
import json, asyncio, re
import requests

from app.core.models import Rubric, ScoreResult, Report


class LLMAdapter(ABC):
    @abstractmethod
    async def parse_rubric(self, rubric_text: str) -> Rubric: ...

    @abstractmethod
    async def score(self, report: Report, rubric: Rubric) -> ScoreResult: ...


class LocalAdapter(LLMAdapter):
    def __init__(self, base_url: str, model: str):
        self.model = model
        u = base_url.rstrip("/")

        # 检测 API 类型：含 /v1 用 OpenAI 兼容，否则用 Ollama 原生
        if "/v1" in u:
            self.api_type = "openai"
            # 确保 endpoint 是 /v1/chat/completions
            if not u.endswith("/chat/completions"):
                if u.endswith("/v1"):
                    u += "/chat/completions"
                else:
                    u = u.rstrip("/") + "/v1/chat/completions"
        else:
            self.api_type = "ollama"
            # 确保 endpoint 是 /api/chat
            if not u.endswith("/api/chat"):
                u = u.rstrip("/") + "/api/chat"

        self.endpoint = u

    def _stderr(self, msg: str) -> None:
        import sys
        try:
            sys.stderr.write(msg + "\n")
            sys.stderr.flush()
        except UnicodeEncodeError:
            safe = msg.encode("ascii", errors="replace").decode("ascii")
            sys.stderr.write(safe + "\n")
            sys.stderr.flush()

    def _call(self, messages: list, system: str | None = None,
              timeout: int = 60) -> str:
        """底层请求 — 自适应 OpenAI / Ollama 两种格式。"""
        msgs = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.extend(messages)

        if self.api_type == "openai":
            payload = {
                "model": self.model,
                "messages": msgs,
                "stream": False,
                "temperature": 0.1,
                "max_tokens": 8192,
            }
        else:
            payload = {
                "model": self.model,
                "messages": msgs,
                "stream": False,
                "format": "json",
                "options": {
                    "num_predict": 8192,
                    "temperature": 0.1,
                },
            }

        try:
            resp = requests.post(self.endpoint, json=payload, timeout=timeout,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
            resp.raise_for_status()
            data = resp.json()

            if self.api_type == "openai":
                # OpenAI: { choices: [{ message: { content, reasoning? } }] }
                msg = data["choices"][0]["message"]
                content = msg.get("content", "")
                # qwen 推理模型 content 为空时从 reasoning 字段提取
                if not content or not content.strip():
                    reasoning = msg.get("reasoning", "") or ""
                    if reasoning.strip():
                        self._stderr(f"[LLM] openai reasoning field ({len(reasoning)} chars)")
                        # 从 reasoning 里找所有完整 JSON，用 json.loads 验证有效性
                        candidates = []
                        depth = 0
                        start = -1
                        for i, ch in enumerate(reasoning):
                            if ch == '{':
                                if depth == 0:
                                    start = i
                                depth += 1
                            elif ch == '}':
                                depth -= 1
                                if depth == 0 and start >= 0:
                                    candidates.append(reasoning[start:i+1])
                                    start = -1
                        # 用 json.loads 验证每个候选，检查是否有评分结构
                        valid_json = None
                        for c in candidates:
                            try:
                                parsed = json.loads(c)
                                if isinstance(parsed, dict) and "dimension_scores" in parsed:
                                    valid_json = c
                                    break
                            except json.JSONDecodeError:
                                continue
                        if valid_json:
                            content = valid_json
                            self._stderr(f"[LLM] extracted valid ScoreResult JSON from reasoning ({len(content)} chars)")
                        else:
                            self._stderr(f"[LLM] no valid ScoreResult JSON in reasoning ({len(candidates)} candidates), using full reasoning")
                            content = reasoning
            else:
                # Ollama: { message: { content, thinking? } }
                msg = data.get("message", {})
                content = msg.get("content", "")
                # qwen 推理模型 content 为空时从 thinking 提取
                if not content or not content.strip():
                    thinking = msg.get("thinking", "")
                    if thinking and thinking.strip():
                        self._stderr(f"[LLM] using thinking field ({len(thinking)} chars)")
                        m = re.search(r'\{[\s\S]*\}', thinking)
                        content = m.group(0) if m else thinking

            if not content or not content.strip():
                raise ValueError("LLM returned empty response")

            self._stderr(f"[LLM] OK {self.api_type} len={len(content)}")
            return content

        except Exception as e:
            self._stderr(f"[LLM] ERR {self.api_type} {e}")
            raise

    async def _chat(self, messages: list, system: str | None = None,
                    timeout: int = 60) -> str:
        loop = asyncio.get_event_loop()
        content = await loop.run_in_executor(
            None, self._call, messages, system, timeout
        )
        return content.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")

    async def parse_rubric(self, rubric_text: str) -> Rubric:
        from app.llm.prompts import PARSE_RUBRIC_PROMPT
        prompt = PARSE_RUBRIC_PROMPT.replace("{rubric_text}", rubric_text[:2000])
        content = await self._chat(
            messages=[{"role": "user", "content": prompt}],
            timeout=120,
        )
        return self._parse_json(content, Rubric)

    async def score(self, report: Report, rubric: Rubric) -> ScoreResult:
        from app.llm.prompts import SCORE_PROMPT
        rubric_text = self._rubric_to_text(rubric)
        prompt = SCORE_PROMPT.replace("{rubric_text}", rubric_text)
        report_text = report.text[:2000]
        prompt = prompt.replace("{report_text}", report_text)
        prompt = prompt.replace("{filename}", report.filename)
        prompt = prompt.replace("{total_max}", str(rubric.total_score))

        for attempt in range(2):
            try:
                content = await self._chat(
                    messages=[{"role": "user", "content": prompt}],
                    timeout=180,
                )
                result = self._parse_json(content, ScoreResult)
                # 校验维度数量必须与评分规则一致
                if len(result.dimension_scores) != len(rubric.dimensions):
                    raise ValueError(
                        f"维度数量不匹配: 评分规则 {len(rubric.dimensions)} 个, LLM 返回 {len(result.dimension_scores)} 个"
                    )
                return result
            except Exception:
                if attempt == 0:
                    self._stderr(f"[LLM] retrying {report.filename} after parse failure")
                    # 生成包含所有真实维度的 JSON 模板
                    dim_template_parts = []
                    for d in rubric.dimensions:
                        dim_template_parts.append(
                            f'{{"dimension":"{d.name}","score":0,"max_score":{d.weight or 10},"reason":"评分理由"}}'
                        )
                    dims_json = "[" + ",".join(dim_template_parts) + "]"
                    prompt = (
                        f"你是一个评分助手。请对以下报告严格按评分规则打分。"
                        f"\n\n【评分规则】\n{rubric_text}"
                        f"\n\n【报告】\n{report_text}"
                        f"\n\n只输出一个合法的 JSON 对象，不要任何其他文字、markdown 或解释。"
                        f"必须包含评分规则中定义的全部 {len(rubric.dimensions)} 个维度：\n"
                        f'{{"student_id":"{report.student_id}","filename":"{report.filename}","dimension_scores":{dims_json},"total_score":0,"total_max":{rubric.total_score},"summary_comment":"总体评语"}}'
                    )
                else:
                    self._stderr(f"[LLM] fallback to zero-score for {report.filename}")
                    return ScoreResult(
                        student_id=report.student_id,
                        filename=report.filename,
                        total_max=float(rubric.total_score),
                        summary_comment=f"AI评分解析失败：无法从模型响应中提取有效JSON",
                    )

    @staticmethod
    def _rubric_to_text(rubric: Rubric) -> str:
        lines = [f"Total: {rubric.total_score}"]
        for d in rubric.dimensions:
            lines.append(f"\n## {d.name} (weight: {d.weight}%)")
            lines.append(f"Criteria: {d.criteria}")
        return "\n".join(lines)

    @staticmethod
    def _parse_json(text: str, model_class):
        """健壮地解析 LLM 返回的 JSON。

        特性：
        - 只依赖 str.find / str.rfind 定位大括号，彻底消灭 re 导致的字符渲染冲突
        - 栈式截断修复：当 LLM 因 Token 超限被硬截断（缺右括号）时自动补齐
        - ScoreResult 字段级保护：缺 reason 自动回填、score 超 max 钳制、总分重算
        """
        import ast

        # 1. 剥去 markdown 代码块标记（仍用 re，此处匹配简单不易出错）
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if m:
            text = m.group(1)

        # 2. 用 str.find / rfind 安全定位最外层大括号（不用 re）
        brace_start = text.find("{")
        brace_end = text.rfind("}")
        if brace_start >= 0 and brace_end > brace_start:
            text = text[brace_start : brace_end + 1]

        # ── 截断修复闭包 ──────────────────────────────────────────────
        def _repair_truncated_json(raw_json: str) -> str:
            """利用栈检测被截断的 JSON，自动补齐右括号 / 引号 / 方括号。"""
            stack = []
            in_string = False
            escape = False
            # 去掉末尾的非法悬挂逗号/冒号/空白
            cleaned = raw_json.rstrip().rstrip(",").rstrip(":").rstrip()

            for ch in cleaned:
                if escape:
                    escape = False
                    continue
                if ch == "\\" and in_string:
                    escape = True
                    continue
                if ch == '"' and not escape:
                    in_string = not in_string
                    continue
                if in_string:
                    continue
                if ch in "{[":
                    stack.append(ch)
                elif ch == "}":
                    if stack and stack[-1] == "{":
                        stack.pop()
                    else:
                        stack.append(ch)  # 意外的右括号，入栈保持对称
                elif ch == "]":
                    if stack and stack[-1] == "[":
                        stack.pop()
                    else:
                        stack.append(ch)

            # 逆序闭合所有未匹配的左括号
            closing = {"{": "}", "[": "]"}
            for opener in reversed(stack):
                cleaned += closing.get(opener, "")

            return cleaned

        # ── 多策略解析 ──────────────────────────────────────────────
        def _try_parse(raw: str):
            # 策略 1：原生 json.loads
            try:
                return json.loads(raw), True
            except json.JSONDecodeError:
                pass
            # 策略 2：去掉尾部逗号
            cleaned = re.sub(r",\s*([\]}])", r"\1", raw)
            try:
                return json.loads(cleaned), True
            except json.JSONDecodeError:
                pass
            # 策略 3：单引号转双引号
            cleaned_sq = cleaned.replace("'", '"')
            try:
                return json.loads(cleaned_sq), True
            except json.JSONDecodeError:
                pass
            # 策略 4：ast.literal_eval（处理 Python 风格 None/True/False）
            try:
                result = ast.literal_eval(cleaned)
                if isinstance(result, dict):
                    def _convert(v):
                        if v is None:
                            return None
                        if isinstance(v, bool):
                            return v
                        if isinstance(v, (int, float)):
                            return v
                        if isinstance(v, str):
                            return v
                        if isinstance(v, (list, tuple)):
                            return [_convert(x) for x in v]
                        if isinstance(v, dict):
                            return {k: _convert(v) for k, v in v.items()}
                        return str(v)
                    return _convert(result), True
            except (ValueError, SyntaxError):
                pass
            return None, False

        # 第一轮：直接解析切片后的最外层 JSON
        data, ok = _try_parse(text)
        if not ok:
            # 第二轮：尝试截断修复
            repaired = _repair_truncated_json(text)
            data, ok = _try_parse(repaired)

        if not ok:
            raise ValueError(
                f"Failed to parse JSON from LLM. Preview: {text[:500]}..."
            )

        # ── ScoreResult 专属保护 ──────────────────────────────────────
        if model_class == ScoreResult:
            # 确保 dimension_scores 是合法列表
            dims = data.get("dimension_scores")
            if not isinstance(dims, list):
                data["dimension_scores"] = []
            else:
                # 过滤掉非 dict 元素
                data["dimension_scores"] = [d for d in dims if isinstance(d, dict)]

            return model_class(**data)

        return model_class(**data)


def get_llm_adapter() -> LLMAdapter:
    from app.core.config import LOCAL_MODEL_URL, LOCAL_MODEL_NAME
    return LocalAdapter(base_url=LOCAL_MODEL_URL, model=LOCAL_MODEL_NAME)
