"""Excel 成绩表生成 — 支持教师模板填充和系统新建。"""
import logging
import os
import re as re_mod

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.core.models import Rubric, ScoreResult

logger = logging.getLogger("uvicorn")

AI_FILL = PatternFill("solid", fgColor="EBF5FB")
HEADER_FILL = PatternFill("solid", fgColor="4361ee")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)


def generate_excel(
    scores: list[ScoreResult],
    output_path: str,
    rubric: Rubric,
    teacher_excel_path: str | None = None,
) -> str:
    """生成评分 Excel。

    如果 teacher_excel_path 存在，填入教师模板；
    否则从零创建 Excel。
    """
    dim_names = [d.name for d in rubric.dimensions]
    has_experiment_num = (
        any(s.experiment_number for s in scores)
        or any(s.experiment_scores for s in scores)
    )

    if teacher_excel_path and os.path.exists(teacher_excel_path):
        _fill_teacher_template(scores, teacher_excel_path, output_path, dim_names)
    else:
        _create_new_excel(scores, output_path, dim_names, has_experiment_num)
    logger.info("[Excel] 生成评分 Excel: %s", output_path)
    return output_path


# ── 教师模板填充 ────────────────────────────────────

def _fill_teacher_template(
    scores: list[ScoreResult],
    excel_path: str,
    output_path: str,
    dim_names: list[str],
) -> str:
    """将 AI 评分填入教师上传的 Excel 模板，保存到 output_path。"""
    wb = load_workbook(excel_path)

    for ws in wb.worksheets:
        header = _find_header(ws)
        if header is None:
            continue

        header_row_idx, student_col_idx = header
        exp_dim_columns, exp_total_col, flat_dim_columns, flat_total_col = _parse_template_columns(ws, header_row_idx)

        if student_col_idx is None:
            continue

        # 检测列类型：有实验前缀列还是平铺维度列
        has_exp_columns = bool(exp_dim_columns)

        for s in scores:
            file_student_id = _extract_student_id(s)
            _fill_score_row(
                ws, s, header_row_idx, student_col_idx,
                file_student_id, exp_dim_columns, exp_total_col,
                flat_dim_columns=flat_dim_columns, flat_total_col=flat_total_col,
            )

    wb.save(output_path)
    return output_path


def _find_header(ws) -> tuple[int, int | None] | None:
    """找到表头行和学号列索引。"""
    max_row = ws.max_row or 0
    for r_idx, row in enumerate(
        ws.iter_rows(min_row=1, max_row=min(10, max_row), values_only=True), 1,
    ):
        row_vals = [str(c) if c is not None else "" for c in row]
        if not any("学号" in v for v in row_vals):
            continue
        student_col = None
        for i, h in enumerate(row_vals):
            if "学号" in str(h).strip():
                student_col = i
                break
        return r_idx, student_col
    return None


def _parse_template_columns(ws, header_row: int):
    """解析模板表头中实验相关的列，以及平铺维度列。"""
    exp_dim_columns: dict[str, list[tuple[int, str]]] = {}
    exp_total_col: dict[str, int] = {}
    flat_dim_columns: list[tuple[int, str]] = []  # 平铺维度 (col_idx, col_header)
    flat_total_col: int | None = None

    # 非维度头的排除关键词
    skip_labels = {"序号", "姓名", "名次", "排名", "学生姓名", "姓名"}

    for cell in ws[header_row]:
        if cell.value is None:
            continue
        h = str(cell.value).strip()
        if "学号" in h:
            continue
        col_idx = cell.column - 1  # 0-based

        # 实验前缀列：实验一-选题格式
        m = re_mod.match(r"(实验[一二三四五六七八九十\d]+)[-－](.+)", h)
        if m:
            exp_num = m.group(1)
            suffix = m.group(2)
            if "总分" in suffix or "总评" in suffix:
                exp_total_col[exp_num] = col_idx
            else:
                dim_part = re_mod.sub(r"\s*\d+\s*分?$", "", suffix).strip()
                exp_dim_columns.setdefault(exp_num, []).append((col_idx, dim_part))
            continue

        # 平铺列：总分列
        bare = re_mod.sub(r"\s*\(.*?\)\s*", "", h).strip()
        if "总分" in bare or "总评" in bare or "总得分" in bare:
            flat_total_col = col_idx
            continue

        # 平铺列：维度列 — 去掉前导编号和后缀分数
        dim_part = re_mod.sub(r"^\d+\s*[.、．\s]*", "", h)
        dim_part = re_mod.sub(r"\s*\(?\d+\s*分?\)?\s*$", "", dim_part).strip()
        if dim_part in skip_labels or len(dim_part) < 2:
            continue
        flat_dim_columns.append((col_idx, dim_part))

    return exp_dim_columns, exp_total_col, flat_dim_columns, flat_total_col


def _aggregate_dim_scores(experiment_scores):
    """聚合各实验的维度分数，取平均值。"""
    from collections import defaultdict
    sums = defaultdict(list)
    for exp in experiment_scores:
        for ds in exp.dimension_scores:
            if ds.score is not None:
                sums[ds.dimension].append(ds.score)
    return {k: sum(v) / len(v) for k, v in sums.items()}


def _extract_student_id(s: ScoreResult) -> str:
    nums = re_mod.findall(r"\d{6,}", s.filename)
    return nums[0] if nums else s.student_id


def _fill_score_row(ws, s: ScoreResult, header_row, student_col, file_student_id,
                    exp_dim_columns, exp_total_col,
                    flat_dim_columns=None, flat_total_col=None):
    """在模板中查找学生行并填入分数。"""
    for row in ws.iter_rows(min_row=header_row + 1, max_row=ws.max_row):
        raw = row[student_col].value
        if raw is None:
            continue
        if isinstance(raw, float):
            cell_val = str(int(raw)).strip()
        else:
            cell_val = str(raw).strip().split(".")[0]
        if not cell_val:
            continue
        # 匹配学号：支持 文件名提取的ID / 成绩数据中的student_id / 包含关系
        if not (cell_val == file_student_id or cell_val in s.filename or file_student_id in cell_val
                or cell_val == s.student_id or s.student_id in cell_val or file_student_id in cell_val):
            continue
        row_num = row[0].row

        # 多实验模式：实验前缀列
        if exp_dim_columns:
            for exp in s.experiment_scores:
                cols = exp_dim_columns.get(exp.experiment_number, [])
                for idx, ds in enumerate(exp.dimension_scores):
                    if idx < len(cols):
                        col_idx = cols[idx][0] + 1
                        ws.cell(row=row_num, column=col_idx).value = float(ds.score)
                        ws.cell(row=row_num, column=col_idx).fill = AI_FILL
                if exp.experiment_number in exp_total_col:
                    col = exp_total_col[exp.experiment_number] + 1
                    ws.cell(row=row_num, column=col).value = exp.total_score
                    ws.cell(row=row_num, column=col).fill = AI_FILL

            # 单实验模式：填入 flat dimension_scores
            if not s.experiment_scores and s.dimension_scores:
                first_exp_cols = next(iter(exp_dim_columns.values()), None)
                if first_exp_cols:
                    for idx, ds in enumerate(s.dimension_scores):
                        if idx < len(first_exp_cols):
                            col_idx = first_exp_cols[idx][0] + 1
                            ws.cell(row=row_num, column=col_idx).value = float(ds.score)
                            ws.cell(row=row_num, column=col_idx).fill = AI_FILL

        # 平铺维度列模式
        if flat_dim_columns:
            if s.experiment_scores:
                # 聚合各实验维度分数取平均
                dim_avgs = _aggregate_dim_scores(s.experiment_scores)
                for idx, (col_idx, _) in enumerate(flat_dim_columns):
                    if idx < len(s.dimension_scores):
                        dim_name = s.dimension_scores[idx].dimension
                        score_val = dim_avgs.get(dim_name)
                        if score_val is not None:
                            ws.cell(row=row_num, column=col_idx + 1).value = float(score_val)
                            ws.cell(row=row_num, column=col_idx + 1).fill = AI_FILL
            else:
                for idx, (col_idx, _) in enumerate(flat_dim_columns):
                    if idx < len(s.dimension_scores):
                        ws.cell(row=row_num, column=col_idx + 1).value = float(s.dimension_scores[idx].score)
                        ws.cell(row=row_num, column=col_idx + 1).fill = AI_FILL

            # 总分列
            if flat_total_col is not None:
                ws.cell(row=row_num, column=flat_total_col + 1).value = s.total_score
                ws.cell(row=row_num, column=flat_total_col + 1).fill = AI_FILL
        break


# ── 新建 Excel ──────────────────────────────────────

def _create_new_excel(
    scores: list[ScoreResult],
    output_path: str,
    dim_names: list[str],
    has_experiment_num: bool,
) -> str:
    """从零创建评分 Excel。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "评分汇总"

    # 表头
    headers = _build_summary_headers(has_experiment_num, dim_names)
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = Alignment(horizontal="center")

    # 数据行
    row_ptr = 2
    for s in scores:
        row_ptr = _write_summary_row(ws, row_ptr, s, has_experiment_num, dim_names)

    # 列宽
    _set_column_widths(ws, has_experiment_num, dim_names)

    # 每人详情表
    for s in scores:
        _create_detail_sheet(wb, s)

    wb.save(output_path)
    logger.info("[Excel] 生成评分 Excel: %s", output_path)
    return output_path


def _build_summary_headers(has_experiment_num: bool, dim_names: list[str]) -> list[str]:
    if has_experiment_num:
        return ["实验编号", "学生学号/文件名", "总分", "学科校验"] + dim_names
    return ["学生学号/文件名", "总分", "学科校验"] + dim_names


def _write_summary_row(ws, row_ptr: int, s: ScoreResult,
                        has_experiment_num: bool, dim_names: list[str]) -> int:
    if s.experiment_scores:
        for exp in s.experiment_scores:
            col = 1
            ws.cell(row=row_ptr, column=col, value=exp.experiment_number); col += 1
            ws.cell(row=row_ptr, column=col, value=s.student_id); col += 1
            ws.cell(row=row_ptr, column=col, value=exp.total_score); col += 1
            ws.cell(row=row_ptr, column=col, value=_subject_check(s)); col += 1
            for ds in exp.dimension_scores:
                ws.cell(row=row_ptr, column=col, value=ds.score); col += 1
            row_ptr += 1
    else:
        col = 1
        if has_experiment_num:
            ws.cell(row=row_ptr, column=col, value=s.experiment_number); col += 1
        ws.cell(row=row_ptr, column=col, value=s.student_id); col += 1
        ws.cell(row=row_ptr, column=col, value=s.total_score); col += 1
        ws.cell(row=row_ptr, column=col, value=_subject_check(s)); col += 1
        for ds in s.dimension_scores:
            ws.cell(row=row_ptr, column=col, value=ds.score); col += 1
        row_ptr += 1
    return row_ptr


def _subject_check(s: ScoreResult) -> str:
    if s.total_score == 0:
        lower = (s.summary_comment or "").lower()
        if any(kw in lower for kw in ["无关", "不属于", "不匹配", "不是本", "学科不符"]):
            return "学科不符"
    return "正常"


def _set_column_widths(ws, has_experiment_num: bool, dim_names: list[str]):
    offset = 4  # 学号/总分/学科校验
    if has_experiment_num:
        ws.column_dimensions["A"].width = 12
        ws.column_dimensions["B"].width = 22
        ws.column_dimensions["C"].width = 10
    else:
        ws.column_dimensions["A"].width = 22
        ws.column_dimensions["B"].width = 10
        ws.column_dimensions["C"].width = 10
    for i in range(len(dim_names)):
        ws.column_dimensions[get_column_letter(offset + i)].width = 16


def _create_detail_sheet(wb: Workbook, s: ScoreResult):
    """为单个学生创建详情 sheet。"""
    sn = s.student_id[:31]
    ws2 = wb.create_sheet(title=sn)

    if s.experiment_scores:
        row_num = 1
        for exp in s.experiment_scores:
            ws2.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=4)
            ws2.cell(row=row_num, column=1, value=exp.experiment_number).font = Font(bold=True, size=12)
            row_num += 1
            for ci, txt in enumerate(["维度", "得分", "满分", "评分理由"], 1):
                ws2.cell(row=row_num, column=ci, value=txt).font = Font(bold=True)
            row_num += 1
            for ds in exp.dimension_scores:
                ws2.cell(row=row_num, column=1, value=ds.dimension)
                ws2.cell(row=row_num, column=2, value=ds.score)
                ws2.cell(row=row_num, column=3, value=ds.max_score)
                ws2.cell(row=row_num, column=4, value=ds.reason).alignment = Alignment(wrap_text=True)
                row_num += 1
            ws2.cell(row=row_num, column=1, value="实验评语").font = Font(bold=True)
            ws2.cell(row=row_num, column=2, value=exp.summary_comment)
            row_num += 2
    else:
        ws2.column_dimensions["A"].width = 20
        ws2.column_dimensions["D"].width = 80
        for ci, txt in enumerate(["维度", "得分", "满分", "评分理由"], 1):
            ws2.cell(row=1, column=ci, value=txt).font = Font(bold=True)
        for i, ds in enumerate(s.dimension_scores, 2):
            ws2.cell(row=i, column=1, value=ds.dimension)
            ws2.cell(row=i, column=2, value=ds.score)
            ws2.cell(row=i, column=3, value=ds.max_score)
            ws2.cell(row=i, column=4, value=ds.reason).alignment = Alignment(wrap_text=True)
        sr = len(s.dimension_scores) + 3
        ws2.cell(row=sr, column=1, value="总体评语").font = Font(bold=True)
        ws2.cell(row=sr, column=2, value=s.summary_comment)
