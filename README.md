# Cloud Review — 智能评阅系统

多维度报告自动评分与实时批阅工作台。

## 架构

| 模块 | 说明 |
|------|------|
| `app/core/` | 配置与数据模型 |
| `app/api/` | FastAPI 路由（上传/评分/批阅 API） |
| `app/llm/` | LLM 适配层（Ollama 本地模型） |
| `app/services/` | 评分引擎、文件解析、数据库、查重 |
| `app/web/` | 前端界面（三面板水平滚动） |

## 启动

```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 9667
```

前端访问 `http://localhost:9667/`，需要 MySQL + Redis + Ollama 环境。
