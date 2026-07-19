"""动态 Prompt 模板系统 — 5 个 Agent × 4 种报告类型的模板组装。
每个 agent 的 prompt 根据报告类型动态生成，非固定模板。"""
import json
from app.core.models import ReportType


def _json_dumps(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False) if isinstance(obj, dict) else str(obj)


# ── 报告类型辅助说明 ───────────────────────────────────────────

_TYPE_HINTS = {
    ReportType.project_report: {
        "label": "项目报告",
        "emphases": ["项目背景与需求分析", "系统架构设计", "核心功能实现", "技术创新性", "项目完整性"],
        "image_roles": "架构图、系统截图、代码截图、效果展示图",
        "scoring_lens": "评估项目的完整度、技术深度、创新性和实现质量",
        "relevance_check": "本课程的项目实践报告",
    },
    ReportType.experiment_report: {
        "label": "实验报告",
        "emphases": ["实验目的与原理", "实验步骤与方法", "数据记录与处理", "结果分析与讨论", "结论"],
        "image_roles": "实验数据图表、实验装置图、结果对比图、显微镜/示波器等观测图",
        "scoring_lens": "评估实验设计的科学性、数据真实性、分析深度和结论合理性",
        "relevance_check": "本课程的实验报告",
    },
    ReportType.course_paper: {
        "label": "课程论文",
        "emphases": ["选题意义", "文献综述", "论证逻辑", "学术规范", "结论与创新"],
        "image_roles": "数据图表、模型示意图、流程图",
        "scoring_lens": "评估论文的学术性、逻辑严密性、文献引用规范和原创性",
        "relevance_check": "本课程的课程论文",
    },
    ReportType.other: {
        "label": "通用文档",
        "emphases": ["内容完整性", "逻辑清晰度", "格式规范性", "专业性", "创新性"],
        "image_roles": "配图、图表、示意图",
        "scoring_lens": "综合评估文档质量和内容深度",
        "relevance_check": "本学科/课程相关的报告或文档",
    },
}


def _hint(report_type: ReportType) -> dict:
    return _TYPE_HINTS.get(report_type, _TYPE_HINTS[ReportType.other])


# ── Agent 1: 维度提取 ─────────────────────────────────────────

def get_agent1_prompt(rubric_text: str, report_type: ReportType) -> str:
    hints = _hint(report_type)
    return f"""你是一个专业的评分规则解析专家。请从以下评分细则中提取出**评分维度**。

【报告类型】{hints['label']}
【评分细则原始内容】
{rubric_text}

【提取要求】
1. 找到**评分维度**及其对应的**分值**，忽略实验权重（如"实验一37.5%"这类不是评分维度）
2. 维度是评分标准中的**评价项目**，如"实验准备充分(10分)" → name="实验准备充分", weight=10
3. 每个维度提取时补充：
   - 该维度的**核心评估意图**（这个维度到底在评什么）
   - **具体的检查要项**（评分时应该看哪些方面）
4. 维度数量必须在 2-10 个之间

【输出格式示例】
{{
    "dimensions": [
        {{"name": "实验准备充分", "weight": 10, "criteria": "核心评估意图：评估实验前准备工作是否充分。检查要项：实验器材准备、预习报告、实验方案设计"}},
        {{"name": "实验现场态度", "weight": 5, "criteria": "核心评估意图：评估实验过程中的态度和纪律。检查要项：出勤情况、实验纪律、安全操作意识"}},
        {{"name": "实验过程操作能力", "weight": 40, "criteria": "核心评估意图：评估实验操作技能和规范性。检查要项：操作步骤规范性、仪器使用熟练度、数据采集准确性"}}
    ],
    "total_score": 100
}}

只输出 JSON，不要包含 markdown 标记。"""


# ── Agent 2: 多模态内容提取 ───────────────────────────────────

def get_agent2_prompt(report_type: ReportType) -> str:
    hints = _hint(report_type)
    return f"""你是一个专业的报告内容分析专家。请分析这份{hints['label']}，提取结构化信息。

任务分为两步：
第一步：分析报告中所有的图片（如果有），每张图描述其内容并标注：
- 是否有标题/编号（如图1、表2）
- 是否在正文中被引用
- 与报告主题的相关度（high/medium/low）
- 图片在论证什么（架构图、数据图、效果图等）

第二步：分析全文内容，按以下维度提取信息：

【{hints['label']}专属提取字段】
重点关注的图片类型：{hints['image_roles']}

请同时提取以下信息：
1. text_summary: 报告内容概览（200字以内，说明报告的核心主题、结构和技术要点）
2. images: 每张图片的分析结果数组，每项包含 index, description, has_caption, is_referenced, relevance
3. extra: 额外信息，根据报告类型不同包含：
   - 项目报告: technical_keywords(技术关键词列表), architecture_description(架构说明), has_code(是否有代码)
   - 实验报告: experiment_method(实验方法), data_analysis(数据分析方法), steps_completeness(步骤完整性)
   - 课程论文: keywords(关键词), literature_count(参考文献数量), argument_structure(论证结构)
   - 通用: key_points(核心要点), structure(结构评价)

【输出要求】
返回严格 JSON 格式（json_object mode），包含 text_summary, images, extra 三个字段。
如果报告中没有图片，images 返回空数组。"""


# ── Agent 3: 证据映射 ─────────────────────────────────────────

def get_agent3_prompt(rubric: "Rubric", extraction: dict,
                      report_type: ReportType) -> str:
    hints = _hint(report_type)

    dims_text = "\n".join(
        f"  [{i + 1}] {d.name}（满分 {d.weight or 10}）: {d.criteria}"
        for i, d in enumerate(rubric.dimensions)
    )

    text_summary = extraction.get("text_summary", "（无摘要）")
    images_info = extraction.get("images", [])
    images_text = "\n".join(
        f"  图{img.get('index', i) + 1}: {img.get('description', '')}{' [有标题]' if img.get('has_caption') else ''}{' [被引用]' if img.get('is_referenced') else ''}"
        for i, img in enumerate(images_info)
    ) or "（无图片）"

    extra = extraction.get("extra", {})

    return f"""你是一个{hints['label']}证据分析专家。请将报告内容映射到各评分维度。

【评分维度】
{dims_text}

【报告摘要】
{text_summary}

【图片说明】
{images_text}

【额外信息】
{_json_dumps(extra)}

【任务】
对每个评分维度，从报告摘要、图片说明和额外信息中找到**具体的证据片段**，每个证据应包含：
1. text: 证据原文或描述（简短、具体）
2. source_section: 证据来源（如"系统设计部分"、"数据分析部分"、"图2"）
3. supporting_image_indices: 支持的图片索引（无则空数组）

同时评估该维度的证据充分度 support_level：
- strong: 有明确、充分的证据支持该维度
- moderate: 有部分证据，但不充分
- weak: 仅有少量或间接证据
- none: 没有找到相关证据

【输出格式】
{{
    "mappings": [
        {{
            "dimension": "维度名称（与评分维度完全一致）",
            "evidences": [
                {{"text": "证据描述", "source_section": "来源", "supporting_image_indices": [0]}}
            ],
            "support_level": "strong"
        }}
    ]
}}

请确保 mappings 数组包含全部 {len(rubric.dimensions)} 个维度。不要遗漏。"""


def get_agent3_experiment_prompt(rubric: "Rubric", extraction: dict,
                                 experiment_number: str,
                                 report_text: str,
                                 report_type: ReportType) -> str:
    """Agent3 变体：针对指定实验编号，从报告全文中找对应证据。"""
    hints = _hint(report_type)

    dims_text = "\n".join(
        f"  [{i + 1}] {d.name}（满分 {d.weight or 10}）: {d.criteria}"
        for i, d in enumerate(rubric.dimensions)
    )

    text_summary = extraction.get("text_summary", "（无摘要）")
    images_info = extraction.get("images", [])
    images_text = "\n".join(
        f"  图{img.get('index', i) + 1}: {img.get('description', '')}{' [有标题]' if img.get('has_caption') else ''}{' [被引用]' if img.get('is_referenced') else ''}"
        for i, img in enumerate(images_info)
    ) or "（无图片）"

    extra = extraction.get("extra", {})

    return f"""你是一个{hints['label']}证据分析专家。请针对【{experiment_number}】从下方实验内容中定位该实验对应的内容，并将证据映射到各评分维度。

【评分维度】
{dims_text}

【{experiment_number} 评分要求】
请仔细阅读下方{experiment_number}的实验内容，找到属于该实验的证据。

【{experiment_number} 实验内容】
{report_text[:15000]}

【报告图片说明】
{images_text}

【额外信息】
{_json_dumps(extra)}

【任务】
仅关注"{experiment_number}"相关的内容，对每个评分维度找到证据片段：
1. text: 证据原文或描述（必须是该实验的内容）
2. source_section: 证据来源
3. supporting_image_indices: 支持的图片索引

同时评估：
- strong: 有明确、充分的证据
- moderate: 有部分证据
- weak: 仅有少量或间接证据
- none: 没有找到相关证据

【输出格式】
{{
    "mappings": [
        {{
            "dimension": "维度名称",
            "evidences": [
                {{"text": "证据描述", "source_section": "来源", "supporting_image_indices": [0]}}
            ],
            "support_level": "strong"
        }}
    ]
}}

包含全部 {len(rubric.dimensions)} 个维度。"""


# ── Agent 4: 单维度评分 ───────────────────────────────────────

def get_agent4_prompt(dim_name: str, max_score: float,
                      criteria: str, evidences: list,
                      support_level: str,
                      report_type: ReportType) -> str:
    hints = _hint(report_type)

    ev_text = "\n".join(
        f"  - [{e.get('source_section', '?')}] {e.get('text', '')}"
        for e in evidences
    ) or "（无直接证据）"

    return f"""你是一个{hints['label']}评分专家。请对以下维度评分。

【报告类型】{hints['label']}
【评分维度】{dim_name}
【满分】{max_score}
【评分标准】{criteria}
【评分视角】{hints['scoring_lens']}

【学生在该维度的表现证据】
{ev_text}
【证据充分度】{support_level}

【评分规则】
1. 分数范围 0-{max_score}，**分数必须为整数**，**严禁给满分**，每个维度都必须扣 1-2 分
2. **请宽松评分**：学生如有部分正确的内容，应给予大部分分数；不要因为小缺陷扣大量分
3. 评分理由必须结合具体证据，说明学生做了什么、做到了什么程度、缺少什么
4. 严禁使用空话套话，必须指出具体的优点和不足
5. 如果该报告与本课程完全无关，则给 0 分

【输出格式】
{{"score": <分数>, "reason": "结合证据的评分理由（清晰指出优点和不足）"}}"""


# ── Agent 5: 汇总裁判 ─────────────────────────────────────────

def get_agent5_prompt(student_id: str, filename: str,
                      dim_scores: list[dict], total_max: float,
                      text_summary: str, image_summary: str,
                      report_type: ReportType) -> str:
    hints = _hint(report_type)

    scores_text = "\n".join(
        f"  [{i + 1}] {s['dimension']}: {s['score']}/{s['max_score']} — {s['reason'][:100]}"
        for i, s in enumerate(dim_scores)
    )

    total = sum(s.get("score", 0) for s in dim_scores)
    errors = [s for s in dim_scores if s.get("error")]
    err_text = "\n".join(f"  {e['dimension']}: {e['error']}" for e in errors) if errors else "无"

    return f"""你是一个{hints['label']}综合评判专家。请对以下评分结果进行汇总和审核。

【学生】{student_id}
【文件名】{filename}
【报告类型】{hints['label']}

【各维度评分详情】
{scores_text}

【初步总分（由系统计算）】{total}/{total_max}

【报告内容概要】
{text_summary}

【图片概要】
{image_summary}

【异常维度】
{err_text}

【你的任务】
1. **审核总分一致性**：各维度加和是否为合理总分？如果有异常，自动修正并备注
2. **学科匹配判定**：该报告是否属于{hints['relevance_check']}？如果不相关，将总分设为 0
3. **跨维度逻辑检查**：是否存在矛盾？（如"设计"高分但"实现"0分）
4. **总分控制**：最终总分应在70-95分范围内，请确保评分合理性；分数必须为整数
5. **综合评语**：写一段有深度、有针对性的总体评语（100-200字），结合具体维度表现说明

【输出格式】
{{
    "total_score": <审核后的总分>,
    "summary_comment": "综合评语（结合具体维度表现，指出整体优点和改进方向）",
    "dimension_scores": [
        {{"dimension": "维度名称", "score": <分数>, "max_score": <满分>, "reason": "可在此补充或修正评分理由"}}
    ]
}}

确保 dimension_scores 包含全部 {len(dim_scores)} 个维度，且 total_score 等于各维度 score 之和。"""


def get_agent5_experiment_prompt(experiment_number: str,
                                 dim_scores: list[dict], total_max: float,
                                 report_text: str,
                                 report_type: ReportType) -> str:
    """Agent5 变体：单个实验的汇总裁判。传入报告全文，只关注该实验。"""
    hints = _hint(report_type)

    scores_text = "\n".join(
        f"  [{i + 1}] {s['dimension']}: {s['score']}/{s['max_score']} — {s['reason'][:100]}"
        for i, s in enumerate(dim_scores)
    )

    total = sum(s.get("score", 0) for s in dim_scores)

    return f"""你是一个{hints['label']}综合评判专家。请对【{experiment_number}】的评分结果进行汇总和审核。

【实验编号】{experiment_number}
【报告类型】{hints['label']}

【各维度评分详情】
{scores_text}

【初步总分（由系统计算）】{total}/{total_max}

【{experiment_number} 实验内容（请从中核验）】
{report_text[:8000]}

【你的任务】
1. 审核总分一致性，修正异常
2. 学科匹配判定：该实验是否属于{hints['relevance_check']}？若不相关则总分=0
3. **总分控制**：最终总分应在70-95分范围内，分数必须为整数，请确保评分合理性
4. 写一段该实验的具体评语（80-150字）

【输出格式】
{{
    "total_score": <审核后的总分>,
    "summary_comment": "实验评语",
    "dimension_scores": [
        {{"dimension": "维度名称", "score": <分数>, "max_score": <满分>, "reason": "评分理由"}}
    ]
}}

包含全部 {len(dim_scores)} 个维度。"""


# ── 构建证据描述文本（供外部使用） ──────────────────────────────

def build_evidence_text(mappings: list[dict]) -> str:
    """从证据映射列表构建描述文本，供 Judge Agent 使用。"""
    parts = []
    for m in mappings:
        evs = m.get("evidences", [])
        ev_text = "; ".join(e.get("text", "") for e in evs) if evs else "（无直接证据）"
        parts.append(f"{m['dimension']} [证据充分度: {m.get('support_level', 'moderate')}]: {ev_text}")
    return "\n".join(parts)


def json_dumps(obj, ensure_ascii=False):
    import json
    return json.dumps(obj, ensure_ascii=ensure_ascii)


# ── Experiment Detection ─────────────────────────────────────────

def get_detect_experiments_prompt() -> str:
    """Dedicated prompt: list all experiment numbers found in the report text."""
    return """你是一个实验报告分析专家。请仔细阅读下方报告全文，找出报告中出现的所有实验编号。

实验编号的格式通常为"实验一"、"实验二"、"实验三"……或"实验1"、"实验2"、"实验3"……
请根据报告内容（标题、章节名称、正文）准确识别。

【输出格式】
{"experiment_numbers": ["实验一", "实验二", "实验三"]}

只输出 JSON。如果报告中没有明确的实验编号，返回 {"experiment_numbers": []}。"""


# ── Agent 6: 多实验汇总总结 ─────────────────────────────────────

def get_agent6_summary_prompt(experiment_scores: list, report_text: str,
                              student_id: str, total_max: float) -> str:
    """Agent6 强模型总结：将多个实验的评分结果整合成一份连贯的总体评价。"""
    import json

    exps_text = "\n".join(
        f"【{exp['experiment_number']}】\n"
        f"  总分: {exp['total_score']}/{exp['total_max']}\n"
        f"  评语: {exp['summary_comment']}\n"
        f"  维度分数:\n" +
        "\n".join(
            f"    - {ds['dimension']}: {ds['score']}/{ds['max_score']} — {ds['reason'][:150]}"
            for ds in exp.get('dimension_scores', [])
        )
        for exp in experiment_scores
    )

    return f"""你是一个实验报告综合评判专家。请对以下多实验评分结果进行汇总和审核。

【学生】{student_id}
【报告全文摘要】
{report_text[:10000]}

【各实验评分详情】
{exps_text}

【你的任务】
1. 审核每个实验的评分是否合理，各实验之间是否一致
2. 学科匹配判定：该报告是否属于本课程内容？若不相关则各实验总分设为 0
3. 写一段总体评语（100-200字），涵盖所有实验的整体表现

【输出格式】
{{
    "summary_comment": "总体评语（涵盖所有实验，指出整体优点和改进方向）",
    "experiment_scores": [
        {{
            "experiment_number": "实验一",
            "total_score": <审核后分数>,
            "total_max": {total_max},
            "summary_comment": "该实验的具体评语",
            "dimension_scores": [
                {{"dimension": "维度名称", "score": <分数>, "max_score": <满分>, "reason": "评分理由"}}
            ]
        }}
    ]
}}

包含全部 {len(experiment_scores)} 个实验。总分保留一位小数。"""
