"""评分依据 DOCX 生成 — 支持多实验 / 单实验模式。"""
import logging

from docx import Document as DocxDoc
from docx.shared import Pt

from app.core.models import ScoreResult

logger = logging.getLogger("uvicorn")


def generate_rationale(scores: list[ScoreResult], output_path: str) -> str:
    """生成评分依据 DOCX，保存到文件。"""
    doc = DocxDoc()
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading("评分依据", level=1)

    for s in scores:
        heading = f"{s.student_id or s.filename} — {s.total_score:.1f}分"
        doc.add_heading(heading, level=2)

        if s.experiment_scores:
            _write_experiments(doc, s)
        else:
            _write_single_experiment(doc, s)

    doc.save(output_path)
    logger.info("[DOCX] 生成评分依据: %s", output_path)
    return output_path


def _write_experiments(doc: DocxDoc, s: ScoreResult):
    for exp in s.experiment_scores:
        doc.add_heading(f"{exp.experiment_number} 评分详情", level=3)
        table = doc.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        for i, txt in enumerate(["维度", "得分", "满分", "评分理由"]):
            table.rows[0].cells[i].text = txt
        for ds in exp.dimension_scores:
            row = table.add_row().cells
            row[0].text = ds.dimension
            row[1].text = _score_str(ds.score)
            row[2].text = _score_str(ds.max_score)
            row[3].text = ds.reason
        doc.add_paragraph(f"{exp.experiment_number}评语：{exp.summary_comment}")


def _write_single_experiment(doc: DocxDoc, s: ScoreResult):
    exp_label = s.experiment_number or "实验报告"
    doc.add_heading(f"{exp_label} 评分详情", level=3)
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for i, txt in enumerate(["维度", "得分", "满分", "评分理由"]):
        table.rows[0].cells[i].text = txt
    for ds in s.dimension_scores:
        row = table.add_row().cells
        row[0].text = ds.dimension
        row[1].text = _score_str(ds.score)
        row[2].text = _score_str(ds.max_score)
        row[3].text = ds.reason
    doc.add_paragraph(f"总体评语：{s.summary_comment}")


def _score_str(val: float) -> str:
    return str(int(val) if val == int(val) else f"{val:.1f}")
