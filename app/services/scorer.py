import asyncio, re, os, logging
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter

from app.core.models import Rubric, Report, ScoreResult, Dimension, ReportType

logger = logging.getLogger("uvicorn")

# ── 3-Layer Rubric Parser (Spec §3.1) ──────────────────────────


def score_rubric_keywords(text: str) -> Optional[Rubric]:
    """3层防御：从文档原文中提取评分维度。

    Layer 1: 结构化表格解析（列语义嗅探 + 合并单元格 + 多级编号）
    Layer 2: 正则模式匹配（兼容性降级）
    Layer 3: LLM 兜底（由上游 routes.py 调用）
    """
    # Layer 1: 表格三维解析
    dims = _extract_table_advanced(text)
    if len(dims) >= 2:
        return Rubric(dimensions=normalize_weights(dims), total_score=100)

    # Layer 2: 正则模式（原策略保留为降级）
    dims = _extract_table(text)
    if len(dims) >= 2:
        return Rubric(dimensions=normalize_weights(dims), total_score=100)

    # Markdown 表格解析
    dims = _extract_markdown_table(text)
    if len(dims) >= 2:
        return Rubric(dimensions=normalize_weights(dims), total_score=100)

    # 编号列表解析
    dims = _extract_numbered_list(text)
    if len(dims) >= 2:
        return Rubric(dimensions=normalize_weights(dims), total_score=100)

    dims = _extract_named_paren(text)
    if len(dims) >= 2:
        return Rubric(dimensions=normalize_weights(dims), total_score=100)

    dims = _extract_named_colon(text)
    if len(dims) >= 2:
        return Rubric(dimensions=normalize_weights(dims), total_score=100)

    dims = _extract_simple(text)
    if len(dims) >= 2:
        return Rubric(dimensions=normalize_weights(dims), total_score=100)

    kw_dims = _extract_keyword_fallback(text)
    if kw_dims:
        return Rubric(dimensions=normalize_weights(kw_dims), total_score=100)

    return None


# ── Layer 1: 结构化表格解析（Spec §3.1 第二层） ────────────────

def _extract_table_advanced(text: str) -> list[Dimension]:
    """结构化表格解析：列语义嗅探 + 合并单元格 + 多级编号。

    步骤：
    1. 二维矩阵标准化（去除全空行/列）
    2. 列语义嗅探（分值列 → 等级列 → 细则列 → 维度名列）
    3. 合并单元格前向填充
    4. 多级编号兼容
    5. 关键词抽取
    """
    # 1. 将文本行解析为二维矩阵（尝试多种分隔符）
    matrix = _text_to_matrix(text)
    if len(matrix) < 2:  # 不足两行视为无表格
        return []

    # 标准化：去除全空行/全空列
    matrix = _normalize_matrix(matrix)
    if len(matrix) < 2 or len(matrix[0]) < 2:
        return []

    # 2. 列语义嗅探
    col_roles = _sniff_columns(matrix)
    if "score" not in col_roles:
        return []  # 无分值列则无法解析

    # 3. 合并单元格前向填充
    matrix = _forward_fill(matrix)

    # 4. 解析为 Dimensions
    dims = _matrix_to_dimensions(matrix, col_roles)
    if len(dims) >= 2:
        _enrich_dimension_criteria(dims)
    return dims


def _text_to_matrix(text: str) -> list[list[str]]:
    """将文本转为二维矩阵，支持多种分隔格式。"""
    lines = text.split("\n")
    matrix = []

    for line_raw in lines:
        raw_line = line_raw.strip()
        if not raw_line:
            continue

        # 尝试 Tab 分隔
        parts = [p.strip() for p in re.split(r'[\t]+', raw_line) if p.strip()]
        if len(parts) >= 3:
            matrix.append(parts)
            continue

        # 尝试管道符分隔（Markdown 表格）
        pipe_parts = [p.strip() for p in re.split(r'\s*\|\s*', raw_line.strip("| ")) if p.strip()]
        if len(pipe_parts) >= 3:
            matrix.append(pipe_parts)
            continue

    return matrix


def _normalize_matrix(matrix: list[list[str]]) -> list[list[str]]:
    """标准化矩阵：去除全空行/全空列。"""
    if not matrix:
        return []

    # 去除全空行
    cleaned = [row for row in matrix if any(cell.strip() for cell in row)]
    if not cleaned:
        return []

    max_cols = max(len(row) for row in cleaned)

    # 补齐列数
    padded = [row + [""] * (max_cols - len(row)) for row in cleaned]

    # 去除全空列
    col_has_content = [False] * max_cols
    for row in padded:
        for ci, cell in enumerate(row):
            if cell.strip():
                col_has_content[ci] = True
    kept_cols = [ci for ci, has in enumerate(col_has_content) if has]
    return [[row[ci] for ci in kept_cols] for row in padded]


def _sniff_columns(matrix: list[list[str]]) -> dict:
    """列语义嗅探（按指定顺序执行）。

    返回: {"score": col_idx, "grade": col_idx, "desc": col_idx, "name": col_idx}
    """
    ncols = len(matrix[0])
    roles: dict[str, int] = {}
    assigned: set[int] = set()

    def _col_texts(ci):
        return [row[ci] for row in matrix[1:]] if len(matrix) > 1 else []

    # 分值列识别
    best_score_col = None
    best_score_count = -1
    for ci in range(ncols):
        texts = _col_texts(ci)
        count = sum(1 for t in texts if re.search(r'(\d+(\.\d+)?)\s*[分％%]?', t))
        if count > best_score_count:
            best_score_count = count
            best_score_col = ci
    if best_score_col is not None and best_score_count > 0:
        # 也检查表头是否含"分"字
        header = matrix[0][best_score_col]
        if "分" in header or best_score_count > 1:
            roles["score"] = best_score_col
            assigned.add(best_score_col)

    # 等级列识别
    for ci in range(ncols):
        if ci in assigned:
            continue
        texts = _col_texts(ci)
        grade_count = sum(1 for t in texts if re.search(r'[优优良中差劣A-Ea-e]', t))
        if grade_count / max(len(texts), 1) > 0.6:
            roles["grade"] = ci
            assigned.add(ci)

    # 细则描述列识别：剩余列中取平均文本长度最大的
    desc_col = None
    max_avg_len = -1
    for ci in range(ncols):
        if ci in assigned:
            continue
        texts = _col_texts(ci)
        if not texts:
            continue
        avg_len = sum(len(t) for t in texts) / len(texts)
        if avg_len > max_avg_len:
            max_avg_len = avg_len
            desc_col = ci
    if desc_col is not None:
        roles["desc"] = desc_col
        assigned.add(desc_col)

    # 维度名列识别：剩余未标记列
    for ci in range(ncols):
        if ci in assigned:
            continue
        header = matrix[0][ci]
        # 取列名中非空且不包含数字的
        if header.strip() and not re.search(r'\d', header):
            roles["name"] = ci
            assigned.add(ci)
            break
    if "name" not in roles:
        # 自动生成
        for ci in range(ncols):
            if ci not in assigned:
                roles["name"] = ci
                assigned.add(ci)
                break

    return roles


def _forward_fill(matrix: list[list[str]]) -> list[list[str]]:
    """合并单元格前向填充（Forward Fill）。"""
    if len(matrix) < 2:
        return matrix
    result = [list(row) for row in matrix]  # 深拷贝
    for ri in range(1, len(result)):
        for ci in range(len(result[ri])):
            if not result[ri][ci].strip():
                for r2 in range(ri - 1, -1, -1):
                    if ci < len(result[r2]) and result[r2][ci].strip():
                        result[ri][ci] = result[r2][ci]
                        break
    return result


def _detect_level(cell_text: str) -> tuple[int, str, str]:
    """检测多级编号格式，返回 (level, clean_name, format_type)。

    格式 A: ^(\d+)(\.(\d+))?  → Level 1/2
    格式 B: ^([一二三四五六七八九十]+)[、.．] → Level 1
    格式 C: ^（([一二三四五六七八九十]+)） → Level 2
    格式 D: ^第([一二三四五六七八九十]+)章 → Level 1
    """
    text = cell_text.strip()
    orig = text

    # 格式 A: 1.1 → level 2, 1 → level 1
    m = re.match(r'^(\d+)(?:\.(\d+))?\s*[.．、\s]*(.*)', text)
    if m:
        main_num = m.group(1)
        sub_num = m.group(2)
        rest = (m.group(3) or "").strip()
        if sub_num:
            return (2, rest, "A")
        if rest:
            return (1, rest, "A")
        return (1, text, "A")

    # 格式 B: 一、 xxx
    m = re.match(r'^([一二三四五六七八九十]+)[、.．\s]+(.*)', text)
    if m:
        rest = (m.group(2) or "").strip()
        return (1, rest, "B")

    # 格式 C: （一）xxx
    m = re.match(r'^[（(]([一二三四五六七八九十]+)[)）]\s*(.*)', text)
    if m:
        rest = (m.group(2) or "").strip()
        return (2, rest or text, "C")

    # 格式 D: 第一章 xxx
    m = re.match(r'^第([一二三四五六七八九十]+)章\s*(.*)', text)
    if m:
        rest = (m.group(2) or "").strip()
        return (1, rest, "D")

    return (1, text, "flat")


def _matrix_to_dimensions(matrix: list[list[str]], col_roles: dict) -> list[Dimension]:
    """从标记了角色的矩阵中提取 Dimensions。"""
    dims = []
    seen_names: set[str] = set()

    name_col = col_roles.get("name")
    score_col = col_roles.get("score")
    desc_col = col_roles.get("desc")
    grade_col = col_roles.get("grade")

    for ri in range(1, len(matrix)):  # 跳过表头
        row = matrix[ri]

        # 提取名称
        dim_name = ""
        if name_col is not None and name_col < len(row):
            raw_name = row[name_col].strip()
            if raw_name:
                # 去掉编号前缀
                _, clean, _ = _detect_level(raw_name)
                dim_name = clean or raw_name

        if not dim_name:
            continue

        # 去重
        if dim_name in seen_names:
            continue
        seen_names.add(dim_name)

        # 提取分数
        score = 0
        if score_col is not None and score_col < len(row):
            score_text = row[score_col].strip()
            m = re.search(r'(\d+(?:\.\d+)?)', score_text)
            if m:
                score = int(float(m.group(1)))
                if not (1 <= score <= 100):
                    score = 0

        if score <= 0:
            continue

        # 提取细则
        criteria = ""
        if desc_col is not None and desc_col < len(row):
            criteria = row[desc_col].strip()
        elif score_col is not None and score_col < len(row):
            criteria = row[score_col].strip()

        dims.append(Dimension(name=dim_name, weight=score, criteria=criteria))

    return dims


def _enrich_dimension_criteria(dims: list[Dimension]):
    """增强维度描述：对缺乏细则的维度生成检查项。

    Spec §3.1 第二层第5步：关键词抽取（jieba分词 + 过滤停用词）。
    """
    for d in dims:
        if len(d.criteria) < 10:
            d.criteria = (
                f"核心评估意图：评估{d.name}方面表现。"
                f"检查要项：{d.name}的完整性和质量"
            )


def _extract_keywords(text: str) -> list[str]:
    """使用 jieba 分词，过滤停用词，保留长度 ≥ 2 的词。"""
    try:
        import jieba
        # 简易停用词表（常见中文停用词）
        stopwords = {
            "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
            "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
            "没有", "看", "好", "自己", "这", "他", "她", "它", "们", "那", "些",
            "之", "与", "及", "但", "或", "被", "把", "对", "等", "从", "而",
            "以", "及", "其", "中", "还", "又", "可", "将", "并", "为", "所",
            "能", "得", "于", "过", "来", "让", "向", "用", "因", "所以", "因为",
            "如果", "虽然", "但是", "不过", "而且", "并且", "或者", "对于", "关于",
        }
        words = jieba.lcut(text)
        return list(dict.fromkeys(w for w in words if len(w) >= 2 and w not in stopwords))
    except ImportError:
        # jieba 未安装时回退到简单分词
        import re
        pattern = re.compile(r'[一-鿿]{2,}')
        return list(dict.fromkeys(pattern.findall(text)))


# ── Layer 2: 原有正则匹配（保持为降级策略） ──────────────────

def _extract_table(text: str) -> list[Dimension]:
    dims = []
    lines = text.split("\n")

    for line in lines:
        raw_line = line.strip()
        if not raw_line:
            continue

        line = raw_line.lstrip("|").strip().rstrip("|").strip()

        if re.match(r'^[\s\-:]+$', line):
            continue

        # 尝试 tab 分隔
        parts = [p.strip() for p in re.split(r'[\t]+', raw_line) if p.strip()]
        if len(parts) >= 3:
            try:
                num = int(parts[0])
                name = parts[1]
                score = int(parts[2])
                if 1 <= score <= 100 and 2 <= len(name) <= 100:  # 放大到 100 字限制
                    name = re.sub(r'^\d+[、．.\s]+', '', name)
                    # 修复：移除 name[:20] 的硬截断，完整保留维度
                    dims.append(Dimension(name=name.strip(), weight=score, criteria=raw_line[:120]))
                    continue
            except ValueError:
                pass

        # 尝试管道符分隔
        pipe_parts = [p.strip() for p in re.split(r'\s*\|\s*', raw_line) if p.strip()]
        if len(pipe_parts) >= 3:
            try:
                num = int(pipe_parts[0])
                name = pipe_parts[1]
                score = int(pipe_parts[2])
                if 1 <= score <= 100 and 2 <= len(name) <= 100:
                    name = re.sub(r'^\d+[、．.\s]+', '', name)
                    # 修复：完整保留维度名称
                    dims.append(Dimension(name=name.strip(), weight=score, criteria=raw_line[:120]))
                    continue
            except ValueError:
                pass

        # 尝试空格/制表符分隔
        m = re.search(r'(\d+)\s+[\t ]+(.+?)\s+[\t ]+(\d+)', raw_line)
        if m:
            name = m.group(2).strip()
            score = int(m.group(3))
            if 1 <= score <= 100 and 2 <= len(name) <= 100:
                name = re.sub(r'^\d+[、．.\s]+', '', name)
                # 修复：完整保留维度名称
                dims.append(Dimension(name=name.strip(), weight=score, criteria=raw_line[:120]))

    return dims

def _extract_named_paren(text: str) -> list[Dimension]:
    dims = []
    seen = set()
    for m in re.finditer(r'([一-鿿\w]{2,50})\s*[（(]\s*(\d+)\s*[分）)]', text):
        name = m.group(1).strip()
        score = int(m.group(2))
        if 1 <= score <= 100 and name not in seen:
            seen.add(name)
            dims.append(Dimension(name=name, weight=score, criteria=m.group(0)))
    return dims


def _extract_named_colon(text: str) -> list[Dimension]:
    dims = []
    seen = set()
    for m in re.finditer(r'([一-鿿\w]{2,50})\s*[：:]\s*(\d+)\s*[分%]', text):
        name = m.group(1).strip()
        score = int(m.group(2))
        if 1 <= score <= 100 and name not in seen:
            seen.add(name)
            dims.append(Dimension(name=name, weight=score, criteria=m.group(0)))
    return dims


def _extract_simple(text: str) -> list[Dimension]:
    dims = []
    seen = set()
    parts = re.split(r'[、，,；;]', text)
    for part in parts:
        m = re.search(r'([一-鿿\w]{2,50})\s*(\d+)\s*[分%]', part.strip())
        if m:
            name = m.group(1).strip()
            score = int(m.group(2))
            if 5 <= score <= 100 and name not in seen:
                seen.add(name)
                dims.append(Dimension(name=name, weight=score, criteria=part.strip()))
    return dims


def _extract_markdown_table(text: str) -> list[Dimension]:
    dims = []
    seen = set()
    lines = text.split("\n")
    table_start = -1
    
    for i, line in enumerate(lines):
        if line.strip().startswith("|") and "|" in line[1:]:
            if table_start == -1:
                table_start = i
        elif table_start >= 0:
            break
    
    if table_start == -1:
        return dims
    
    headers = []
    data_start = -1
    
    for i in range(table_start, min(table_start + 10, len(lines))):
        line = lines[i].strip().strip("|")
        if not line:
            continue
        parts = [p.strip() for p in line.split("|") if p.strip()]
        if len(parts) >= 2:
            if i == table_start:
                headers = parts
            elif line.startswith(":-") or line.startswith("-"):
                data_start = i + 1
            elif data_start > 0:
                try:
                    name_col = 0
                    score_col = -1
                    for ci, h in enumerate(headers):
                        if "分" in h or "值" in h or "权重" in h:
                            score_col = ci
                        elif "维度" in h or "项目" in h or "指标" in h:
                            name_col = ci
                    
                    if score_col < 0:
                        score_col = min(len(parts) - 1, 1)
                    
                    name = parts[name_col]
                    score_text = parts[score_col]
                    
                    m = re.search(r'(\d+(?:\.\d+)?)', score_text)
                    if m:
                        score = int(float(m.group(1)))
                        if 1 <= score <= 100 and name.strip() and name not in seen:
                            seen.add(name.strip())
                            criteria = "|".join(parts) if len(parts) > 2 else ""
                            dims.append(Dimension(name=name.strip(), weight=score, criteria=criteria))
                except Exception:
                    continue
    
    return dims


def _extract_numbered_list(text: str) -> list[Dimension]:
    dims = []
    seen = set()
    
    patterns = [
        r'^\s*\d+\.\s+(.+?)\s*(\d+)\s*[分%]',
        r'^\s*\d+\、\s+(.+?)\s*(\d+)\s*[分%]',
        r'^\s*[（(]\d+[)）]\s+(.+?)\s*(\d+)\s*[分%]',
        r'^\s*第[一二三四五六七八九十]+[章节]\s+(.+?)\s*(\d+)\s*[分%]',
    ]
    
    lines = text.split("\n")
    for line in lines:
        for pattern in patterns:
            m = re.match(pattern, line.strip())
            if m:
                name = m.group(1).strip()
                score = int(m.group(2))
                if 1 <= score <= 100 and name and name not in seen:
                    seen.add(name)
                    dims.append(Dimension(name=name, weight=score, criteria=line.strip()))
                    break
    
    return dims


KEYWORD_GROUPS = [
    ("选题", ["选题", "题目"]),
    ("格式规范", ["格式", "规范", "排版"]),
    ("创新立意", ["创新", "立意", "新颖", "构思"]),
    ("设计", ["设计", "架构", "方案"]),
    ("实现", ["实现", "开发", "编码", "代码"]),
    ("搭建", ["搭建", "部署", "配置"]),
    ("功能", ["功能", "完整", "需求"]),
    ("报告文档", ["报告", "文档", "论文"]),
    ("测试验证", ["测试", "实验", "验证"]),
]


def _extract_keyword_fallback(text: str) -> list[Dimension]:
    found = []
    for name, keywords in KEYWORD_GROUPS:
        if any(kw in text for kw in keywords):
            score = _find_score_near(text, keywords)
            found.append(Dimension(name=name, weight=score or 20,
                                   criteria=f"根据文档要求对「{name}」进行评分"))
    return found[:8]


def _find_score_near(text: str, keywords: list[str]) -> Optional[int]:
    for kw in keywords:
        for m in re.finditer(rf'{kw}[^。\n]*?(\d+)\s*[分%]', text):
            w = int(m.group(1))
            if 1 <= w <= 100:
                return w
        for m in re.finditer(rf'(\d+)\s*[分%][^。\n]{0,30}{kw}', text):
            w = int(m.group(1))
            if 1 <= w <= 100:
                return w
    return None


def normalize_weights(dims: list[Dimension]) -> list[Dimension]:
    if not dims:
        return dims
    total = sum(d.weight for d in dims)
    if total == 100:
        return dims
    if total > 0:
        for d in dims:
            d.weight = max(round(d.weight / total * 100), 1)
        diff = 100 - sum(d.weight for d in dims)
        if diff != 0 and dims:
            dims[-1].weight += diff
    return dims


def dimensions_to_rubric_schema(dims: list[Dimension], parse_method: str = "table") -> "RubricSchema":
    """将 Dimension 列表转换为 Spec §3.1 要求的 RubricSchema。

    为每个维度生成 id（D001-Dxxx）、提取关键词（jieba）、
    检测层级、写入 parse_method/flat_mode。
    """
    from app.core.models import RubricDimensionSchema, RubricSchema

    dimensions = []
    flat_mode = True
    for i, d in enumerate(dims):
        # 检测层级
        level, clean_name, _ = _detect_level(d.name) if d.name else (1, d.name, "")
        if level > 1:
            flat_mode = False

        # 关键词提取
        keywords = _extract_keywords(f"{clean_name or d.name} {d.criteria}")

        dimensions.append(RubricDimensionSchema(
            id=f"D{i+1:03d}",
            name=clean_name or d.name,
            full_score=d.weight or 0,
            criteria=d.criteria,
            keywords=keywords,
            level=level,
            parent_id=None if level == 1 else f"D{i:03d}" if i > 0 else None,
        ))

    return RubricSchema(
        dimensions=dimensions,
        total_score=100,
        flat_mode=flat_mode,
        parse_method=parse_method,
    )


async def store_rubric_embeddings(schema: "RubricSchema") -> None:
    """调用云端 Embedding 模型将细则文本转为 128 维浮点向量，存入 Redis。

    Spec §3.1第二层第5步。
    当前使用简单文本哈希模拟向量存储，实际部署时替换为真实 Embedding API。
    """
    try:
        from app.services.redis_client import store_embedding

        for dim in schema.dimensions:
            # 用哈希模拟128维嵌入向量（实际部署时调用 Embedding API）
            import hashlib, random
            seed = hashlib.md5(f"{dim.name}:{dim.criteria}".encode()).hexdigest()
            rng = random.Random(seed)
            vector = [rng.uniform(-1.0, 1.0) for _ in range(128)]
            await store_embedding(dim.id, vector)
    except Exception as e:
        logger.warning("[Embedding] 存储向量失败: %s", e)


# ─── 评分（多 Agent 编排） ──────────────────────────────────────────

async def score_all(reports: list[Report], rubric: Rubric,
                    report_type: ReportType = ReportType.other,
                    max_concurrency: int = 5) -> tuple[list[ScoreResult], list[dict]]:
    """使用多 Agent 流水线批量评分。

    Args:
        max_concurrency: 并发评分的报告数。Flash 免费可设高一些。
    """
    from app.llm import get_llm_adapter
    from app.services.agent_orchestrator import AgentOrchestrator

    adapter = get_llm_adapter()
    orchestrator = AgentOrchestrator(adapter)

    scores, errors = await orchestrator.score_all(
        reports=reports,
        rubric=rubric,
        report_type=report_type,
        max_concurrency=max_concurrency,
    )

    return scores, errors


def export_excel(scores: list[ScoreResult], task_id: str, output_dir: str, student_excel_data: Optional[list] = None, rubric_dim_names: Optional[list] = None) -> str:
    """生成 Excel 评分表（保持原样）。"""
    wb = Workbook()
    if not scores:
        ws = wb.active
        ws.title = "评分结果"
        ws.cell(row=1, column=1, value="无评分结果")
    else:
        ws = wb.active
        ws.title = "评分汇总"
        dim_names = [ds.dimension for ds in scores[0].dimension_scores] if scores[0].dimension_scores else ["未成功提取维度"]
        headers = ["学生姓名", "总分", "学科校验"]

        has_student_data = student_excel_data is not None and rubric_dim_names is not None
        if has_student_data:
            for d in dim_names:
                headers.append(f"AI-{d}")
            headers.append("AI总分")
            for d in dim_names:
                headers.append(f"教师-{d}")
        else:
            headers += dim_names

        hfill = PatternFill("solid", fgColor="4361ee")
        hfont = Font(color="FFFFFF", bold=True, size=11)
        for col, h in enumerate(headers, 1):
            c = ws.cell(row=1, column=col, value=h)
            c.fill = hfill
            c.font = hfont
            c.alignment = Alignment(horizontal="center")

        for ri, s in enumerate(scores, 2):
            ws.cell(row=ri, column=1, value=s.student_id)
            ws.cell(row=ri, column=2, value=s.total_score)

            subject_check = "正常"
            if s.total_score == 0:
                lower_comment = s.summary_comment.lower() if s.summary_comment else ""
                if any(kw in lower_comment for kw in ["无关", "不属于", "不匹配", "不是本", "学科不符"]):
                    subject_check = "学科不符"
            ws.cell(row=ri, column=3, value=subject_check)

            if has_student_data:
                col = 4
                for ds in s.dimension_scores:
                    ws.cell(row=ri, column=col, value=ds.score)
                    col += 1
                ws.cell(row=ri, column=col, value=s.total_score)
                col += 1
                student_name = s.student_id
                matched_row = None
                if student_excel_data:
                    for row_data in student_excel_data:
                        row_name = str(row_data.get(list(row_data.keys())[0], ""))
                        if student_name in row_name or row_name in student_name:
                            matched_row = row_data
                            break
                for dn in dim_names:
                    teacher_val = ""
                    if matched_row and dn in matched_row:
                        teacher_val = matched_row[dn]
                    ws.cell(row=ri, column=col, value=teacher_val)
                    col += 1
            else:
                for di, ds in enumerate(s.dimension_scores):
                    ws.cell(row=ri, column=4 + di, value=ds.score)

        ws.column_dimensions["A"].width = 22
        ws.column_dimensions["B"].width = 10
        for i in range(len(dim_names)):
            ws.column_dimensions[get_column_letter(3 + i)].width = 16

        for s in scores:
            if not s.dimension_scores:
                continue
            sn = s.student_id[:31]
            ws2 = wb.create_sheet(title=sn)
            ws2.column_dimensions["A"].width = 20
            ws2.column_dimensions["D"].width = 80

            ws2.cell(row=1, column=1, value="维度").font = Font(bold=True)
            ws2.cell(row=1, column=2, value="得分").font = Font(bold=True)
            ws2.cell(row=1, column=3, value="满分").font = Font(bold=True)
            ws2.cell(row=1, column=4, value="评分理由").font = Font(bold=True)

            for i, ds in enumerate(s.dimension_scores, 2):
                ws2.cell(row=i, column=1, value=ds.dimension)
                ws2.cell(row=i, column=2, value=ds.score)
                ws2.cell(row=i, column=3, value=ds.max_score)
                ws2.cell(row=i, column=4, value=ds.reason).alignment = Alignment(wrap_text=True)

            sr = len(s.dimension_scores) + 3
            ws2.cell(row=sr, column=1, value="总体评语").font = Font(bold=True)
            ws2.cell(row=sr, column=2, value=s.summary_comment)

    path = os.path.join(output_dir, f"{task_id}.xlsx")
    wb.save(path)
    return path