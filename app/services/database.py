"""MySQL 数据库初始化 — 全部数据持久化到数据库，
包括结构化数据（评分结果、维度分数）和非结构化数据（原始文件、图片）。
"""
import json, logging
import pymysql
from app.core.config import MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE

logger = logging.getLogger("uvicorn")


def get_conn():
    return pymysql.connect(
        host=MYSQL_HOST, port=MYSQL_PORT, user=MYSQL_USER,
        password=MYSQL_PASSWORD, database=MYSQL_DATABASE, charset='utf8mb4',
    )


def init_db():
    conn = get_conn()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            email VARCHAR(255) UNIQUE NOT NULL COMMENT '邮箱',
            password VARCHAR(255) NOT NULL COMMENT '加密密码',
            nickname VARCHAR(100) DEFAULT '' COMMENT '昵称',
            avatar VARCHAR(500) DEFAULT '' COMMENT '头像URL',
            role VARCHAR(20) DEFAULT 'user' COMMENT 'user/admin',
            status TINYINT(1) DEFAULT 1 COMMENT '状态 1正常 0禁用',
            credits INT DEFAULT 0 COMMENT '积分/余额',
            last_login_at DATETIME NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX idx_email (email),
            INDEX idx_role (role)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS scoring_tasks (
            id VARCHAR(64) PRIMARY KEY,
            user_id INT DEFAULT 0 COMMENT '用户ID',
            course_name VARCHAR(200) DEFAULT '' COMMENT '课程名称',
            task_name VARCHAR(200) DEFAULT '' COMMENT '任务名称',
            rubric_raw LONGTEXT COMMENT '原始评分细则文本',
            rubric_parsed JSON COMMENT '解析后的结构化维度',
            rubric_filename VARCHAR(255) COMMENT '评分细则文件名',
            archive_file LONGBLOB COMMENT '原始压缩包二进制数据',
            archive_filename VARCHAR(255) COMMENT '压缩包文件名',
            teacher_excel_file LONGBLOB COMMENT '教师上传的成绩表模板',
            teacher_excel_filename VARCHAR(255) COMMENT '成绩表模板文件名',
            report_type VARCHAR(32) DEFAULT 'other' COMMENT '报告类型',
            status VARCHAR(20) DEFAULT 'pending' COMMENT 'pending/rubric_confirmed/reports_uploaded/processing/completed/failed',
            total_reports INT DEFAULT 0,
            scored_count INT DEFAULT 0,
            reviewed_count INT DEFAULT 0 COMMENT '教师已审阅数量',
            avg_score FLOAT DEFAULT 0 COMMENT '平均分',
            min_score FLOAT DEFAULT 0 COMMENT '最低分',
            max_score FLOAT DEFAULT 0 COMMENT '最高分',
            error_msg TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX idx_status (status),
            INDEX idx_created (created_at),
            INDEX idx_course (course_name),
            INDEX idx_user_id (user_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    try:
        cursor.execute("""
            SELECT COUNT(*) FROM information_schema.columns 
            WHERE table_schema = DATABASE() AND table_name = 'scoring_tasks' AND column_name = 'user_id';
        """)
        if cursor.fetchone()[0] == 0:
            cursor.execute("ALTER TABLE scoring_tasks ADD COLUMN user_id INT DEFAULT 0 COMMENT '用户ID';")
    except Exception as e:
        logger.warning(f"Failed to add user_id column: {e}")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INT AUTO_INCREMENT PRIMARY KEY,
            task_id VARCHAR(64) NOT NULL,
            filename VARCHAR(255) NOT NULL COMMENT '原始文件名',
            student_id VARCHAR(100) DEFAULT '' COMMENT '学号',
            student_name VARCHAR(100) DEFAULT '' COMMENT '学生姓名',
            text_content LONGTEXT COMMENT '提取的文本内容',
            file_content LONGBLOB COMMENT '原始文件二进制',
            file_type VARCHAR(20) COMMENT 'docx/doc/pdf',
            text_length INT DEFAULT 0,
            has_images TINYINT(1) DEFAULT 0,
            status VARCHAR(20) DEFAULT 'pending' COMMENT 'pending/ready/scored/reviewed',
            extract_dir VARCHAR(500) DEFAULT '' COMMENT '解压目录路径',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_task_id (task_id),
            INDEX idx_student (student_id),
            INDEX idx_status (status)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS score_results (
            id INT AUTO_INCREMENT PRIMARY KEY,
            task_id VARCHAR(64) NOT NULL,
            report_id INT NOT NULL,
            student_id VARCHAR(100) DEFAULT '',
            student_name VARCHAR(100) DEFAULT '',
            filename VARCHAR(255) DEFAULT '',
            ai_total_score FLOAT DEFAULT 0 COMMENT 'AI评分总分',
            final_score FLOAT DEFAULT 0 COMMENT '教师最终评分',
            total_max FLOAT DEFAULT 100,
            ai_summary_comment TEXT COMMENT 'AI评语',
            final_comments TEXT COMMENT '教师评语',
            reviewed TINYINT(1) DEFAULT 0 COMMENT '是否已审阅',
            reviewed_at DATETIME NULL COMMENT '审阅时间',
            subject_check VARCHAR(20) DEFAULT '正常' COMMENT '学科校验结果',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX idx_task (task_id),
            INDEX idx_report (report_id),
            INDEX idx_student (student_id),
            INDEX idx_reviewed (reviewed)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS score_dimensions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            score_id INT NOT NULL,
            task_id VARCHAR(64) NOT NULL,
            dimension_name VARCHAR(200) NOT NULL,
            dimension_weight INT DEFAULT 0 COMMENT '权重百分比',
            ai_score FLOAT DEFAULT 0 COMMENT 'AI评分',
            final_score FLOAT DEFAULT 0 COMMENT '教师评分',
            max_score FLOAT DEFAULT 0 COMMENT '满分',
            ai_comments TEXT COMMENT 'AI评语',
            final_comments TEXT COMMENT '教师评语',
            is_modified TINYINT(1) DEFAULT 0 COMMENT '教师是否修改过',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX idx_score (score_id),
            INDEX idx_task (task_id),
            INDEX idx_dimension (dimension_name),
            INDEX idx_score_dimension (score_id, dimension_name)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS similarity_checks (
            id INT AUTO_INCREMENT PRIMARY KEY,
            task_id VARCHAR(64) NOT NULL,
            report_a_id INT,
            report_b_id INT,
            student_a VARCHAR(100),
            student_b VARCHAR(100),
            similarity FLOAT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_task (task_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS result_files (
            id INT AUTO_INCREMENT PRIMARY KEY,
            task_id VARCHAR(64) NOT NULL,
            filename VARCHAR(255),
            file_content LONGBLOB COMMENT '生成的文件二进制',
            file_type VARCHAR(20) DEFAULT 'excel' COMMENT 'excel/docx',
            file_size INT DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_task (task_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS batches (
            id CHAR(36) PRIMARY KEY DEFAULT (UUID()),
            task_id VARCHAR(64) DEFAULT '',
            rubric_schema JSON NOT NULL,
            total_blocks INT DEFAULT 0,
            completed_blocks INT DEFAULT 0,
            status VARCHAR(20) DEFAULT 'processing',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_task (task_id),
            INDEX idx_status (status)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS blocks (
            id CHAR(36) PRIMARY KEY DEFAULT (UUID()),
            batch_id CHAR(36) NOT NULL,
            task_id VARCHAR(64) DEFAULT '',
            document_name VARCHAR(255) NOT NULL,
            block_index INT NOT NULL,
            raw_text TEXT NOT NULL,
            prev_50_chars TEXT,
            next_50_chars TEXT,
            confidence FLOAT NOT NULL DEFAULT 0.95,
            is_complex BOOLEAN DEFAULT FALSE,
            dimension_id VARCHAR(50),
            ai_score FLOAT,
            ai_comment TEXT,
            ai_evidence JSON,
            scoring_source VARCHAR(30),
            status VARCHAR(20) DEFAULT 'pending',
            lock_owner VARCHAR(50),
            locked_at TIMESTAMP NULL,
            graph_thread_id VARCHAR(50),
            graph_execution_trace JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX idx_blocks_batch_status (batch_id, status),
            INDEX idx_blocks_dimension (dimension_id),
            INDEX idx_task (task_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS teacher_patches (
            id CHAR(36) PRIMARY KEY DEFAULT (UUID()),
            block_id CHAR(36) NOT NULL,
            task_id VARCHAR(64) DEFAULT '',
            patch_type VARCHAR(20) NOT NULL,
            before_value JSON,
            after_value JSON NOT NULL,
            teacher_id VARCHAR(50) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_patches_block (block_id),
            INDEX idx_task (task_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    conn.commit()
    cursor.close()
    conn.close()
    logger.info("Database tables created/verified")


def create_user(email: str, password: str, nickname: str = "") -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO users (email, password, nickname) VALUES (%s, %s, %s)",
        (email, password, nickname),
    )
    conn.commit()
    user_id = cur.lastrowid
    cur.close()
    conn.close()
    return user_id


def get_user_by_email(email: str) -> dict | None:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute("SELECT * FROM users WHERE email=%s", (email,))
    user = cur.fetchone()
    cur.close()
    conn.close()
    return user


def get_user_by_id(user_id: int) -> dict | None:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute("SELECT * FROM users WHERE id=%s", (user_id,))
    user = cur.fetchone()
    cur.close()
    conn.close()
    return user


def update_user(user_id: int, **kwargs) -> None:
    conn = get_conn()
    cur = conn.cursor()
    set_clause = ", ".join(f"{k}=%s" for k in kwargs.keys())
    cur.execute(f"UPDATE users SET {set_clause} WHERE id=%s",
                list(kwargs.values()) + [user_id])
    conn.commit()
    cur.close()
    conn.close()


def update_user_last_login(user_id: int) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE users SET last_login_at=CURRENT_TIMESTAMP WHERE id=%s", (user_id,))
    conn.commit()
    cur.close()
    conn.close()


def create_task(task_id: str, rubric_raw: str, rubric_parsed: dict,
                report_type: str = "other", status: str = "pending",
                course_name: str = "", task_name: str = "",
                rubric_filename: str = "", user_id: int = 0) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO scoring_tasks (id, user_id, rubric_raw, rubric_parsed, report_type, status, "
        "course_name, task_name, rubric_filename) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON DUPLICATE KEY UPDATE rubric_raw=VALUES(rubric_raw), "
        "rubric_parsed=VALUES(rubric_parsed), report_type=VALUES(report_type), "
        "status=VALUES(status), course_name=VALUES(course_name), "
        "task_name=VALUES(task_name), rubric_filename=VALUES(rubric_filename)",
        (task_id, user_id, rubric_raw, json.dumps(rubric_parsed, ensure_ascii=False),
         report_type, status, course_name, task_name, rubric_filename),
    )
    conn.commit()
    cur.close()
    conn.close()


def update_task(task_id: str, **kwargs) -> None:
    if not kwargs:
        return
    sets = ", ".join(f"{k}=%s" for k in kwargs)
    vals = []
    for v in kwargs.values():
        if isinstance(v, dict):
            vals.append(json.dumps(v, ensure_ascii=False))
        else:
            vals.append(v)
    vals.append(task_id)
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"UPDATE scoring_tasks SET {sets} WHERE id=%s", vals)
    conn.commit()
    cur.close()
    conn.close()


def get_task(task_id: str) -> dict | None:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute("SELECT * FROM scoring_tasks WHERE id=%s", (task_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return None
    if row.get("rubric_parsed") is not None and isinstance(row["rubric_parsed"], str):
        try:
            row["rubric_parsed"] = json.loads(row["rubric_parsed"])
        except (json.JSONDecodeError, TypeError):
            row["rubric_parsed"] = {}
    return row


def save_reports(task_id: str, reports: list[dict]) -> None:
    conn = get_conn()
    cur = conn.cursor()
    for r in reports:
        text = r.get("text", "")
        has_img = 1 if r.get("images") else 0
        cur.execute(
            "INSERT INTO reports (task_id, filename, student_id, student_name, text_content, "
            "text_length, has_images, status, extract_dir) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'ready', %s) "
            "ON DUPLICATE KEY UPDATE "
            "filename=VALUES(filename), student_id=VALUES(student_id), "
            "student_name=VALUES(student_name), text_content=VALUES(text_content), "
            "text_length=VALUES(text_length), has_images=VALUES(has_images), "
            "extract_dir=VALUES(extract_dir)",
            (task_id, r.get("filename", ""), r.get("student_id", ""),
             r.get("student_name", ""), text, len(text),
             has_img, r.get("extract_dir", "")),
        )
    conn.commit()
    cur.close()
    conn.close()


def get_reports(task_id: str) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute(
        "SELECT id, filename, student_id, student_name, text_content, text_length, "
        "has_images, status, extract_dir "
        "FROM reports WHERE task_id=%s ORDER BY id",
        (task_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    result = []
    for r in rows:
        result.append({
            "id": str(r["id"]),
            "filename": r["filename"],
            "student_id": r["student_id"] or "",
            "student_name": r["student_name"] or "",
            "text": r["text_content"] or "",
            "images": [],
            "extract_dir": r["extract_dir"] or "",
        })
    return result


def save_score(task_id: str, report_id: int, score_dict: dict, dim_scores: list,
               subject_check: str = "正常") -> None:
    conn = get_conn()
    cur = conn.cursor()

    try:
        cur.execute(
            "INSERT INTO score_results "
            "(task_id, report_id, student_id, student_name, filename, "
            "ai_total_score, final_score, total_max, ai_summary_comment, subject_check) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (task_id, report_id,
             score_dict.get("student_id", ""),
             score_dict.get("student_name", ""),
             score_dict.get("filename", ""),
             float(score_dict.get("total_score", 0)),
             float(score_dict.get("total_score", 0)),
             float(score_dict.get("total_max", 100)),
             score_dict.get("summary_comment", ""),
             subject_check),
        )
        score_id = cur.lastrowid

        for ds in dim_scores:
            try:
                if hasattr(ds, 'model_dump'):
                    ds_dict = ds.model_dump()
                else:
                    ds_dict = ds
                
                dim_name = ds_dict.get("dimension", "") or ds_dict.get("name", "")
                if not dim_name:
                    continue
                
                cur.execute(
                    "INSERT INTO score_dimensions "
                    "(score_id, task_id, dimension_name, dimension_weight, "
                    "ai_score, final_score, max_score, ai_comments) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (score_id, task_id,
                     dim_name,
                     ds_dict.get("weight", 0) or ds_dict.get("max_score", 0),
                     float(ds_dict.get("score", 0)),
                     float(ds_dict.get("score", 0)),
                     float(ds_dict.get("max_score", 0)) or float(ds_dict.get("weight", 0)),
                     ds_dict.get("reason", "") or ds_dict.get("comments", "")),
                )
            except Exception as dim_e:
                logger.warning(f"保存维度分数失败: {dim_e}")
                continue

        conn.commit()
    except Exception as e:
        logger.error(f"保存评分结果失败: {e}")
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def get_scores(task_id: str) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute(
        "SELECT * FROM score_results WHERE task_id=%s ORDER BY id",
        (task_id,),
    )
    rows = cur.fetchall()
    cur.close()

    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute(
        "SELECT * FROM score_dimensions WHERE task_id=%s ORDER BY score_id",
        (task_id,),
    )
    dim_rows = cur.fetchall()
    cur.close()

    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute(
        "SELECT id, text_content FROM reports WHERE task_id=%s ORDER BY id",
        (task_id,),
    )
    report_texts = cur.fetchall()
    text_map = {r["id"]: r["text_content"] for r in report_texts}
    cur.close()
    conn.close()

    dim_map = {}
    for dr in dim_rows:
        score_id = dr["score_id"]
        if score_id not in dim_map:
            dim_map[score_id] = []
        dim_map[score_id].append({
            "dimension": dr["dimension_name"],
            "weight": dr["dimension_weight"],
            "ai_score": dr["ai_score"],
            "final_score": dr["final_score"],
            "max_score": dr["max_score"],
            "ai_comments": dr["ai_comments"],
            "final_comments": dr["final_comments"],
        })

    result = []
    for r in rows:
        result.append({
            "id": r["id"],
            "report_id": r["report_id"],
            "student_id": r["student_id"],
            "student_name": r["student_name"],
            "filename": r["filename"],
            "ai_total_score": r["ai_total_score"],
            "final_score": r["final_score"],
            "total_max": r["total_max"],
            "ai_summary_comment": r["ai_summary_comment"],
            "final_comments": r["final_comments"],
            "reviewed": bool(r["reviewed"]),
            "reviewed_at": r["reviewed_at"],
            "subject_check": r["subject_check"],
            "dimensions": dim_map.get(r["id"], []),
            "text_content": text_map.get(r["report_id"], ""),
        })
    return result


def update_score(score_id: int, **kwargs) -> None:
    if not kwargs:
        return
    sets = ", ".join(f"{k}=%s" for k in kwargs)
    vals = list(kwargs.values()) + [score_id]
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"UPDATE score_results SET {sets} WHERE id=%s", vals)
    conn.commit()
    cur.close()
    conn.close()


def update_score_dimensions(score_id: int, dimensions: list) -> None:
    conn = get_conn()
    cur = conn.cursor()
    for dim in dimensions:
        ai_score = dim.get("ai_score", 0)
        final_score = dim.get("final_score", ai_score)
        is_modified = 1 if abs(final_score - ai_score) > 0.01 else 0
        cur.execute(
            "UPDATE score_dimensions SET final_score=%s, final_comments=%s, is_modified=%s "
            "WHERE score_id=%s AND dimension_name=%s",
            (final_score,
             dim.get("final_comments", ""),
             is_modified,
             score_id,
             dim.get("dimension", "")),
        )
    conn.commit()
    cur.close()
    conn.close()


def get_report_with_score(task_id: str, report_id: int) -> dict | None:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute(
        "SELECT * FROM reports WHERE task_id=%s AND id=%s",
        (task_id, report_id),
    )
    report = cur.fetchone()

    cur.execute(
        "SELECT * FROM score_results WHERE task_id=%s AND report_id=%s",
        (task_id, report_id),
    )
    score = cur.fetchone()

    cur.execute(
        "SELECT * FROM score_dimensions WHERE task_id=%s AND score_id=%s",
        (task_id, score["id"] if score else 0),
    )
    dimensions = cur.fetchall()

    cur.close()
    conn.close()

    if not report:
        return None

    result = {
        "id": report["id"],
        "task_id": task_id,
        "filename": report["filename"],
        "student_id": report["student_id"],
        "student_name": report["student_name"],
        "text": report["text_content"] or "",
        "images": [],
        "extract_dir": report["extract_dir"] or "",
    }

    if score:
        dim_list = []
        for dr in dimensions:
            dim_list.append({
                "dimension": dr["dimension_name"],
                "weight": dr["dimension_weight"],
                "ai_score": dr["ai_score"],
                "final_score": dr["final_score"],
                "max_score": dr["max_score"],
                "ai_comments": dr["ai_comments"],
                "final_comments": dr["final_comments"],
            })

        result.update({
            "ai_total_score": score["ai_total_score"],
            "final_score": score["final_score"],
            "total_max": score["total_max"],
            "ai_summary_comment": score["ai_summary_comment"],
            "final_comments": score["final_comments"],
            "reviewed": bool(score["reviewed"]),
            "reviewed_at": score["reviewed_at"],
            "subject_check": score["subject_check"],
            "dimensions": dim_list,
        })

    return result


def delete_task(task_id: str) -> None:
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM score_dimensions WHERE task_id=%s", (task_id,))
        cur.execute("DELETE FROM score_results WHERE task_id=%s", (task_id,))
        cur.execute("DELETE FROM similarity_checks WHERE task_id=%s", (task_id,))
        cur.execute("DELETE FROM reports WHERE task_id=%s", (task_id,))
        cur.execute("DELETE FROM scoring_tasks WHERE id=%s", (task_id,))
        conn.commit()
        logger.info(f"Deleted task: {task_id}")
    except Exception as e:
        logger.error(f"Delete task failed: {e}")
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def get_task_stats(task_id: str) -> dict:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)

    cur.execute("SELECT total_reports, scored_count, reviewed_count FROM scoring_tasks WHERE id=%s", (task_id,))
    task = cur.fetchone() or {}

    cur.execute("SELECT COUNT(*) as cnt FROM score_results WHERE task_id=%s AND reviewed=1", (task_id,))
    reviewed = cur.fetchone()["cnt"] or 0

    cur.execute("SELECT AVG(final_score) as avg FROM score_results WHERE task_id=%s AND final_score > 0", (task_id,))
    avg_score = cur.fetchone()["avg"]

    cur.close()
    conn.close()

    return {
        "total_reports": task.get("total_reports", 0),
        "scored_count": task.get("scored_count", 0),
        "reviewed_count": reviewed,
        "avg_score": round(avg_score, 1) if avg_score else 0,
    }


def save_block(task_id: str, block: dict) -> str:
    import uuid
    conn = get_conn()
    cur = conn.cursor()
    block_id = str(uuid.uuid4())
    cur.execute(
        "INSERT INTO blocks (id, batch_id, task_id, document_name, block_index, raw_text, "
        "prev_50_chars, next_50_chars, confidence, is_complex, status, scoring_source) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            block_id,
            block.get("batch_id", task_id),
            task_id,
            block.get("document_name", ""),
            block.get("block_index", 0),
            block.get("raw_text", ""),
            block.get("prev_50_chars"),
            block.get("next_50_chars"),
            float(block.get("confidence", 0.95)),
            int(block.get("is_complex", False)),
            block.get("status", "pending"),
            block.get("scoring_source", ""),
        ),
    )
    conn.commit()
    cur.close()
    conn.close()
    return block_id


def save_blocks_batch(task_id: str, blocks: list[dict]) -> list[str]:
    ids = []
    for b in blocks:
        ids.append(save_block(task_id, b))
    return ids


def get_blocks(task_id: str, status: str | None = None) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    if status:
        cur.execute(
            "SELECT * FROM blocks WHERE task_id=%s AND status=%s ORDER BY block_index",
            (task_id, status),
        )
    else:
        cur.execute(
            "SELECT * FROM blocks WHERE task_id=%s ORDER BY block_index",
            (task_id,),
        )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    for r in rows:
        for field in ("ai_evidence", "graph_execution_trace"):
            if isinstance(r.get(field), str):
                r[field] = json.loads(r[field])
    return rows


def update_block(block_id: str, **kwargs) -> None:
    if not kwargs:
        return
    sets = ", ".join(f"{k}=%s" for k in kwargs)
    vals = list(kwargs.values()) + [block_id]
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"UPDATE blocks SET {sets} WHERE id=%s", vals)
    conn.commit()
    cur.close()
    conn.close()


def save_patch(block_id: str, patch: dict, teacher_id: str = "teacher") -> str:
    import uuid
    conn = get_conn()
    cur = conn.cursor()
    patch_id = str(uuid.uuid4())
    cur.execute(
        "INSERT INTO teacher_patches (id, block_id, patch_type, before_value, after_value, teacher_id) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (
            patch_id,
            block_id,
            patch.get("patch_type", "SCORE_MODIFY"),
            json.dumps(patch.get("before_value", {}), ensure_ascii=False),
            json.dumps(patch.get("after_value", {}), ensure_ascii=False),
            teacher_id,
        ),
    )
    conn.commit()
    cur.close()
    conn.close()
    return patch_id


def get_patches(block_id: str) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute(
        "SELECT * FROM teacher_patches WHERE block_id=%s ORDER BY created_at",
        (block_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    for r in rows:
        for field in ("before_value", "after_value"):
            if isinstance(r.get(field), str):
                r[field] = json.loads(r[field])
    return rows


def delete_patch(patch_id: str) -> bool:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM teacher_patches WHERE id=%s", (patch_id,))
    affected = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    return affected > 0


def apply_patches(block_snapshot: dict, patches: list[dict]) -> dict:
    result = dict(block_snapshot)
    for patch in patches:
        ptype = patch.get("patch_type", "")
        after = patch.get("after_value", {})
        if ptype == "SCORE_MODIFY":
            result["ai_score"] = after.get("score", result.get("ai_score"))
            result["ai_comment"] = after.get("comment", result.get("ai_comment"))
        elif ptype == "DIMENSION_MOVE":
            result["dimension_id"] = after.get("dimension_id", result.get("dimension_id"))
        elif ptype == "MERGE":
            result["merged_block_id"] = after.get("new_block_id")
            result["merged_text"] = after.get("merged_text", "")
            result["status"] = "merged"
        elif ptype == "SPLIT":
            result["split_block_ids"] = after.get("new_block_ids", [])
            result["status"] = "split"
    return result


if __name__ == "__main__":
    init_db()