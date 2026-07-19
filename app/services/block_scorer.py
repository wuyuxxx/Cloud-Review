"""Block-level LangGraph scoring engine — Spec §3.4.

5-node graph:
  matcher → vision(conditional) / initial_scorer → deep_scorer(conditional) → arbiter(conditional) → END

Each block goes through dimension matching, initial scoring, optional deep scoring
by strict/lenient dual agents, and optional arbitration.
"""
import asyncio
import json
import logging
from typing import Any, Optional

import httpx

from app.core.config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    REDIS_HOST,
    REDIS_PORT,
    REDIS_DB,
    REDIS_PASSWORD,
    ZHIPU_API_KEY,
    ZHIPU_BASE_URL,
)
from app.core.models import BlockState
from app.services.database import get_blocks, update_block
from app.services.redis_client import (
    acquire_lock,
    get_checkpointer,
    set_block_state,
    set_batch_progress,
)

logger = logging.getLogger("uvicorn")

# ── 本地模型配置（Ollama，用户后续填入） ─────────────────────
OLLAMA_BASE_URL = "http://localhost:11434"
LLM_MATCHER = "qwen2.5:1.5b"
LLM_INITIAL = "qwen2.5:3b"
LLM_DEEP = "deepseek-chat"       # DeepSeek-V4-Flash 等效
LLM_ARBITER = "deepseek-chat"    # DeepSeek-V4-Flash 等效
LLM_VISION = "minicpm-v:8b"

DEEPSEEK_MODEL = "deepseek-chat"

# ── Prompt 模板 ───────────────────────────────────────────────

PROMPT_MATCHER = """你是一个报告维度匹配专家。请从以下维度列表中选择与文本内容最匹配的维度。

维度列表：
{dimensions_text}

文本内容：
{raw_text}

上下文（前文）：
{prev_context}

上下文（后文）：
{next_context}

请以 JSON 格式输出匹配结果，只输出 JSON：
{{"dimension_id": "Dxxx", "confidence": 0.xx}}

要求：
- confidence 在 0.0-1.0 之间
- 如果无法匹配任何维度，dimension_id 设为空字符串，confidence 设为 0.0"""


PROMPT_INITIAL_SCORER = """你是一个报告评分专家。请根据以下评分细则对文本进行评分。

维度：{dimension_name}
满分：{max_score}
评分细则：{criteria}

文本内容：
{raw_text}

请以 JSON 格式输出评分结果，只输出 JSON：
{{"score": 分数, "confidence": 0.xx}}

要求：
- score 在 0 到 {max_score} 之间
- confidence 在 0.0-1.0 之间
- 分数应为整数
- 如果文本与维度完全不匹配，score 设为 0"""


PROMPT_DEEP_STRICT = """你是一个严格的评分员。请仔细检查以下报告文本，重点关注缺失项和逻辑漏洞。

维度：{dimension_name}
满分：{max_score}
评分细则：{criteria}

文本内容：
{raw_text}

前文上下文：
{prev_context}

{vision_context}

请以 JSON 格式输出，只输出 JSON：
{{"score": 分数, "comment": "评语文本", "evidence": ["证据1", "证据2"]}}

要求：
- score 在 0 到 {max_score} 之间，倾向于严格扣分
- comment 指出缺失项和不足之处
- evidence 列出支持评分的文本证据片段（最多5条）"""


PROMPT_DEEP_LENIENT = """你是一个鼓励型评分员。请阅读以下报告文本，重点关注创新点和结构完整性。

维度：{dimension_name}
满分：{max_score}
评分细则：{criteria}

文本内容：
{raw_text}

前文上下文：
{prev_context}

{vision_context}

请以 JSON 格式输出，只输出 JSON：
{{"score": 分数, "comment": "评语文本", "evidence": ["证据1", "证据2"]}}

要求：
- score 在 0 到 {max_score} 之间，倾向于发掘亮点
- comment 指出优点和创新之处
- evidence 列出支持评分的文本证据片段（最多5条）"""


PROMPT_ARBITER = """你是一个评审委员会主席。以下是两位评审员对同一份报告文本的评分结果。

文本内容：
{raw_text}

严格评审员评分：
分数：{strict_score}
评语：{strict_comment}
证据：{strict_evidence}

鼓励评审员评分：
分数：{lenient_score}
评语：{lenient_comment}
证据：{lenient_evidence}

请给出最终裁决。以 JSON 格式输出，只输出 JSON：
{{"final_score": 最终分数, "final_comment": "综合评语", "final_evidence": ["综合证据1", "综合证据2"]}}

要求：
- final_score 在 {strict_score} 到 {lenient_score} 之间
- final_comment 综合两位评审员的观点
- final_evidence 列出最关键的证据（最多5条）"""


PROMPT_VISION = """请描述这张图片的核心内容，并提取关键数值（最多5个）。

输出 JSON 格式：
{{"description": "图片内容描述", "key_numbers": ["数值1", "数值2"]}}
只输出 JSON。"""


# ═══════════════════════════════════════════════════════════════
# 底层 LLM 调用
# ═══════════════════════════════════════════════════════════════

async def _call_ollama(model: str, prompt: str, timeout: int = 5) -> Optional[str]:
    """调用本地 Ollama 模型。

    Spec: 本地3秒超时，这里用传入的 timeout 参数控制。
    """
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json={"model": model, "prompt": prompt, "stream": False},
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("response", "")
    except Exception as e:
        logger.warning("[Ollama] %s call failed: %s", model, e)
        return None


async def _call_deepseek(system: str, user: str, timeout: int = 8) -> Optional[str]:
    """调用 DeepSeek API。

    Spec: 云端8秒超时。
    """
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{DEEPSEEK_BASE_URL}/chat/completions",
                json={
                    "model": DEEPSEEK_MODEL,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 4096,
                },
                headers={
                    "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                    "Content-Type": "application/json",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception as e:
        logger.warning("[DeepSeek] call failed: %s", e)
        return None


async def _call_vision(base64_image: str, timeout: int = 8) -> Optional[str]:
    """调用OpenAI视觉模型（minicpm-v:8b）。

    Spec: 云端8秒超时。
    """
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{ZHIPU_BASE_URL}/chat/completions",
                json={
                    "model": LLM_VISION,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": PROMPT_VISION},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:image/png;base64,{base64_image}"},
                                },
                            ],
                        }
                    ],
                    "temperature": 0.1,
                    "max_tokens": 1024,
                },
                headers={
                    "Authorization": f"Bearer {ZHIPU_API_KEY}",
                    "Content-Type": "application/json",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception as e:
        logger.warning("[Vision] vision call failed: %s", e)
        return None


def _extract_json(text: str) -> Optional[dict]:
    """从文本中提取 JSON 对象。"""
    if not text:
        return None
    import re
    cleaned = re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r'\{.*\}', cleaned, re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except json.JSONDecodeError:
                return None
    return None


# ═══════════════════════════════════════════════════════════════
# §3.4.2 节点定义
# ═══════════════════════════════════════════════════════════════

async def node_matcher(state: BlockState, rubric_dimensions: list[dict]) -> dict:
    """Node A: 维度匹配节点。匹配 block 文本到最佳维度。

    使用 Ollama qwen2.5:1.5b，超时 2 秒。
    失败降级为余弦相似度匹配；再失败则设置 error。
    """
    raw_text = state.get("raw_text", "")[:2000]
    prev_ctx = (state.get("prev_50_chars") or "")[-200:]
    next_ctx = (state.get("next_50_chars") or "")[:200]

    dimensions_text = "\n".join(
        f"{d.get('id', 'D')}: {d.get('name', '')} (满分{d.get('full_score', 0)}) - {d.get('criteria', '')[:100]}"
        for d in rubric_dimensions
    )

    prompt = PROMPT_MATCHER.format(
        dimensions_text=dimensions_text,
        raw_text=raw_text,
        prev_context=prev_ctx,
        next_context=next_ctx,
    )

    # 调用 Ollama，超时 2 秒
    resp = await _call_ollama(LLM_MATCHER, prompt, timeout=2)
    parsed = _extract_json(resp) if resp else None

    if parsed and isinstance(parsed.get("dimension_id"), str) and isinstance(parsed.get("confidence"), (int, float)):
        return {
            "dimension_id": parsed["dimension_id"],
            "matcher_conf": float(parsed["confidence"]),
        }

    # 降级：余弦相似度匹配（Simple Jaccard-based fallback）
    logger.warning("[Matcher] LLM match failed for block=%s, falling back to text similarity", state.get("block_id"))
    dim_id, best_score = _fallback_match(raw_text, rubric_dimensions)
    if dim_id:
        return {"dimension_id": dim_id, "matcher_conf": best_score * 0.8}

    return {"status": "error", "error": "dimension_match_failed"}


def _fallback_match(text: str, dimensions: list[dict]) -> tuple[Optional[str], float]:
    """基于 Jaccard 相似度的降级维度匹配。"""
    if not dimensions:
        return None, 0.0
    import re
    words = set(re.findall(r'[\w一-鿿]+', text.lower()))
    if not words:
        return None, 0.0

    best_id = None
    best_score = 0.0

    for d in dimensions:
        d_text = f"{d.get('name', '')} {d.get('criteria', '')} {' '.join(d.get('keywords', []))}"
        d_words = set(re.findall(r'[\w一-鿿]+', d_text.lower()))
        if not d_words:
            continue
        overlap = len(words & d_words)
        union = len(words | d_words)
        score = overlap / union if union > 0 else 0.0
        if score > best_score:
            best_score = score
            best_id = d.get("id")

    if best_score < 0.05:
        return None, 0.0
    return best_id, best_score


async def node_vision_interpreter(state: BlockState) -> dict:
    """Node E: 视觉解读节点。

    仅当 is_complex=True 且 confidence < 0.5 时调用。
    调用 minicpm-v:8b，超时 5 秒。
    失败不影响后续评分（error 记录但不阻断）。
    """
    # 从执行追踪中读取图片路径
    block_id = state.get("block_id", "")
    trace = state.get("graph_execution_trace") or []

    # 尝试从文件加载图片（block_id.png）
    import os
    image_path = None
    # 搜索 data/images 目录
    base_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "images")
    for root, _dirs, files in os.walk(base_dir):
        for f in files:
            if f.startswith(block_id) and f.lower().endswith((".png", ".jpg", ".jpeg")):
                image_path = os.path.join(root, f)
                break

    if not image_path or not os.path.exists(image_path):
        logger.info("[Vision] no image found for block=%s, skipping", block_id)
        return {}

    try:
        import base64
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")

        resp = await _call_vision(b64, timeout=5)
        parsed = _extract_json(resp) if resp else None

        if parsed:
            return {
                "vision_description": parsed.get("description", ""),
                "vision_key_numbers": parsed.get("key_numbers", []),
            }
    except Exception as e:
        logger.warning("[Vision] interpretation failed for block=%s: %s", block_id, e)

    return {"error": "vision_timeout"}


async def node_initial_scorer(state: BlockState, dim_criteria: dict) -> dict:
    """Node B: 初筛评分节点。

    使用 Ollama qwen2.5:3b，超时 3 秒。
    失败时设置 initial_conf=0.0 强制进入 deep_scorer。
    """
    # 检查上游 error
    if state.get("error"):
        return {"initial_conf": 0.0, "error": state.get("error")}

    raw_text = state.get("raw_text", "")[:2000]
    dim_name = dim_criteria.get("name", "")
    max_score = dim_criteria.get("full_score", 10)
    criteria = dim_criteria.get("criteria", "")

    prompt = PROMPT_INITIAL_SCORER.format(
        dimension_name=dim_name,
        max_score=max_score,
        criteria=criteria,
        raw_text=raw_text,
    )

    resp = await _call_ollama(LLM_INITIAL, prompt, timeout=3)
    parsed = _extract_json(resp) if resp else None

    if parsed and isinstance(parsed.get("score"), (int, float)):
        return {
            "initial_score": float(parsed["score"]),
            "initial_conf": float(parsed.get("confidence", 0.85)),
        }

    # 失败：强制进入 deep_scorer
    return {"initial_conf": 0.0}


async def node_deep_scorer(state: BlockState, dim_criteria: dict) -> dict:
    """Node C: 深度评分节点。

    并发发起两个 DeepSeek 请求（严格型/鼓励型），各超时 5 秒。
    仅当 initial_conf ≤ 0.85 时调用。
    """
    raw_text = state.get("raw_text", "")[:3000]
    prev_ctx = (state.get("prev_50_chars") or "")[-300:]
    dim_name = dim_criteria.get("name", "")
    max_score = dim_criteria.get("full_score", 10)
    criteria = dim_criteria.get("criteria", "")

    vision_context = ""
    if state.get("vision_description"):
        vision_context = f"图片描述：{state['vision_description']}\n"
        if state.get("vision_key_numbers"):
            vision_context += f"关键数值：{', '.join(state['vision_key_numbers'])}\n"

    strict_prompt = PROMPT_DEEP_STRICT.format(
        dimension_name=dim_name,
        max_score=max_score,
        criteria=criteria,
        raw_text=raw_text,
        prev_context=prev_ctx,
        vision_context=vision_context,
    )
    lenient_prompt = PROMPT_DEEP_LENIENT.format(
        dimension_name=dim_name,
        max_score=max_score,
        criteria=criteria,
        raw_text=raw_text,
        prev_context=prev_ctx,
        vision_context=vision_context,
    )

    # 并发调用
    async def _call_strict():
        resp = await _call_deepseek("你是严格评分员", strict_prompt, timeout=5)
        return _extract_json(resp) if resp else None

    async def _call_lenient():
        resp = await _call_deepseek("你是鼓励评分员", lenient_prompt, timeout=5)
        return _extract_json(resp) if resp else None

    strict_result, lenient_result = await asyncio.gather(
        _call_strict(), _call_lenient(),
        return_exceptions=True,
    )

    result = {}

    if isinstance(strict_result, dict):
        result["strict_score"] = float(strict_result.get("score", 0))
        result["strict_comment"] = strict_result.get("comment", "")
        strict_evidence = strict_result.get("evidence", [])
        if isinstance(strict_evidence, list):
            result["deep_evidence"] = strict_evidence
    else:
        logger.warning("[DeepScorer] strict call failed for block=%s", state.get("block_id"))

    if isinstance(lenient_result, dict):
        result["lenient_score"] = float(lenient_result.get("score", 0))
        result["lenient_comment"] = lenient_result.get("comment", "")
        evidence = lenient_result.get("evidence", [])
        if isinstance(evidence, list):
            existing = result.get("deep_evidence", [])
            result["deep_evidence"] = existing + evidence
    else:
        logger.warning("[DeepScorer] lenient call failed for block=%s", state.get("block_id"))

    if "strict_score" not in result and "lenient_score" not in result:
        result["error"] = "deep_scorer_failed"

    return result


async def node_arbiter(state: BlockState, dim_criteria: dict) -> dict:
    """Node D: 仲裁节点。

    当 strict 和 lenient 分数差值 ≥ 2 分时调用。
    调用 DeepSeek，超时 5 秒。
    失败时取平均值作为保底。
    """
    strict_score = state.get("strict_score")
    lenient_score = state.get("lenient_score")
    strict_comment = state.get("strict_comment", "")
    lenient_comment = state.get("lenient_comment", "")
    deep_evidence = state.get("deep_evidence", [])

    # 如果任一缺失，取存在值
    if strict_score is None and lenient_score is not None:
        return {"final_score": lenient_score, "final_comment": lenient_comment, "final_evidence": deep_evidence}
    if lenient_score is None and strict_score is not None:
        return {"final_score": strict_score, "final_comment": strict_comment, "final_evidence": deep_evidence}
    if strict_score is None and lenient_score is None:
        return {"final_score": state.get("initial_score", 0), "final_comment": "仲裁失败，使用初筛分数", "final_evidence": []}

    # 差值 < 2，取平均
    if abs(strict_score - lenient_score) < 2:
        avg = (strict_score + lenient_score) / 2
        return {
            "final_score": avg,
            "final_comment": f"综合评分：严格{strict_score}分 / 鼓励{lenient_score}分",
            "final_evidence": deep_evidence,
        }

    raw_text = state.get("raw_text", "")[:2000]
    strict_evidence_str = "\n".join(f"- {e}" for e in (deep_evidence[:3] if deep_evidence else ["（无）"]))

    prompt = PROMPT_ARBITER.format(
        raw_text=raw_text,
        strict_score=strict_score,
        strict_comment=strict_comment,
        strict_evidence=strict_evidence_str,
        lenient_score=lenient_score,
        lenient_comment=lenient_comment,
        lenient_evidence=strict_evidence_str,
    )

    resp = await _call_deepseek("你是一个公正的评审委员会主席", prompt, timeout=5)
    parsed = _extract_json(resp) if resp else None

    if parsed and isinstance(parsed.get("final_score"), (int, float)):
        return {
            "final_score": float(parsed["final_score"]),
            "final_comment": parsed.get("final_comment", ""),
            "final_evidence": parsed.get("final_evidence", deep_evidence),
        }

    # 保底：取平均
    fallback_score = (strict_score + lenient_score) / 2
    return {
        "final_score": fallback_score,
        "final_comment": f"仲裁超时/失败，取平均分 {fallback_score:.1f}",
        "final_evidence": deep_evidence,
        "source": "arbitrated_fallback",
    }


# ═══════════════════════════════════════════════════════════════
# §3.4.3 条件路由
# ═══════════════════════════════════════════════════════════════

def route_after_matcher(state: BlockState) -> str:
    """Matcher 后路由：复杂且低置信度 → vision + initial 并行。
    否则 → 仅 initial_scorer。
    """
    if state.get("is_complex") and (state.get("confidence", 1.0) < 0.5):
        return "parallel"
    return "initial_only"


def route_after_initial(state: BlockState) -> str:
    """Initial 后路由：error 非空或 initial_conf > 0.85 → END（早停采纳）。
    否则 → deep_scorer。
    """
    if state.get("error") or (state.get("initial_conf", 0.0) or 0.0) > 0.85:
        return "end"
    return "deep_scorer"


def route_after_deep(state: BlockState) -> str:
    """Deep 后路由：任一为 None 或 error → END；差值 < 2 → END。
    否则 → arbiter。
    """
    if state.get("error"):
        return "end"

    strict = state.get("strict_score")
    lenient = state.get("lenient_score")

    if strict is None and lenient is None:
        return "end"
    if strict is not None and lenient is not None and abs(strict - lenient) < 2:
        return "end"

    return "arbiter"


def route_after_arbiter(state: BlockState) -> str:
    """Arbiter 后无条件到 END。"""
    return "end"


# ═══════════════════════════════════════════════════════════════
# §3.4.4 图构建
# ═══════════════════════════════════════════════════════════════

_block_graph = None


def _build_block_graph(rubric_dimensions: list[dict]):
    """构建块级评分 LangGraph。"""
    global _block_graph
    if _block_graph is not None:
        return _block_graph

    from langgraph.graph import END, StateGraph

    builder = StateGraph(BlockState)

    # 创建带 rubric 上下文的高阶节点
    async def _matcher_wrapper(state: BlockState) -> dict:
        return await node_matcher(state, rubric_dimensions)

    async def _vision_wrapper(state: BlockState) -> dict:
        return await node_vision_interpreter(state)

    async def _initial_wrapper(state: BlockState) -> dict:
        dim_id = state.get("dimension_id", "")
        criteria = _find_dim_criteria(dim_id, rubric_dimensions)
        return await node_initial_scorer(state, criteria)

    async def _deep_wrapper(state: BlockState) -> dict:
        dim_id = state.get("dimension_id", "")
        criteria = _find_dim_criteria(dim_id, rubric_dimensions)
        return await node_deep_scorer(state, criteria)

    async def _arbiter_wrapper(state: BlockState) -> dict:
        dim_id = state.get("dimension_id", "")
        criteria = _find_dim_criteria(dim_id, rubric_dimensions)
        return await node_arbiter(state, criteria)

    builder.add_node("matcher", _matcher_wrapper)
    builder.add_node("initial_scorer", _initial_wrapper)
    builder.add_node("deep_scorer", _deep_wrapper)
    builder.add_node("arbiter", _arbiter_wrapper)
    builder.add_node("vision", _vision_wrapper)

    builder.set_entry_point("matcher")

    # 条件边
    builder.add_conditional_edges(
        "matcher", route_after_matcher, {
            "parallel": ["vision", "initial_scorer"],
            "initial_only": ["initial_scorer"],
        },
    )
    builder.add_edge("vision", END)

    builder.add_conditional_edges(
        "initial_scorer", route_after_initial, {
            "end": END,
            "deep_scorer": "deep_scorer",
        },
    )
    builder.add_conditional_edges(
        "deep_scorer", route_after_deep, {
            "end": END,
            "arbiter": "arbiter",
        },
    )
    builder.add_conditional_edges(
        "arbiter", route_after_arbiter, {"end": END},
    )

    # 编译（优先使用 Redis checkpointer）
    checkpointer = get_checkpointer()
    _block_graph = builder.compile(checkpointer=checkpointer)
    return _block_graph


def _find_dim_criteria(dimension_id: str, dimensions: list[dict]) -> dict:
    """按 ID 查找维度细则。未找到时返回空字典。"""
    for d in dimensions:
        if d.get("id") == dimension_id or d.get("name") == dimension_id:
            return d
    return {"name": dimension_id, "full_score": 10, "criteria": ""}


# ═══════════════════════════════════════════════════════════════
# §3.4.5 图执行
# ═══════════════════════════════════════════════════════════════

async def process_block(block_data: dict, rubric_dimensions: list[dict],
                        ws_manager=None) -> dict:
    """对单个块执行 LangGraph 评分流水线。

    Args:
        block_data: 块数据字典（含 raw_text, block_index 等）
        rubric_dimensions: 维度列表（RubricDimensionSchema dicts）
        ws_manager: WebSocket 连接管理器实例（用于推送）

    Returns:
        评分结果 dict
    """
    graph = _build_block_graph(rubric_dimensions)
    block_id = block_data.get("id", "")
    batch_id = block_data.get("batch_id", "")

    # 检查锁
    from app.services.redis_client import get_lock_owner
    lock_owner = await get_lock_owner(block_id)
    if lock_owner:
        logger.info("[BlockGraph] block=%s locked by teacher=%s, skipping", block_id, lock_owner)
        return {"status": "locked", "score": None}

    # 构建初始状态
    initial_state: BlockState = {
        "block_id": block_id,
        "raw_text": block_data.get("raw_text", ""),
        "prev_50_chars": block_data.get("prev_50_chars"),
        "next_50_chars": block_data.get("next_50_chars"),
        "confidence": float(block_data.get("confidence", 0.95)),
        "is_complex": bool(block_data.get("is_complex", False)),
        "document_name": block_data.get("document_name", ""),
        "batch_id": batch_id,
        "dimension_id": None,
        "matcher_conf": None,
        "initial_score": None,
        "initial_conf": None,
        "strict_score": None,
        "lenient_score": None,
        "strict_comment": None,
        "lenient_comment": None,
        "deep_evidence": None,
        "final_score": None,
        "final_comment": None,
        "final_evidence": None,
        "vision_description": None,
        "vision_key_numbers": None,
        "score": None,
        "comment": None,
        "evidence": None,
        "source": None,
        "status": "pending",
        "error": None,
    }

    # 更新状态为 scoring
    update_block(block_id, status="scoring")
    await set_block_state(block_id, status="scoring")
    if ws_manager:
        await ws_manager.broadcast_status(batch_id, block_id, "scoring")

    # 执行图
    try:
        config = {"configurable": {"thread_id": block_id}}
        final_state = await graph.ainvoke(initial_state, config=config)
    except Exception as e:
        logger.error("[BlockGraph] execution failed for block=%s: %s", block_id, e)
        final_state = {**initial_state, "status": "error", "error": str(e)[:200]}

    # 提取结果
    result = {
        'score': final_state.get('score') or final_state.get('final_score') or final_state.get('initial_score'),
        'comment': final_state.get('comment') or final_state.get('final_comment') or final_state.get('strict_comment') or "",
        'evidence': final_state.get('evidence') or final_state.get('final_evidence') or final_state.get('deep_evidence') or [],
        'source': final_state.get('source') or _determine_source(final_state),
        'status': final_state.get('status', 'done') if not final_state.get('error') else 'error',
        'dimension_id': final_state.get('dimension_id'),
    }

    # 持久化
    update_block(
        block_id,
        ai_score=result['score'],
        ai_comment=result['comment'],
        ai_evidence=json.dumps(result['evidence'], ensure_ascii=False) if result['evidence'] else None,
        scoring_source=result['source'],
        status=result['status'],
        graph_execution_trace=json.dumps(_build_execution_trace(final_state), ensure_ascii=False),
    )

    # 更新缓存
    await set_block_state(
        block_id,
        status=result['status'],
        score=str(result['score']) if result['score'] else None,
        dimension_id=result['dimension_id'],
    )

    # 更新批次进度
    completed = _count_completed(batch_id)
    await set_batch_progress(batch_id, completed=completed)
    progress = await get_batch_progress(batch_id)

    # WebSocket 推送
    if ws_manager:
        await ws_manager.broadcast(batch_id, {
            'type': 'block_scored',
            'payload': {
                'block_id': block_id,
                'score': result['score'],
                'comment': result['comment'],
                'evidence': result['evidence'],
                'source': result['source'],
                'dimension_id': result['dimension_id'],
            },
        })
        await ws_manager.broadcast(batch_id, {
            'type': 'batch_progress',
            'payload': {'total_blocks': progress['total_blocks'], 'completed_blocks': completed},
        })

    return result


def _determine_source(final_state: dict) -> str:
    """确定评分来源。"""
    if final_state.get("error"):
        return "error"
    # 如果走完了 arbiter 且取了平均（降级）
    if final_state.get("source") == "arbitrated_fallback":
        return "arbitrated_fallback"
    # 如果 deep_scorer 和 arbiter 都执行了
    if final_state.get("final_score") is not None:
        return "arbitrated"
    if final_state.get("strict_score") is not None or final_state.get("lenient_score") is not None:
        return "deepseek_avg"
    if final_state.get("initial_score") is not None:
        return "local_qwen"
    if final_state.get("vision_description"):
        return "vision_fallback"
    return "error"


def _build_execution_trace(final_state: dict) -> list[dict]:
    """从 final_state 重建执行追踪。"""
    trace = []
    nodes = ["matcher", "vision", "initial_scorer", "deep_scorer", "arbiter"]
    for node in nodes:
        if node == "matcher" and final_state.get("matcher_conf") is not None:
            trace.append({"node": "matcher", "output": {"matcher_conf": final_state["matcher_conf"]}})
        elif node == "vision" and final_state.get("vision_description"):
            trace.append({"node": "vision", "output": {"has_description": True}})
        elif node == "initial_scorer" and final_state.get("initial_conf") is not None:
            trace.append({"node": "initial_scorer", "output": {"score": final_state["initial_score"], "conf": final_state["initial_conf"]}})
        elif node == "deep_scorer" and final_state.get("strict_score") is not None:
            trace.append({"node": "deep_scorer", "output": {"strict": final_state["strict_score"], "lenient": final_state["lenient_score"]}})
        elif node == "arbiter" and final_state.get("final_score") is not None:
            trace.append({"node": "arbiter", "output": {"final_score": final_state["final_score"]}})
    return trace


def _count_completed(batch_id: str) -> int:
    """统计批次中已完成块数。"""
    blocks = get_blocks(batch_id, status="done")
    return len(blocks)
