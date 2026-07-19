"""API 路由 — 仅做参数校验和服务转发。"""
import asyncio
import json
import logging
import os
import re as re_mod
import tempfile
import uuid
from datetime import datetime
from typing import AsyncGenerator

import pymysql
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, StreamingResponse

_scoring_progress = {}
_scoring_progress_lock = asyncio.Lock()

from app.core.config import DATA_DIR, REPORT_DIR, UPLOAD_DIR
from app.core.models import Report, ReportType, Rubric, ScoreResult
from app.llm import get_llm_adapter
from app.services.database import (
    create_task,
    get_conn,
    get_reports,
    get_report_with_score,
    get_scores,
    get_task,
    get_task_stats,
    save_reports,
    save_score,
    update_score,
    update_score_dimensions,
    update_task,
)
from app.services.docx_service import generate_rationale
from app.services.excel_service import generate_excel
from app.services.file_service import (
    _collect_reports,
    _extract_docx as ed,
    _extract_doc_binary,
    _extract_docx_text,
    _extract_pdf,
    _infer_student_id,
    extract_any_archive,
)
from app.services.scorer import score_all, score_rubric_keywords

logger = logging.getLogger("uvicorn")
router = APIRouter(prefix="/api")


@router.get("/tasks")
async def list_tasks(request: Request):
    user_id = getattr(request.state, "user_id", 0)
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute(
        "SELECT id, course_name, task_name, status, total_reports, scored_count, "
        "reviewed_count, created_at FROM scoring_tasks WHERE user_id=%s ORDER BY created_at DESC LIMIT 20",
        (user_id,)
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


@router.get("/stats")
async def get_stats(request: Request):
    user_id = getattr(request.state, "user_id", 0)
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)

    cur.execute("SELECT COUNT(*) as total FROM scoring_tasks WHERE user_id=%s", (user_id,))
    total_tasks = cur.fetchone()["total"]

    cur.execute("SELECT SUM(scored_count) as total FROM scoring_tasks WHERE user_id=%s", (user_id,))
    scored_reports = cur.fetchone()["total"] or 0

    cur.execute("SELECT SUM(reviewed_count) as total FROM scoring_tasks WHERE user_id=%s", (user_id,))
    pending_reviews = cur.fetchone()["total"] or 0

    cur.execute("""
        SELECT AVG(final_score) as avg FROM score_results 
        JOIN reports ON score_results.report_id=reports.id 
        JOIN scoring_tasks ON reports.task_id=scoring_tasks.id 
        WHERE scoring_tasks.user_id=%s AND final_score > 0
    """, (user_id,))
    avg_score = cur.fetchone()["avg"]

    cur.close()
    conn.close()

    return {
        "total_tasks": total_tasks,
        "scored_reports": scored_reports,
        "pending_reviews": pending_reviews,
        "avg_score": round(avg_score, 1) if avg_score else 0,
    }


OUTPUT_DIR = os.path.join(DATA_DIR, "outputs")


@router.post("/upload-rubric")
async def upload_rubric(request: Request, file: UploadFile = File(...), report_type: str = Form("other")):
    user_id = getattr(request.state, "user_id", 0)
    logger.info(f"Upload rubric received: filename={file.filename}, content_type={file.content_type}, report_type={report_type}, user_id={user_id}")
    content = await file.read()
    logger.info(f"File content size: {len(content)} bytes")
    filename = (file.filename or "").lower()
    rubric_filename = file.filename or ""

    text = ""
    if filename.endswith(".docx"):
        tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
        try:
            tmp.write(content)
            tmp_path = tmp.name
        finally:
            tmp.close()
        try:
            text = _extract_docx_text(tmp_path)
        finally:
            os.unlink(tmp_path)
    elif filename.endswith(".doc"):
        tmp = tempfile.NamedTemporaryFile(suffix=".doc", delete=False)
        try:
            tmp.write(content)
            tmp_path = tmp.name
        finally:
            tmp.close()
        try:
            text = _extract_doc_binary(tmp_path, os.path.dirname(tmp_path))
        finally:
            os.unlink(tmp_path)
    elif filename.endswith(".xlsx"):
        from openpyxl import load_workbook

        tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        try:
            tmp.write(content)
            tmp_path = tmp.name
        finally:
            tmp.close()
        try:
            wb = load_workbook(tmp_path)
            rows = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    line = "\t".join(str(c) if c is not None else "" for c in row)
                    rows.append(line)
            text = "\n".join(rows)
        finally:
            os.unlink(tmp_path)
    elif filename.endswith(".pdf"):
        from pypdf import PdfReader

        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        try:
            tmp.write(content)
            tmp_path = tmp.name
        finally:
            tmp.close()
        try:
            reader = PdfReader(tmp_path)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        finally:
            os.unlink(tmp_path)
    else:
        text = content.decode("utf-8", errors="replace")

    if not text.strip():
        raise HTTPException(400, "无法从文件中提取文本内容")

    try:
        rt = ReportType(report_type)
    except ValueError:
        rt = ReportType.other

    rubric = None

    adapter = get_llm_adapter()
    try:
        clean = re_mod.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text).strip()[:3000]
        clean_normalized = clean.replace("\r\n", "\n").replace("\r", "\n")
        llm_rubric = await adapter.parse_rubric(clean_normalized, rt)
        if llm_rubric and llm_rubric.dimensions:
            rubric = llm_rubric
            logger.info(f"LLM rubric parsing succeeded: {len(rubric.dimensions)} dimensions")
    except Exception as e:
        logger.warning(f"LLM rubric parsing failed: {e}")

    if not rubric or not rubric.dimensions:
        rubric = score_rubric_keywords(text)
        if rubric and rubric.dimensions:
            logger.info(f"Fallback to keyword parsing: {len(rubric.dimensions)} dimensions")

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
    rubric_dict = rubric.model_dump() if rubric else None
    
    task_name = ""
    if rubric_filename:
        task_name = os.path.splitext(rubric_filename)[0]
        if len(task_name) > 100:
            task_name = task_name[:100]

    create_task(
        task_id=task_id,
        rubric_raw=text,
        rubric_parsed=rubric_dict or {},
        report_type=rt.value,
        status="rubric_parsed",
        rubric_filename=rubric_filename,
        task_name=task_name,
        user_id=user_id,
    )

    return {"task_id": task_id, "rubric": rubric_dict, "task_name": task_name}


@router.post("/confirm-rubric/{task_id}")
async def confirm_rubric(request: Request, task_id: str, rubric_data: dict):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")

    dimensions = rubric_data.get("dimensions", [])
    for dim in dimensions:
        if "criteria" not in dim:
            dim["criteria"] = f"{dim.get('name', '')}评分标准"
        if "weight" not in dim:
            dim["weight"] = 0

    rubric_dict = {
        "dimensions": dimensions,
        "total_score": rubric_data.get("total_score", 100)
    }
    
    update_task(
        task_id,
        rubric_parsed=json.dumps(rubric_dict),
        status="rubric_confirmed",
    )
    return {"status": "ok", "rubric": rubric_dict}


@router.post("/upload-reports/{task_id}")
async def upload_reports(request: Request, task_id: str, file: UploadFile = File(...), teacher_excel: UploadFile = File(None)):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")

    zip_dir = os.path.join(UPLOAD_DIR, task_id)
    os.makedirs(zip_dir, exist_ok=True)
    zip_path = os.path.join(zip_dir, file.filename or "reports.zip")
    content = await file.read()
    with open(zip_path, "wb") as f:
        f.write(content)
    
    if teacher_excel:
        ext = os.path.splitext(teacher_excel.filename)[1].lower()
        if ext in ['.xlsx', '.xls']:
            excel_content = await teacher_excel.read()
            conn = get_conn()
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "UPDATE scoring_tasks SET teacher_excel_file=%s, teacher_excel_filename=%s WHERE id=%s",
                    (excel_content, teacher_excel.filename, task_id)
                )
                conn.commit()
                logger.info(f"[upload_reports] teacher excel uploaded for task={task_id}")
            finally:
                cursor.close()
                conn.close()

    extract_path = os.path.join(REPORT_DIR, task_id)
    ext = os.path.splitext(file.filename or "")[1].lower()
    archive_exts = {".zip", ".7z", ".rar"}
    from pathlib import Path

    reports = []
    if ext in archive_exts:
        reports = extract_any_archive(zip_path, extract_path)
    else:
        Path(extract_path).mkdir(parents=True, exist_ok=True)
        import shutil

        saved_path = os.path.join(extract_path, file.filename or "report")
        shutil.move(zip_path, saved_path)
        text, images = "", []
        if ext == ".docx":
            text, images = ed(saved_path, extract_path)
        elif ext == ".doc":
            text = _extract_doc_binary(saved_path, extract_path)
        elif ext == ".pdf":
            text = _extract_pdf(saved_path)
        if text.strip():
            student_id = _infer_student_id(Path(saved_path), Path(extract_path))
            reports.append(
                Report(
                    id="report_0000",
                    filename=file.filename or "report",
                    text=text,
                    images=images,
                    student_id=student_id,
                    extract_dir=str(extract_path),
                )
            )

    logger.info(f"[upload_reports] extracted {len(reports)} reports for task={task_id}")

    report_dicts = []
    for r in reports:
        student_name = ""
        if r.filename:
            name_match = re_mod.search(r"([\u4e00-\u9fa5]{2,4})", r.filename)
            if name_match:
                student_name = name_match.group(1)

        if not student_name and r.text:
            text_name = _extract_student_name_from_text(r.text)
            if text_name:
                student_name = text_name

        report_dicts.append({
            "id": r.id,
            "filename": r.filename,
            "text": r.text,
            "student_id": r.student_id,
            "student_name": student_name,
            "images": [
                {
                    "index": img.index,
                    "path": img.path,
                    "mime_type": img.mime_type,
                    "nearby_text": img.nearby_text,
                }
                for img in r.images
            ],
            "extract_dir": r.extract_dir,
        })

    save_reports(task_id, report_dicts)
    update_task(task_id, total_reports=len(reports), status="reports_uploaded")

    return {"task_id": task_id, "reports": report_dicts, "total": len(reports)}


def _extract_student_name_from_text(text: str) -> str:
    patterns = [
        r'学生[姓名]+[：:\s]*([\u4e00-\u9fa5]{2,4})',
        r'姓名[：:\s]*([\u4e00-\u9fa5]{2,4})',
        r'姓\s*[：:\s]*([\u4e00-\u9fa5]{2,4})',
        r'名\s*[：:\s]*([\u4e00-\u9fa5]{2,4})',
    ]
    for pattern in patterns:
        match = re_mod.search(pattern, text)
        if match:
            name = match.group(1).strip()
            if name and len(name) >= 2 and name not in ('姓名', '学号', '班级', '专业'):
                return name
    return ""


async def _do_scoring(task_id: str):
    """后台执行评分任务。"""
    task = get_task(task_id)
    if not task:
        return

    report_dicts = get_reports(task_id)
    if not report_dicts:
        update_task(task_id, status="failed", error_msg="缺少报告")
        return

    try:
        reports = [Report(**r) for r in report_dicts]
        rubric_raw = task.get("rubric_parsed")
        if not rubric_raw or not reports:
            update_task(task_id, status="failed", error_msg="缺少报告或评分细则")
            return
        
        if isinstance(rubric_raw, str):
            rubric_raw = json.loads(rubric_raw)
        
        rubric = Rubric(**rubric_raw)

        report_type_str = task.get("report_type", "other")
        try:
            report_type = ReportType(report_type_str)
        except ValueError:
            report_type = ReportType.other

        try:
            from app.services.similarity import find_similar_pairs

            pairs = find_similar_pairs(
                [(r.id, r.student_id, r.text) for r in reports]
            )
            conn = get_conn()
            cur = conn.cursor()
            for p in pairs:
                cur.execute(
                    "INSERT INTO similarity_checks (task_id, report_a_id, report_b_id, student_a, student_b, similarity) VALUES (%s,%s,%s,%s,%s,%s)",
                    (task_id, p["report_a_id"], p["report_b_id"],
                     p["student_a"], p["student_b"], p["similarity"]),
                )
            conn.commit()
            cur.close()
            conn.close()
        except Exception as e:
            logger.warning(f"Similarity check failed: {e}")

        from app.services.agent_orchestrator import AgentOrchestrator
        from app.llm.adapter import get_llm_adapter
        
        adapter = get_llm_adapter()
        orchestrator = AgentOrchestrator(adapter)
        
        async def progress_callback(event):
            async with _scoring_progress_lock:
                if task_id not in _scoring_progress:
                    _scoring_progress[task_id] = []
                _scoring_progress[task_id].append(event)
                if len(_scoring_progress[task_id]) > 100:
                    _scoring_progress[task_id] = _scoring_progress[task_id][-50:]
        
        scores, errors = await orchestrator.score_all(reports, rubric, report_type, 
                                                      progress_callback=progress_callback)

        for i, s in enumerate(scores):
            report_id = None
            for rd in report_dicts:
                if rd.get("filename") == s.filename:
                    report_id = rd.get("id")
                    break

            if report_id is None:
                report_id = 0

            subject_check = "正常"
            if s.total_score == 0:
                lower = s.summary_comment.lower()
                if any(kw in lower for kw in ["无关", "不属于", "不匹配", "不是本", "学科不符"]):
                    subject_check = "学科不符"

            save_score(task_id, report_id, s.model_dump(), s.dimension_scores, subject_check)
            update_task(task_id, scored_count=i+1)
            logger.info(f"[Scoring] 第 {i+1}/{len(reports)} 份报告评分完成")

        if scores:
            scores_list = [s.total_score for s in scores]
            avg_score = sum(scores_list) / len(scores_list)
            min_score = min(scores_list)
            max_score = max(scores_list)
            update_task(task_id, scored_count=len(scores), status="completed",
                       avg_score=round(avg_score, 1), min_score=min_score, max_score=max_score)
        else:
            update_task(task_id, scored_count=0, status="completed")

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        
        task_name = task.get("task_name", "")
        safe_name = re_mod.sub(r'[\\/:*?"<>|]', '_', task_name) if task_name else task_id
        if len(safe_name) > 50:
            safe_name = safe_name[:50]
        
        excel_path = os.path.join(OUTPUT_DIR, f"{safe_name}.xlsx")
        docx_path = os.path.join(OUTPUT_DIR, f"{safe_name}_report.docx")
        for old in [excel_path, docx_path]:
            try:
                os.remove(old)
            except OSError:
                pass

        generate_excel(scores, excel_path, rubric)
        generate_rationale(scores, docx_path)

    except Exception as e:
        logger.error(f"[Scoring] failed: {e}")
        update_task(task_id, status="failed", error_msg=str(e))


@router.post("/start-scoring/{task_id}")
async def start_scoring(request: Request, task_id: str):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")

    report_dicts = get_reports(task_id)
    if not report_dicts:
        raise HTTPException(400, "缺少报告，请先上传报告")

    update_task(task_id, status="processing", scored_count=0, total_reports=len(report_dicts))

    asyncio.create_task(_do_scoring(task_id))

    return {"status": "processing", "task_id": task_id, "total_reports": len(report_dicts)}


@router.get("/start-scoring-stream/{task_id}")
async def start_scoring_stream(request: Request, task_id: str):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")

    report_dicts = get_reports(task_id)
    if not report_dicts:
        raise HTTPException(400, "缺少报告，请先上传报告")

    update_task(task_id, status="processing", scored_count=0, total_reports=len(report_dicts))

    async def event_stream() -> AsyncGenerator[str, None]:
        last_index = 0
        
        async def progress_callback(event):
            async with _scoring_progress_lock:
                if task_id not in _scoring_progress:
                    _scoring_progress[task_id] = []
                
                simplified_event = {}
                if event.get("type") == "progress":
                    simplified_event = {
                        "type": "progress",
                        "percentage": event.get("percentage", 0),
                        "completed": event.get("completed", 0),
                        "total": event.get("total", 0),
                        "filename": event.get("filename", ""),
                        "message": event.get("message", "")
                    }
                elif event.get("type") == "step":
                    simplified_event = {
                        "type": "step",
                        "step": event.get("step", ""),
                        "message": event.get("message", ""),
                        "filename": event.get("filename", ""),
                        "completed_count": event.get("completed_count", 0),
                        "total_reports": event.get("total_reports", 0)
                    }
                elif event.get("type") == "step_complete":
                    simplified_event = {
                        "type": "step_complete",
                        "message": event.get("message", ""),
                        "filename": event.get("filename", "")
                    }
                if simplified_event:
                    _scoring_progress[task_id].append(simplified_event)
        
        asyncio.create_task(_do_scoring_stream(task_id, progress_callback))
        
        max_wait = 600
        wait_count = 0
        
        while wait_count < max_wait:
            await asyncio.sleep(0.5)
            wait_count += 1
            
            async with _scoring_progress_lock:
                events = _scoring_progress.get(task_id, [])
            
            for i in range(last_index, len(events)):
                event = events[i]
                if event:
                    yield f"data: {json.dumps(event)}\n\n"
            
            last_index = len(events)
            
            task_status = get_task(task_id)
            if task_status and task_status.get("status") in ["completed", "failed"]:
                yield f"data: {json.dumps({'type': 'done', 'status': task_status['status']})}\n\n"
                await asyncio.sleep(0.5)
                break

    return StreamingResponse(event_stream(), media_type="text/event-stream")


async def _do_scoring_stream(task_id: str, progress_callback):
    task = get_task(task_id)
    if not task:
        return

    report_dicts = get_reports(task_id)
    if not report_dicts:
        update_task(task_id, status="failed", error_msg="缺少报告")
        return

    try:
        reports = [Report(**r) for r in report_dicts]
        rubric_raw = task.get("rubric_parsed")
        if not rubric_raw or not reports:
            update_task(task_id, status="failed", error_msg="缺少报告或评分细则")
            return
        
        if isinstance(rubric_raw, str):
            rubric_raw = json.loads(rubric_raw)
        
        rubric = Rubric(**rubric_raw)

        report_type_str = task.get("report_type", "other")
        try:
            report_type = ReportType(report_type_str)
        except ValueError:
            report_type = ReportType.other

        try:
            from app.services.similarity import find_similar_pairs

            pairs = find_similar_pairs(
                [(r.id, r.student_id, r.text) for r in reports]
            )
            conn = get_conn()
            cur = conn.cursor()
            for p in pairs:
                cur.execute(
                    "INSERT INTO similarity_checks (task_id, report_a_id, report_b_id, student_a, student_b, similarity) VALUES (%s,%s,%s,%s,%s,%s)",
                    (task_id, p["report_a_id"], p["report_b_id"],
                     p["student_a"], p["student_b"], p["similarity"]),
                )
            conn.commit()
            cur.close()
            conn.close()
        except Exception as e:
            logger.warning(f"Similarity check failed: {e}")

        from app.services.agent_orchestrator import AgentOrchestrator
        from app.llm.adapter import get_llm_adapter
        
        adapter = get_llm_adapter()
        orchestrator = AgentOrchestrator(adapter)
        
        scores, errors = await orchestrator.score_all(reports, rubric, report_type, 
                                                      progress_callback=progress_callback)

        for i, s in enumerate(scores):
            report_id = None
            for rd in report_dicts:
                if rd.get("filename") == s.filename:
                    report_id = rd.get("id")
                    break

            if report_id is None:
                report_id = 0

            subject_check = "正常"
            if s.total_score == 0:
                lower = s.summary_comment.lower()
                if any(kw in lower for kw in ["无关", "不属于", "不匹配", "不是本", "学科不符"]):
                    subject_check = "学科不符"

            save_score(task_id, report_id, s.model_dump(), s.dimension_scores, subject_check)
            update_task(task_id, scored_count=i+1)

        if scores:
            scores_list = [s.total_score for s in scores]
            avg_score = sum(scores_list) / len(scores_list)
            min_score = min(scores_list)
            max_score = max(scores_list)
            update_task(task_id, scored_count=len(scores), status="completed",
                       avg_score=round(avg_score, 1), min_score=min_score, max_score=max_score)
        else:
            update_task(task_id, scored_count=0, status="completed")

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        
        task_name = task.get("task_name", "")
        safe_name = re_mod.sub(r'[\\/:*?"<>|]', '_', task_name) if task_name else task_id
        if len(safe_name) > 50:
            safe_name = safe_name[:50]
        
        excel_path = os.path.join(OUTPUT_DIR, f"{safe_name}.xlsx")
        docx_path = os.path.join(OUTPUT_DIR, f"{safe_name}_report.docx")
        for old in [excel_path, docx_path]:
            try:
                os.remove(old)
            except OSError:
                pass

        generate_excel(scores, excel_path, rubric)
        generate_rationale(scores, docx_path)

    except Exception as e:
        logger.error(f"[Scoring] failed: {e}")
        update_task(task_id, status="failed", error_msg=str(e))


@router.get("/task/{task_id}")
async def get_task_status(request: Request, task_id: str):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")
    return {
        "task_id": task["id"],
        "course_name": task.get("course_name", ""),
        "task_name": task.get("task_name", ""),
        "status": task["status"],
        "total_reports": task.get("total_reports", 0),
        "scored_count": task.get("scored_count", 0),
        "reviewed_count": task.get("reviewed_count", 0),
        "error": task.get("error_msg"),
        "rubric_parsed": task.get("rubric_parsed"),
        "report_type": task.get("report_type"),
        "created_at": task.get("created_at"),
    }


@router.get("/reports/{task_id}")
async def get_task_reports(request: Request, task_id: str):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")

    score_results = get_scores(task_id)

    reports = []
    for sr in score_results:
        reports.append({
            "id": sr["id"],
            "report_id": sr["report_id"],
            "student_id": sr["student_id"],
            "student_name": sr["student_name"],
            "report_name": sr["filename"],
            "ai_score": sr["ai_total_score"],
            "final_score": sr["final_score"],
            "total_max": sr["total_max"],
            "ai_summary_comment": sr["ai_summary_comment"],
            "final_comments": sr["final_comments"],
            "reviewed": sr["reviewed"],
            "dimensions": sr.get("dimensions", []),
            "summary": "",
            "text_content": sr.get("text_content", ""),
        })

    return reports


@router.get("/reports/{task_id}/{report_id}")
async def get_single_report(request: Request, task_id: str, report_id: str):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")

    score_results = get_scores(task_id)
    report = None
    for sr in score_results:
        if str(sr["id"]) == report_id:
            report = sr
            break

    if not report:
        raise HTTPException(404, "报告不存在")

    return report


@router.get("/report-detail/{task_id}/{report_id}")
async def get_report_detail(request: Request, task_id: str, report_id: str):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")

    try:
        report = get_report_with_score(task_id, int(report_id))
    except ValueError:
        raise HTTPException(400, "无效的报告ID")

    if not report:
        raise HTTPException(404, "报告不存在")

    return report


@router.put("/reports/{report_id}")
async def update_report_score(request: Request, report_id: str, updates: dict):
    user_id = getattr(request.state, "user_id", 0)
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute("SELECT * FROM score_results WHERE id=%s", (report_id,))
    score = cur.fetchone()
    cur.close()
    conn.close()

    if not score:
        raise HTTPException(404, "评分记录不存在")

    task_id = score.get("task_id", "")
    task = get_task(task_id)
    if task and task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权修改此评分")

    was_reviewed = bool(score.get("reviewed", 0))

    update_fields = {}
    if "final_score" in updates:
        update_fields["final_score"] = float(updates["final_score"])
    if "final_comments" in updates:
        update_fields["final_comments"] = updates["final_comments"]
    if "reviewed" in updates:
        update_fields["reviewed"] = int(updates["reviewed"])
        update_fields["reviewed_at"] = datetime.now()

    if update_fields:
        update_score(int(report_id), **update_fields)

    if "dimensions" in updates:
        update_score_dimensions(int(report_id), updates["dimensions"])

    new_reviewed = int(updates.get("reviewed", 0))
    if task_id and not was_reviewed and new_reviewed:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "UPDATE scoring_tasks SET reviewed_count = reviewed_count + 1 WHERE id=%s",
            (task_id,)
        )
        conn.commit()
        cur.close()
        conn.close()

    return {"status": "ok"}


@router.post("/upload-teacher-excel/{task_id}")
async def upload_teacher_excel(request: Request, task_id: str, file: UploadFile = File(...)):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权访问此任务")
    
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ['.xlsx', '.xls']:
        raise HTTPException(400, "仅支持 Excel 文件")
    
    file_content = await file.read()
    
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE scoring_tasks SET teacher_excel_file=%s, teacher_excel_filename=%s WHERE id=%s",
            (file_content, file.filename, task_id)
        )
        conn.commit()
    finally:
        cursor.close()
        conn.close()
    
    return {"status": "ok", "filename": file.filename}


@router.get("/download/{task_id}")
async def download_excel(request: Request, task_id: str):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权下载此文件")

    task_name = task.get("task_name", "")
    safe_name = re_mod.sub(r'[\\/:*?"<>|]', '_', task_name) if task_name else task_id
    if len(safe_name) > 50:
        safe_name = safe_name[:50]
    
    excel_path = os.path.join(OUTPUT_DIR, f"{safe_name}.xlsx")
    if not os.path.exists(excel_path):
        score_dicts = get_scores(task_id)
        rubric_raw = task.get("rubric_parsed")
        if not score_dicts or not rubric_raw:
            raise HTTPException(404, "无评分数据")

        scores = []
        for sd in score_dicts:
            s = ScoreResult(
                student_id=sd["student_id"],
                filename=sd["filename"],
                total_score=sd["final_score"],
                total_max=sd["total_max"],
                summary_comment=sd["ai_summary_comment"],
            )
            s.dimension_scores = []
            for dim in sd.get("dimensions", []):
                s.dimension_scores.append({
                    "dimension": dim["dimension"],
                    "score": dim["final_score"],
                    "max_score": dim["max_score"],
                    "reason": dim["ai_comments"],
                })
            scores.append(s)

        rubric = Rubric(**rubric_raw)
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        
        teacher_excel_path = None
        teacher_excel_file = task.get("teacher_excel_file")
        if teacher_excel_file:
            temp_path = os.path.join(tempfile.gettempdir(), f"teacher_template_{task_id}.xlsx")
            with open(temp_path, "wb") as f:
                f.write(teacher_excel_file)
            teacher_excel_path = temp_path
        
        generate_excel(scores, excel_path, rubric, teacher_excel_path=teacher_excel_path)

    return FileResponse(
        excel_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=f"评分结果_{safe_name}.xlsx",
    )


@router.get("/download-report/{task_id}/{report_id}")
async def download_report_file(task_id: str, report_id: str):
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")

    from app.services.database import get_reports
    report_dicts = get_reports(task_id)
    
    target_report = None
    for rd in report_dicts:
        if str(rd["id"]) == str(report_id):
            target_report = rd
            break
    
    if not target_report:
        raise HTTPException(404, "报告不存在")
    
    extract_dir = target_report.get("extract_dir", "")
    filename = target_report.get("filename", "")
    
    if not extract_dir or not filename:
        raise HTTPException(404, "报告文件不存在")
    
    file_path = os.path.join(extract_dir, filename)
    
    if not os.path.exists(file_path):
        raise HTTPException(404, "报告文件不存在")
    
    ext = os.path.splitext(filename)[1].lower()
    content_types = {
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".doc": "application/msword",
        ".pdf": "application/pdf",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".ppt": "application/vnd.ms-powerpoint",
    }
    
    return FileResponse(
        file_path,
        media_type=content_types.get(ext, "application/octet-stream"),
        filename=filename,
    )


@router.delete("/task/{task_id}")
async def delete_task_route(request: Request, task_id: str):
    user_id = getattr(request.state, "user_id", 0)
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.get("user_id") != user_id and user_id != 0:
        raise HTTPException(403, "无权删除此任务")
    
    from app.services.database import delete_task as db_delete_task
    db_delete_task(task_id)
    
    return {"status": "ok", "message": "任务已删除"}


@router.get("/download-report/{task_id}")
async def download_report_docx(task_id: str):
    task = get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")

    task_name = task.get("task_name", "")
    safe_name = re_mod.sub(r'[\\/:*?"<>|]', '_', task_name) if task_name else task_id
    if len(safe_name) > 50:
        safe_name = safe_name[:50]
    
    docx_path = os.path.join(OUTPUT_DIR, f"{safe_name}_report.docx")
    if not os.path.exists(docx_path):
        score_dicts = get_scores(task_id)
        if not score_dicts:
            raise HTTPException(404, "无评分数据")

        scores = []
        for sd in score_dicts:
            s = ScoreResult(
                student_id=sd["student_id"],
                filename=sd["filename"],
                total_score=sd["final_score"],
                total_max=sd["total_max"],
                summary_comment=sd["ai_summary_comment"],
            )
            s.dimension_scores = []
            for dim in sd.get("dimensions", []):
                s.dimension_scores.append({
                    "dimension": dim["dimension"],
                    "score": dim["final_score"],
                    "max_score": dim["max_score"],
                    "reason": dim["ai_comments"],
                })
            scores.append(s)

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        generate_rationale(scores, docx_path)

    return FileResponse(
        docx_path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=f"评分报告_{safe_name}.docx",
    )


@router.post("/batches")
async def create_batch(rubric_schema: dict):
    import uuid
    batch_id = str(uuid.uuid4())
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO batches (id, rubric_schema, total_blocks, completed_blocks, status) "
        "VALUES (%s, %s, 0, 0, 'processing')",
        (batch_id, json.dumps(rubric_schema, ensure_ascii=False)),
    )
    conn.commit()
    cur.close()
    conn.close()
    return {"batch_id": batch_id}


@router.get("/batches/{batch_id}")
async def get_batch(batch_id: str):
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute("SELECT * FROM batches WHERE id=%s", (batch_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        raise HTTPException(404, "Batch not found")
    if isinstance(row.get("rubric_schema"), str):
        row["rubric_schema"] = json.loads(row["rubric_schema"])
    return row


@router.get("/batches/{batch_id}/blocks")
async def list_blocks(batch_id: str, status: str = ""):
    from app.services.database import get_blocks as db_get_blocks
    if status:
        blocks = db_get_blocks(batch_id, status=status)
    else:
        blocks = db_get_blocks(batch_id)
    return {"blocks": blocks}


@router.get("/blocks/{block_id}")
async def get_block_detail(block_id: str):
    from app.services.database import get_blocks, get_patches, apply_patches

    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute("SELECT * FROM blocks WHERE id=%s", (block_id,))
    block_data = cur.fetchone()
    cur.close()
    conn.close()

    if not block_data:
        raise HTTPException(404, "Block not found")

    patches = get_patches(block_id)
    patched = apply_patches(block_data, patches)
    return {"block": block_data, "patches": patches, "patched_view": patched}


@router.post("/blocks/{block_id}/patches")
async def create_patch(block_id: str, patch: dict, teacher_id: str = "teacher"):
    from app.services.database import save_patch
    patch_id = save_patch(block_id, patch, teacher_id=teacher_id)
    return {"patch_id": patch_id}


@router.delete("/patches/{patch_id}")
async def delete_patch_route(patch_id: str):
    from app.services.database import delete_patch
    ok = delete_patch(patch_id)
    if not ok:
        raise HTTPException(404, "Patch not found")
    return {"status": "ok"}


@router.get("/blocks/{block_id}/patches")
async def list_patches(block_id: str):
    from app.services.database import get_patches
    patches = get_patches(block_id)
    return {"patches": patches}