import os
from dotenv import load_dotenv

# 加载项目根目录下的 .env（无论 CWD 在哪里）
_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")
load_dotenv(dotenv_path=_env_path)

# LLM — 仅本地 Ollama
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "local")
LOCAL_MODEL_URL = os.getenv("LOCAL_MODEL_URL", "http://localhost:11434/api/chat")
LOCAL_MODEL_NAME = os.getenv("LOCAL_MODEL_NAME", "qwen3.5:9b")

# Server
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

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
