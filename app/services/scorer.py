import asyncio, re, os
from typing import Optional
import logging

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter

from app.core.models import Rubric, Report, ScoreResult, Dimension

logger = logging.getLogger("uvicorn")


def score_rubric_keywords(text: str) -> Optional[Rubric]:
    """从文档原文中提取评分维度。"""
    dims = _extract_table(text)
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


# ─── 提取策略（修复截断问题） ──────────────────────────────────────────────────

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


# ─── 评分并发控制（彻底解决连接卡死的核心） ────────────────────────────────────

async def score_all(reports: list[Report], rubric: Rubric) -> tuple[list[ScoreResult], list[dict]]:
    """引入 Semaphore 并发锁，确保本地大模型不被冲垮卡死。"""
    from app.llm import get_llm_adapter
    adapter = get_llm_adapter()

    # 1. 预检空报告
    for r in reports:
        r._auto_reject = False
        r._reject_reason = None
        text = r.text.strip() if r.text else ""
        if len(text) < 10:
            r._auto_reject = True
            r._reject_reason = "内容为空"

    # 2. 核心控制：本地大模型推荐并发数设为 1 或 2（千万不能无限并发！）
    # 这会形成一个有序队列，前一个报告评完，下一个才会连接 AI
    sem = asyncio.Semaphore(1)

    async def _safe_score_task(report: Report, rub: Rubric):
        async with sem:
            logger.info(f"[scorer] 开始连接 AI 评估报告: {report.filename}")
            try:
                # 确保你的 adapter.score 内部调用大模型时，有设置 timeout=300
                res = await adapter.score(report, rub)
                logger.info(f"[scorer] 报告评分成功: {report.filename}")
                return res
            except Exception as e:
                logger.error(f"[scorer] 报告评分连接 AI 失败: {report.filename}, 错误: {str(e)}")
                raise e

    # 3. 创建受控的链路上拉任务
    tasks = []
    valid_reports = [r for r in reports if not getattr(r, '_auto_reject', False)]
    for r in valid_reports:
        tasks.append(_safe_score_task(r, rubric))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    scores = []
    errors = []
    ri = 0
    for r in reports:
        if getattr(r, '_auto_reject', False):
            scores.append(ScoreResult(
                student_id=r.student_id, filename=r.filename,
                dimension_scores=[],
                total_score=0, total_max=100,
                summary_comment=f"自动拒绝：{getattr(r, '_reject_reason', '内容不足')}",
            ))
        else:
            res = results[ri]; ri += 1
            if isinstance(res, Exception):
                errors.append({"filename": r.filename, "error": str(res)[:200]})
                # 产生错误时给予一个兜底分数对象，防止上层路由崩溃
                scores.append(ScoreResult(
                    student_id=r.student_id, filename=r.filename,
                    dimension_scores=[], total_score=0, total_max=100,
                    summary_comment=f"评分连接AI超时或异常: {str(res)[:100]}",
                ))
            else:
                scores.append(res)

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