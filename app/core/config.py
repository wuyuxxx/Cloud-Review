import os
from dotenv import load_dotenv

_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")
load_dotenv(dotenv_path=_env_path)

# ── 统一 LLM API 配置 ──
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_API_BASE_URL = os.getenv("LLM_API_BASE_URL", "https://shriek-eldercare-viability.ngrok-free.dev/v1")

# ── 角色-模型映射（评分流水线专用） ──
# 文档提取用代码完成，不使用LLM
ROLE_MODEL_MAP = {
    "analyzer": os.getenv("ROLE_MODEL_ANALYZER", "qwen2.5:7b"),        # Agent1: 维度提取
    "vision": os.getenv("ROLE_MODEL_VISION", "minicpm-v:8b"),          # Agent2: 多模态内容提取
    "evidence": os.getenv("ROLE_MODEL_EVIDENCE", "qwen2.5:7b"),        # Agent3: 证据映射
    "scorer": os.getenv("ROLE_MODEL_SCORER", "qwen2.5:1.5b"),          # Agent4: 单维度评分
    "judge": os.getenv("ROLE_MODEL_JUDGE", "qwen2.5:7b"),              # Agent5: 汇总裁判
    "summary": os.getenv("ROLE_MODEL_SUMMARY", "qwen2.5:7b"),          # Agent6: 多实验汇总
    "detector": os.getenv("ROLE_MODEL_DETECTOR", "qwen2.5:1.5b"),      # 实验检测
}

# ── 模型能力分类（用于并发控制） ──
MODEL_CAPABILITY = {
    "qwen2.5:1.5b": "small",
    "qwen2.5:7b": "medium",
    "minicpm-v:8b": "medium",
}

# ── 并发控制配置 ──
CONCURRENCY_CONFIG = {
    "small": int(os.getenv("CONCURRENCY_SMALL", "20")),
    "medium": int(os.getenv("CONCURRENCY_MEDIUM", "8")),
    "vision": int(os.getenv("CONCURRENCY_VISION", "2")),
}

# ── 保留向后兼容的模型配置 ──
MODEL_STRONG = ROLE_MODEL_MAP["judge"]
MODEL_FAST = ROLE_MODEL_MAP["scorer"]
MODEL_VISION = ROLE_MODEL_MAP["vision"]
MODEL_ANALYZER = ROLE_MODEL_MAP["analyzer"]

# Server
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "9666"))

# Paths
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
RUBRIC_DIR = os.path.join(DATA_DIR, "rubrics")
REPORT_DIR = os.path.join(DATA_DIR, "reports")
RESULT_DIR = os.path.join(DATA_DIR, "results")

# MySQL
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "report_scorer")

# Redis
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
REDIS_TTL = int(os.getenv("REDIS_TTL", "604800"))
