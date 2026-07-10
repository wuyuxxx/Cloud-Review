"""MySQL 数据库初始化 — 全部数据持久化到数据库，
包括结构化数据（评分结果、维度分数）和非结构化数据（原始文件、图片）。
"""
import pymysql
from app.core.config import MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE


def get_conn():
    return pymysql.connect(
        host=MYSQL_HOST, port=MYSQL_PORT, user=MYSQL_USER,
        password=MYSQL_PASSWORD, database=MYSQL_DATABASE, charset='utf8mb4',
    )


def init_db():
    conn = get_conn()
    cursor = conn.cursor()

    # 评分任务 — 每个任务对应教师一次评分操作
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS scoring_tasks (
            id VARCHAR(64) PRIMARY KEY,
            rubric_raw LONGTEXT COMMENT '原始评分细则文本',
            rubric_parsed JSON COMMENT '解析后的结构化维度',
            rubric_filename VARCHAR(255) COMMENT '评分细则文件名',
            archive_file LONGBLOB COMMENT '原始压缩包二进制数据',
            archive_filename VARCHAR(255) COMMENT '压缩包文件名',
            status VARCHAR(20) DEFAULT 'pending' COMMENT 'pending/processing/completed/failed',
            total_reports INT DEFAULT 0,
            scored_count INT DEFAULT 0,
            error_msg TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # 学生报告 — 提取的文本和原始文件都在数据库中
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INT AUTO_INCREMENT PRIMARY KEY,
            task_id VARCHAR(64) NOT NULL,
            filename VARCHAR(255) NOT NULL COMMENT '原始文件名',
            student_id VARCHAR(100) COMMENT '从文件名提取的学号',
            text_content LONGTEXT COMMENT '提取的文本内容',
            file_content LONGBLOB COMMENT '原始 .docx/.doc/.pdf 二进制',
            file_type VARCHAR(20) COMMENT 'docx/doc/pdf',
            text_length INT DEFAULT 0,
            has_images TINYINT(1) DEFAULT 0,
            status VARCHAR(20) DEFAULT 'pending',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_task_id (task_id),
            INDEX idx_student (task_id, student_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # 评分结果 — 各维度分数和评语
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS score_results (
            id INT AUTO_INCREMENT PRIMARY KEY,
            task_id VARCHAR(64) NOT NULL,
            report_id INT,
            student_id VARCHAR(100),
            filename VARCHAR(255),
            total_score FLOAT,
            total_max FLOAT DEFAULT 100,
            dimensions JSON COMMENT '各维度分数详情',
            summary_comment TEXT,
            subject_check VARCHAR(20) DEFAULT '正常' COMMENT '学科校验结果',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_task (task_id),
            INDEX idx_student_id (student_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # 同批查重结果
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

    # 评分历史归档 — 最终输出的 Excel 结果
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS result_files (
            id INT AUTO_INCREMENT PRIMARY KEY,
            task_id VARCHAR(64) NOT NULL,
            filename VARCHAR(255),
            file_content LONGBLOB COMMENT '生成的 Excel 二进制',
            has_excel TINYINT(1) DEFAULT 0 COMMENT '是否有成绩 Excel',
            file_size INT DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_task (task_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    conn.commit()
    cursor.close()
    conn.close()
    print("Database tables created successfully")


if __name__ == "__main__":
    init_db()
