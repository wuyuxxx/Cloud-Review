import os, asyncio, uuid, tempfile
from datetime import datetime
import re as re_mod
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from app.core.models import Rubric, Report
from app.core.config import UPLOAD_DIR, REPORT_DIR
from app.services.file_service import extract_any_archive, _extract_docx, _extract_doc_binary, _extract_pdf
from app.services.scorer import score_rubric_keywords, score_all
from app.llm import get_llm_adapter

router = APIRouter(prefix="/api")
tasks: dict[str, dict] = {}


@router.post("/upload-rubric")
async def upload_rubric(file: UploadFile = File(...)):
    content = await file.read()
    filename = (file.filename or "").lower()
    import tempfile, os as os_mod
    from docx import Document as DocxDocument
    if filename.endswith(".docx"):
        tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
        try:
            tmp.write(content);
            tmp_path = tmp.name
        finally:
            tmp.close()
        try:
            doc = DocxDocument(tmp_path)
            text = "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())
        finally:
            os_mod.unlink(tmp_path)
    elif filename.endswith(".doc"):
        tmp = tempfile.NamedTemporaryFile(suffix=".doc", delete=False)
        try:
            tmp.write(content);
            tmp_path = tmp.name
        finally:
            tmp.close()
        try:
            text = _extract_doc_binary(tmp_path, os.path.dirname(tmp_path))
        finally:
            os_mod.unlink(tmp_path)
    else:
        text = content.decode("utf-8", errors="replace")
    if not text.strip():
        raise HTTPException(400, "无法从文件中提取文本内容")
    rubric = score_rubric_keywords(text)
    table_dims = None
    if rubric and rubric.dimensions:
        table_dims = rubric.dimensions

    adapter = get_llm_adapter()
    try:
        import re as _re_clean
        # 🛠️ 完美修复：使用显式十六进制编码，彻底杜绝 bad character range 错误
        clean = _re_clean.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u2028-\u202f\ufeff\ufffe\uffff]', '', text)
        clean = clean.strip()[:2000]
        import sys as _sys
        try:
            print(f"[routes] sending to LLM text(len={len(clean)}): {repr(clean[:150])}", file=_sys.stderr)
        except UnicodeEncodeError:
            print(f"[routes] sending to LLM text(len={len(clean)})", file=_sys.stderr)
        llm_rubric = await adapter.parse_rubric(clean)
        rubric = llm_rubric
    except Exception as e:
        import sys as _sys
        try:
            print(f"[routes] LLM parse_rubric failed: {e}", file=_sys.stderr)
        except UnicodeEncodeError:
            print("[routes] LLM parse_rubric failed (encoding error)", file=_sys.stderr)

    if rubric and rubric.dimensions:
        total = sum(d.weight or 0 for d in rubric.dimensions)
        if total == 0:
            eq = 100 // len(rubric.dimensions)
            for d in rubric.dimensions:
                d.weight = eq
            rubric.dimensions[-1].weight = 100 - sum(d.weight for d in rubric.dimensions[:-1])
        elif total != 100:
            for d in rubric.dimensions:
                if d.weight is None:
                    d.weight = 0
            total = sum(d.weight for d in rubric.dimensions)
            if total > 0:
                for d in rubric.dimensions:
                    d.weight = round(d.weight / total * 100)
                diff = 100 - sum(d.weight for d in rubric.dimensions)
                if diff and rubric.dimensions:
                    rubric.dimensions[-1].weight += diff
    task_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
    tasks[task_id] = {"task_id": task_id, "status": "rubric_parsed", "rubric_raw": text,
                      "rubric_parsed": rubric.model_dump()}
    return {"task_id": task_id, "rubric": rubric.model_dump()}


@router.post("/confirm-rubric/{task_id}")
async def confirm_rubric(task_id: str, rubric: Rubric):
    if task_id not in tasks:
        raise HTTPException(404, "Task not found")
    tasks[task_id]["rubric_parsed"] = rubric.model_dump()
    tasks[task_id]["status"] = "rubric_confirmed"
    return {"status": "ok"}


@router.post("/upload-reports/{task_id}")
async def upload_reports(task_id: str, file: UploadFile = File(...)):
    if task_id not in tasks:
        raise HTTPException(404, "Task not found")
    zip_dir = os.path.join(UPLOAD_DIR, task_id)
    os.makedirs(zip_dir, exist_ok=True)
    zip_path = os.path.join(zip_dir, file.filename or "reports.zip")
    content = await file.read()
    with open(zip_path, "wb") as f:
        f.write(content)
    extract_path = os.path.join(REPORT_DIR, task_id)
    ext = os.path.splitext(file.filename or "")[1].lower()
    archive_exts = {".zip", ".7z", ".rar"}
    from pathlib import Path
    if ext in archive_exts:
        reports = extract_any_archive(zip_path, extract_path)
    else:
        Path(extract_path).mkdir(parents=True, exist_ok=True)
        import shutil
        saved_path = os.path.join(extract_path, file.filename or "report")
        shutil.move(zip_path, saved_path)
        reports = []
        from app.services.file_service import _extract_docx as ed, _extract_doc_binary as edb, _extract_pdf as epdf, \
            _infer_student_id
        text, images = "", []
        if ext == ".docx":
            text, images = ed(saved_path, extract_path)
        elif ext == ".doc":
            text = edb(saved_path, extract_path)
        elif ext == ".pdf":
            text = epdf(saved_path)
        if text.strip():
            student_id = _infer_student_id(Path(saved_path), Path(extract_path))
            reports.append(Report(id="report_0000", filename=file.filename or "report", text=text, images=images,
                                  student_id=student_id, extract_dir=str(extract_path)))
    t = tasks[task_id]
    report_meta = [
        {"id": r.id, "filename": r.filename, "text": r.text, "student_id": r.student_id, "extract_dir": r.extract_dir,
         "images": [{"index": img.index, "path": img.path, "mime_type": img.mime_type, "nearby_text": img.nearby_text}
                    for img in r.images]} for r in reports]
    t["reports"] = report_meta
    t["zip_path"] = zip_path
    t["extract_path"] = extract_path
    t["status"] = "reports_uploaded"
    t["total_reports"] = len(reports)
    return {"task_id": task_id, "reports": report_meta, "total": len(reports)}


@router.post("/upload-excel-score/{task_id}")
async def upload_excel_score(task_id: str, file: UploadFile = File(...)):
    if task_id not in tasks:
        raise HTTPException(404, "Task not found")
    content = await file.read()
    import tempfile
    original_name = file.filename or "成绩单.xlsx"
    excel_path = os.path.join(tempfile.gettempdir(), f"{task_id}_{original_name}")
    with open(excel_path, "wb") as f:
        f.write(content)
    tasks[task_id]["student_excel"] = excel_path
    tasks[task_id]["_excel_download_name"] = original_name
    return {"task_id": task_id, "status": "excel_uploaded", "filename": original_name}


@router.post("/start-scoring/{task_id}")
async def start_scoring(task_id: str):
    if task_id not in tasks:
        raise HTTPException(404, "Task not found")
    t = tasks[task_id]
    if not t.get("reports"):
        raise HTTPException(400, "缺少报告，请先上传报告")

    import json
    from app.services.database import get_conn
    from app.services.similarity import find_similar_pairs
    from openpyxl.styles import Font, Alignment, PatternFill

    t["status"] = "processing"
    try:
        reports = [Report(**r) for r in t.get("reports", [])]
        rubric_parsed = Rubric(**t["rubric_parsed"]) if t.get("rubric_parsed") else None
        if not reports or not rubric_parsed:
            raise HTTPException(400, "缺少报告或评分细则")

        # 1. 查重检测
        try:
            pairs = find_similar_pairs([
                (hash(r.text[:100]), r.student_id, r.text) for r in reports
            ])
            conn = get_conn()
            cur = conn.cursor()
            for p in pairs:
                cur.execute(
                    "INSERT INTO similarity_checks (task_id, report_a_id, report_b_id, student_a, student_b, similarity) VALUES (%s,%s,%s,%s,%s,%s)",
                    (task_id, p["report_a_id"], p["report_b_id"], p["student_a"], p["student_b"], p["similarity"]),
                )
            conn.commit()
            cur.close()
            conn.close()
        except Exception:
            pass

        # 2. 评分（同步等待完成）
        scores, errors = await score_all(reports, rubric_parsed)
        dim_names = [d.name for d in rubric_parsed.dimensions]

        # 3. 写入 MySQL
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO scoring_tasks (id, rubric_raw, status, total_reports) VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE status=VALUES(status), total_reports=VALUES(total_reports)",
                (task_id, t.get("rubric_raw", ""), "completed", len(reports)),
            )
            for s in scores:
                cur.execute(
                    "INSERT INTO score_results (task_id, student_id, filename, total_score, total_max, dimensions, summary_comment, subject_check) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (task_id, s.student_id, s.filename, s.total_score, s.total_max,
                     json.dumps([ds.model_dump() for ds in s.dimension_scores], ensure_ascii=False),
                     s.summary_comment,
                     "学科不符" if (s.total_score == 0 and any(
                         kw in s.summary_comment.lower() for kw in ["无关", "不属于", "不匹配"])) else "正常"),
                )
            conn.commit()
            cur.close()
            conn.close()
        except Exception:
            pass

        # 4. Excel 导出与回填
        student_excel = t.get("student_excel")
        if student_excel and os.path.exists(student_excel):
            from openpyxl import load_workbook
            wb = load_workbook(student_excel)
            ai_fill = PatternFill("solid", fgColor="EBF5FB")
            for ws in wb.worksheets:
                headers = None
                header_row = None
                student_col_idx = None
                dim_col_indices = {}
                for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(10, ws.max_row), values_only=True), 1):
                    row_vals = [str(c) if c is not None else "" for c in row]
                    if not any("学号" in v for v in row_vals):
                        continue
                    headers = row_vals;
                    header_row = r_idx
                    for i, h in enumerate(headers):
                        if "学号" in h: student_col_idx = i
                        h_clean = re_mod.sub(r'^[\d\s、.．]+', '', h).strip()
                        h_clean = re_mod.sub(r'[（(]\d+[分）)].*', '', h_clean).strip()
                        for dn in dim_names:
                            if dn in h_clean or h_clean in dn: dim_col_indices[dn] = i
                    break

                if headers is None or student_col_idx is None: continue

                for s in scores:
                    nums_in_filename = re_mod.findall(r'\d{6,}', s.filename)
                    file_student_id = nums_in_filename[0] if nums_in_filename else s.student_id

                    for row in ws.iter_rows(min_row=header_row + 1, max_row=ws.max_row):
                        raw_cell_val = row[student_col_idx].value
                        if raw_cell_val is None: continue
                        # 🛠️ 修复核心：抹平 float 自动带 .0 的情况，转换成干净整齐的学号字符串进行比对
                        if isinstance(raw_cell_val, float):
                            cell_val = str(int(raw_cell_val)).strip()
                        else:
                            cell_val = str(raw_cell_val).strip().split('.')[0]

                        # 增加互包含容错性验证
                        if cell_val and (
                                cell_val == file_student_id or cell_val in s.filename or file_student_id in cell_val):
                            for ds in s.dimension_scores:
                                if ds.dimension in dim_col_indices:
                                    target = ws.cell(row=row[0].row, column=dim_col_indices[ds.dimension] + 1)
                                    target.value = ds.score
                                    target.fill = ai_fill
                            break
            wb.save(student_excel)
            result_excel = student_excel
        else:
            from openpyxl import Workbook
            from openpyxl.utils import get_column_letter
            wb = Workbook()
            ws = wb.active
            ws.title = "评分汇总"
            headers = ["学生学号/文件名", "总分", "学科校验"] + dim_names
            hbar_fill = PatternFill("solid", fgColor="4361ee")
            hfont = Font(color="FFFFFF", bold=True, size=11)
            for col, h in enumerate(headers, 1):
                c = ws.cell(row=1, column=col, value=h)
                c.fill = hbar_fill;
                c.font = hfont;
                c.alignment = Alignment(horizontal="center")
            for ri, s in enumerate(scores, 2):
                ws.cell(row=ri, column=1, value=s.student_id)
                ws.cell(row=ri, column=2, value=s.total_score)
                check_val = "正常"
                if s.total_score == 0:
                    lower = s.summary_comment.lower()
                    if any(kw in lower for kw in ["无关", "不属于", "不匹配", "不是本", "学科不符"]):
                        check_val = "学科不符"
                ws.cell(row=ri, column=3, value=check_val)
                for di, ds in enumerate(s.dimension_scores):
                    ws.cell(row=ri, column=4 + di, value=ds.score)
            ws.column_dimensions["A"].width = 22
            ws.column_dimensions["B"].width = 10
            for i in range(len(dim_names)):
                ws.column_dimensions[get_column_letter(4 + i)].width = 16
            for s in scores:
                sn = s.student_id[:31]
                ws2 = wb.create_sheet(title=sn)
                ws2.column_dimensions["A"].width = 20;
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
            result_excel = os.path.join(tempfile.gettempdir(), f"{task_id}.xlsx")
            wb.save(result_excel)

        # 5. 生成查重报告 sheet（此时已在头部显式加载了 Font、PatternFill 样式类，绝对安全）
        try:
            conn2 = get_conn()
            cur2 = conn2.cursor()
            cur2.execute(
                "SELECT student_a, student_b, similarity FROM similarity_checks WHERE task_id=%s ORDER BY similarity DESC",
                (task_id,))
            sim_rows = cur2.fetchall()
            cur2.close()
            conn2.close()
            if sim_rows:
                from openpyxl import load_workbook
                wb_sim = load_workbook(result_excel)
                ws_sim = wb_sim.create_sheet("查重报告")
                ws_sim.cell(row=1, column=1, value="学生A").font = Font(bold=True)
                ws_sim.cell(row=1, column=2, value="学生B").font = Font(bold=True)
                ws_sim.cell(row=1, column=3, value="相似度").font = Font(bold=True)
                ws_sim.column_dimensions["C"].width = 12
                for i, (sa, sb, sim) in enumerate(sim_rows, 2):
                    ws_sim.cell(row=i, column=1, value=sa)
                    ws_sim.cell(row=i, column=2, value=sb)
                    ws_sim.cell(row=i, column=3, value=f"{sim * 100:.1f}%")
                wb_sim.save(result_excel)
        except Exception:
            pass

        t["scores"] = [s.model_dump() for s in scores]
        t["excel_path"] = result_excel
        err_msg = None
        if errors:
            details = [f"{e.get('filename', '?')}: {e.get('error', '')[:150]}" for e in errors]
            err_msg = "部分报告评分失败:\n" + "\n".join(details)
        t["status"] = "completed"

        has_excel = bool(t.get("student_excel"))
        return_data = {"status": "completed", "excel_path": result_excel, "error": err_msg, "has_excel": has_excel}
        if has_excel:
            return_data["scores"] = []
            report_msg = f"评分完成，已填入 {len(scores)}/{len(reports)} 名学生的成绩"
            if errors: report_msg += f"。{len(errors)} 份报告评分失败"
            return_data["message"] = report_msg
            if err_msg: return_data["error"] = err_msg
        else:
            return_data["scores"] = t["scores"]

        # 生成评分依据 DOCX
        try:
            from docx import Document as DocxDoc
            from docx.shared import Pt, RGBColor, Cm
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.oxml.ns import qn

            docx_doc = DocxDoc()
            style = docx_doc.styles['Normal']
            style.font.name = '微软雅黑'
            style.font.size = Pt(11)
            style.paragraph_format.line_spacing = 1.5
            # 设置中文字体回退
            style.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

            # 标题
            h = docx_doc.add_heading('评分依据', level=0)
            h.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p = docx_doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(f'任务: {task_id}    |    时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
            if err_msg:
                p2 = docx_doc.add_paragraph()
                run2 = p2.add_run(f'异常: {err_msg}')
                run2.font.color.rgb = RGBColor(0xcc, 0x33, 0x33)
                run2.font.bold = True

            docx_doc.add_paragraph('').add_run().add_break()

            for i, s in enumerate(scores):
                # 学生分隔线
                docx_doc.add_paragraph('─' * 60)

                h2 = docx_doc.add_heading(f'报告 {i + 1}: {s.filename}', level=2)
                for run in h2.runs:
                    run.font.color.rgb = RGBColor(0x1a, 0x23, 0x7e)

                info_items = [
                    ('学生', s.student_id),
                    ('总分', f'{s.total_score}/{s.total_max}'),
                    ('学科校验', '学科不符' if (s.total_score == 0 and any(
                        kw in s.summary_comment.lower() for kw in ['无关', '不属于', '不匹配'])) else '正常'),
                ]
                for label, val in info_items:
                    p = docx_doc.add_paragraph()
                    run_label = p.add_run(f'{label}：')
                    run_label.bold = True
                    p.add_run(str(val))

                docx_doc.add_paragraph('').add_run().add_break()

                # 维度得分表
                table = docx_doc.add_table(rows=1, cols=3)
                table.style = 'Light Grid Accent 1'
                hdr = table.rows[0].cells
                hdr[0].text = '维度'
                hdr[1].text = '得分'
                hdr[2].text = '评分理由'
                for cell in hdr:
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.bold = True

                for ds in s.dimension_scores:
                    row_cells = table.add_row().cells
                    row_cells[0].text = ds.dimension
                    row_cells[1].text = f'{ds.score}/{ds.max_score}'
                    row_cells[2].text = ds.reason
                    for cell in row_cells:
                        for paragraph in cell.paragraphs:
                            for run in paragraph.runs:
                                run.font.size = Pt(10)
                    row_cells[2].width = Cm(10)

                docx_doc.add_paragraph('')

                # 综合评语
                p = docx_doc.add_paragraph()
                run_label = p.add_run('综合评语：')
                run_label.bold = True
                p.add_run(s.summary_comment)

                docx_doc.add_paragraph('')

            # 异常报告
            if errors:
                docx_doc.add_paragraph('═' * 60)
                h_err = docx_doc.add_heading('异常报告（评分失败）', level=2)
                for run in h_err.runs:
                    run.font.color.rgb = RGBColor(0xcc, 0x33, 0x33)
                for e in errors:
                    p = docx_doc.add_paragraph()
                    run_f = p.add_run(f"文件: {e.get('filename', '?')}")
                    run_f.bold = True
                    docx_doc.add_paragraph(f"错误: {e.get('error', '?')}")
                    docx_doc.add_paragraph('')

            docx_path = os.path.join(tempfile.gettempdir(), f"{task_id}_report.docx")
            docx_doc.save(docx_path)
            t["report_docx_path"] = docx_path
        except Exception:
            pass

        return return_data
    except Exception as e:
        t["status"] = "failed"
        t["error"] = str(e)
        raise HTTPException(500, f"评分失败: {str(e)}")


@router.get("/task/{task_id}")
async def get_task(task_id: str):
    if task_id not in tasks:
        raise HTTPException(404, "Task not found")
    t = tasks[task_id]
    return {"task_id": t["task_id"], "status": t["status"],
            "total_reports": len(t.get("reports", [])),
            "scored_count": len(t.get("scores", [])),
            "error": t.get("error"),
            "excel_path": t.get("excel_path"),
            "has_excel": bool(t.get("student_excel"))}


@router.post("/clear-task/{task_id}")
async def clear_task(task_id: str):
    if task_id in tasks:
        t = tasks.pop(task_id)
        for key in ("extract_path", "zip_path"):
            p = t.get(key)
            if p and os.path.exists(p):
                try:
                    if os.path.isdir(p):
                        import shutil
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        os.remove(p)
                except Exception:
                    pass
        excel = t.get("excel_path")
        if excel and os.path.exists(excel):
            try:
                os.remove(excel)
            except Exception:
                pass
    return {"status": "ok"}


@router.get("/download/{task_id}")
async def download_excel(task_id: str):
    if task_id not in tasks:
        raise HTTPException(404, "Task not found")
    excel = tasks[task_id].get("excel_path")
    if not excel or not os.path.exists(excel):
        raise HTTPException(404, "Excel 未生成")
    download_name = tasks[task_id].get("_excel_download_name") or f"评分结果_{task_id}.xlsx"
    return FileResponse(excel, filename=download_name,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/download-report/{task_id}")
async def download_report_docx(task_id: str):
    if task_id not in tasks:
        raise HTTPException(404, "Task not found")
    docx_path = tasks[task_id].get("report_docx_path")
    if not docx_path or not os.path.exists(docx_path):
        raise HTTPException(404, "评分依据未生成")
    return FileResponse(docx_path, filename=f"评分依据_{task_id}.docx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")