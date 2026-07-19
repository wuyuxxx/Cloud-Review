# Cloud-Review

智能评阅系统 — 基于 AI 的多维度报告评分与审阅平台。

## 功能特性

- **评分细则解析** — 支持 .txt/.docx/.doc/.xlsx/.pdf 格式上传，自动提取评分维度与权重配置
- **多维度 AI 评分** — 基于 LangGraph 的多 Agent 流水线架构，支持证据映射、维度评分、汇总裁判
- **实时进度反馈** — SSE 驱动的实时评分进度推送，支持并行评分（最多 8 份报告）
- **审阅工作台** — 三面板布局：学生列表、报告内容、评分调整，支持教师手动干预
- **成绩导出** — 一键导出 Excel 评分汇总与评分依据文档

## 技术栈

### 后端
- Python 3.10+
- FastAPI — 高性能 API 框架
- LangGraph — 多 Agent 工作流编排
- MySQL — 数据持久化
- Redis Stack — 缓存 + 任务队列 + Pub/Sub
- python-docx / openpyxl — 文档处理

### 前端
- Vue 3 + Vite
- Vue Router — 路由管理
- Tailwind CSS 3 — 样式框架
- Element Plus — UI 组件库
- SSE (Server-Sent Events) — 实时通信

### AI 模型
- qwen2.5:7b — 通用能力，用于维度提取、证据映射、汇总裁判
- qwen2.5:1.5b — 轻量级模型，用于并行评分任务
- minicpm-v:8b — 多模态模型，用于文档内容提取

## 部署指南

### 环境要求
- Python 3.10+
- MySQL 5.7+ / MariaDB
- Redis 7.0+（推荐使用 Redis Stack）

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置环境变量

复制 `.env` 文件并修改配置：

```bash
cp .env.example .env
```

编辑 `.env` 文件，填入以下配置：

```env
# LLM API 配置
LLM_API_KEY=your-api-key-here
LLM_API_BASE_URL=https://your-llm-api-host/v1

# MySQL 配置
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your-mysql-password
MYSQL_DATABASE=report_scorer

# Redis 配置
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=your-redis-password
```

### 启动服务

使用 `server.bat`（Windows）：

```bash
server.bat start
```

或直接启动：

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 9666
```

### 启动前端

```bash
cd frontend
npm install
npm run dev
```

访问 `http://localhost:5173/`。

## 使用流程

1. **上传评分细则** — 支持 .doc/.docx/.xlsx 格式，系统自动解析评分维度
2. **确认评分细则** — 预览并确认提取的评分维度和权重
3. **上传学生报告** — 上传压缩包（.zip），支持批量上传
4. **开始评分** — 系统自动执行 AI 评分流水线
5. **审阅与调整** — 在审阅工作台查看 AI 评分结果，支持手动调整分数
6. **导出成绩** — 导出 Excel 评分表和评分依据文档

## 项目结构

```
├── app/                    # 后端应用
│   ├── api/                # API 路由
│   │   ├── routes.py       # 评分相关路由
│   │   ├── auth.py         # 认证路由
│   │   └── middleware.py   # 中间件
│   ├── core/               # 核心配置与模型
│   │   ├── config.py       # 配置管理
│   │   └── models.py       # 数据库模型
│   ├── llm/                # LLM 适配器
│   │   ├── adapter.py      # LLM API 适配器
│   │   └── prompts.py      # 提示词模板
│   ├── services/           # 业务服务
│   │   ├── agent_orchestrator.py  # 多 Agent 编排
│   │   ├── database.py     # 数据库操作
│   │   ├── redis_client.py # Redis 客户端
│   │   └── file_service.py # 文件处理服务
│   └── main.py             # 应用入口
├── frontend/               # 前端应用
│   ├── src/
│   │   ├── views/          # 页面组件
│   │   ├── layouts/        # 布局组件
│   │   ├── router/         # 路由配置
│   │   └── utils/          # 工具函数
│   └── package.json
├── requirements.txt        # Python 依赖
└── server.bat              # 启动脚本（Windows）
```

## 核心架构

### 多 Agent 评分流水线

系统采用 LangGraph 实现多 Agent 协作的评分流程：

1. **Agent1 (Analyzer)** — 评分细则维度提取
2. **Agent2 (Vision)** — 多模态文档内容提取
3. **Agent3 (Evidence)** — 证据映射（报告内容 → 评分维度）
4. **Agent4 (Scorer)** — 单维度并行评分
5. **Agent5 (Judge)** — 汇总裁判与评语生成
6. **Agent6 (Summary)** — 多实验报告汇总

### 实时通信

使用 SSE (Server-Sent Events) 实现评分进度的实时推送：

- 后端通过 `progress_callback` 发送进度事件
- 前端通过 EventSource 监听进度更新
- 支持进度百分比、当前步骤、已完成报告数等信息

## License

MIT License
