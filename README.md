# 个人求职 Agent

一个**关于你自己的专属求职 Agent**：以你的简历、项目经验、教育背景、技能证书为个人知识库，借助 LangChain + 大模型（RAG 检索增强）实现**智能问答、角色扮演、简历生成**，帮助你高效地在求职中展示自己。

> **v1.1.0 升级说明**：前端已迁移到 **uni-app（Vue3 + Vite，H5 端优先）**；后端接入 **PostgreSQL + pgvector** 作为统一数据库——**向量（RAG）与业务关系数据（知识库清单、会话、消息）共用同一个 Postgres 库**，实现「向量 + 关系」单库统一（取代原先的 Chroma + MySQL 双库方案）。知识库文件清单与**对话/聊天历史现已持久化**，刷新或重启后不再丢失。

## 功能特性

- **知识库管理**：上传 PDF / Word(.docx) / TXT / MD，自动解析、递归切分并写入 **pgvector**（个人简历不出本地）。文件清单持久化到 PostgreSQL。
- **智能问答**：基于个人资料回答关于背景、经验、技能的问题，并附带来源引用。
- **角色扮演**：支持「项目经理」与「大学生」两种预设视角，通过 system prompt 切换回答口吻与侧重点。
- **简历生成**：输入目标岗位 / 公司，从知识库检索并生成结构化 Markdown 简历，一键导出 **Word / PDF**。
- **会话持久化**：对话按「会话（Session）」组织，历史消息落库 PostgreSQL，支持多会话切换与历史回看。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | Python 3.12 + FastAPI + **LangChain**（ChatOpenAI / OpenAIEmbeddings / RecursiveCharacterTextSplitter） |
| 数据库 | **PostgreSQL 16 + pgvector**（向量与关系数据**共用同一库**：`embeddings` 表存向量，`knowledge_files` / `chat_sessions` / `chat_messages` 存业务数据） |
| 前端 | **uni-app（Vue3 + Vite，H5 端优先）** + TypeScript + TailwindCSS + 本地内联 SVG 图标 |
| 大模型 | OpenAI 兼容接口（DeepSeek / 通义千问 / 智谱 GLM 等，在 `.env` 配置 `base_url` 与 `api_key`） |
| 向量库 | **pgvector**（PostgreSQL 扩展，零独立向量服务） |

## 目录结构

```
e:/self/
├── backend/                 # FastAPI + LangChain 后端
│   ├── app/
│   │   ├── core/            # llm / embed / rag / roles 核心封装
│   │   ├── services/        # kb_service（解析入库）、resume_service（生成导出）
│   │   ├── api/             # chat / knowledge / resume 路由
│   │   ├── models/          # Pydantic schemas
│   │   ├── db/              # PostgreSQL + pgvector 数据层（engine / session / ORM 模型）
│   │   │   ├── __init__.py  # engine、get_db、init_db（启用 vector 扩展 + 建表 + HNSW 索引）
│   │   │   └── models.py    # Embedding / KnowledgeFile / ChatSession / ChatMessage
│   │   ├── config.py        # 配置（含 PostgreSQL 连接与 EMBED_DIM）
│   │   └── main.py          # 入口（lifespan 中 init_db）
│   ├── data/                # 上传原文（已在 .gitignore）
│   ├── initdb/              # 01-extensions.sql：首次启动启用 vector 扩展
│   ├── requirements.txt     # sqlalchemy / psycopg2-binary / pgvector
│   ├── .env.example         # PostgreSQL + pgvector 配置段
│   └── Dockerfile
├── frontend/                # uni-app（H5 优先）前端
│   ├── src/pages/           # chat / resume 两个页面（pages.json 驱动，无 vue-router）
│   ├── src/components/      # ChatPanel / RoleSwitcher / KnowledgeManager / ResumeGenerator / Icon
│   ├── src/api/client.ts    # uni.request 封装 + SSE 流式（fetch + ReadableStream）
│   ├── src/static/          # tabBar 图标
│   ├── pages.json / manifest.json / uni.scss
│   └── Dockerfile / nginx.conf
└── docker-compose.yml       # postgres(pgvector) + backend + frontend
```

## 快速开始（本地开发）

### 1. 后端 + PostgreSQL（含 pgvector）

```bash
# 启动带 pgvector 的 PostgreSQL（或已有的本地实例，需已启用 vector 扩展）
docker run -d --name job_agent_postgres \
  -e POSTGRES_USER=job_agent -e POSTGRES_PASSWORD=job_agent123 \
  -e POSTGRES_DB=job_agent -p 5432:5432 \
  pgvector/pgvector:0.8.0-pg16

cd backend
pip install -r requirements.txt          # 建议使用虚拟环境
cp .env.example .env                     # 然后填写你的 API Key 与 PostgreSQL 连接
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`.env` 关键配置：

```ini
# 大模型
LLM_API_KEY=你的key
LLM_BASE_URL=https://api.deepseek.com/v1   # 或通义/智谱的兼容地址
LLM_MODEL=deepseek-chat
EMBEDDING_PROVIDER=api                     # api 走兼容接口；local 走本地 bge
EMBEDDING_API_KEY=你的embedding_key
EMBEDDING_MODEL=text-embedding-3-small     # 或 bge-m3

# 向量维度：必须与 EMBEDDING_MODEL 一致！
# text-embedding-3-small=1536 / text-embedding-3-large=3072 / BAAI/bge-m3=1024
EMBED_DIM=1536

# PostgreSQL + pgvector（向量与业务数据共用同一库）
POSTGRES_HOST=postgres     # 本地直连时改为 127.0.0.1
POSTGRES_PORT=5432
POSTGRES_DB=job_agent
POSTGRES_USER=job_agent
POSTGRES_PASSWORD=job_agent123
# 也可直接给完整连接串（优先级最高）：
# DATABASE_URL=postgresql+psycopg2://job_agent:job_agent123@127.0.0.1:5432/job_agent
```

> 后端启动时会自动 `CREATE EXTENSION IF NOT EXISTS vector`（docker 环境下由 `initdb/01-extensions.sql` 以超级用户预建）、`CREATE TABLE` 并为 `embeddings.embedding` 建 HNSW 索引；在 PostgreSQL 未就绪时会**重试等待**（默认 30 次、每次 2 秒），不会因启动顺序问题直接崩溃。

### 2. 前端（uni-app H5）

```bash
cd frontend
npm install
npm run dev:h5                             # H5 开发，默认 http://localhost:5173
# 生产构建产物位于 dist/build/h5
npm run build:h5
```

前端通过 Vite 代理把 `/api` 转发到后端 `http://localhost:8000`（见 `vite.config.ts`）。
H5 端直接使用浏览器原生 `fetch` + `ReadableStream` 解析 SSE 流式响应。

## 使用流程

1. 在右侧「我的知识库」上传简历、项目经验、教育背景、技能证书等资料（自动切分入库，清单写入 PostgreSQL）。
2. 顶部切换「项目经理 / 大学生」视角。
3. 在对话区提问，或进入「简历生成」页填写目标岗位后一键生成并导出。
4. 对话按会话保存，刷新/重启后可在历史中回看与切换。

## LangChain 架构要点

整条链路遵循标准 LangChain Agent / RAG 范式：

```
Document Loaders (PyPDFLoader / Docx2txtLoader / TextLoader)
   └─ RecursiveCharacterTextSplitter  →  pgvector（embeddings 表，余弦检索）
          └─ get_retriever()  →  ChatPromptTemplate | ChatOpenAI  (LCEL)
                 └─ astream()  →  SSE 流式返回前端
```

- **解析与入库**：`services/kb_service.py` 用 LangChain 文档加载器读取多种格式，按中文分隔符递归切分，调用 `core/rag.add_documents` 写入 pgvector（`embeddings` 表）；同时在 PostgreSQL 记录文件清单（替代原 `data/raw/index.json`）。
- **问答 / 角色扮演**：`api/chat.py` 用检索器对 `embeddings` 表做余弦相似检索取 Top-K 资料，拼入角色化 system prompt，通过 LCEL 链 `prompt | ChatOpenAI` 以 `astream` 流式输出；历史消息来自 PostgreSQL（最多取最近 12 条）。
- **简历生成**：`services/resume_service.py` 用检索结果 + `ChatPromptTemplate` 生成 Markdown，再经 `python-docx` / `reportlab` 导出 Word / PDF。

## 数据库设计（PostgreSQL + pgvector，单库统一）

| 表 | 作用 |
| --- | --- |
| `embeddings` | **RAG 向量片段**：内容文本、`embedding vector(EMBED_DIM)` 列、来源文件名、file_id、meta（HNSW 索引加速余弦检索） |
| `knowledge_files` | 知识库文件清单：文件名、类型、大小、分块数、状态、上传时间 |
| `chat_sessions` | 会话：id、标题、角色视角、创建/更新时间 |
| `chat_messages` | 消息：自增 id、所属 session、role（user/assistant）、内容、来源、时间（级联删除） |

> 向量与业务数据在同一 Postgres 实例同一库中，可用一条 SQL 同时做向量检索与关系过滤（如 `WHERE source = ? ORDER BY embedding <=> ? LIMIT k`），无需跨库 JOIN 或双写一致性处理。

## 常见问题

- **缺少 API Key**：聊天与上传资料（需 embedding）都会校验 Key，请先在 `.env` 配置。
- **8000 端口被占用**：用 `uvicorn ... --port 8010` 并同步修改 `vite.config.ts` 的 proxy 目标。
- **本地 Embedding**：将 `EMBEDDING_PROVIDER` 设为 `local` 可免去 embedding 费用，但需已安装 `sentence-transformers` 且首次会下载 bge 模型。
- **EMBED_DIM 不匹配**：`EMBED_DIM` 必须与 `EMBEDDING_MODEL` 的维度一致（如上表）。更换 embedding 模型后请同步修改 `EMBED_DIM`，并清空 `embeddings` 表（`DELETE FROM embeddings;`）后重新入库。
- **PostgreSQL 连接失败**：确认 `POSTGRES_*` 配置正确；若用 docker-compose，后端会等待 `postgres` 健康检查通过后再连库。
- **vector 扩展缺失**：自建 PostgreSQL 需在库里执行一次 `CREATE EXTENSION IF NOT EXISTS vector;`（docker 环境已通过 `initdb/01-extensions.sql` 自动完成）。
- **PDF 解析质量**：使用 `pypdf`，复杂排版（多栏/表格）可能需后期校对。

## Docker 部署

```bash
docker compose up --build
```

将同时启动 **PostgreSQL（pgvector，:5432）**、后端（:8000）与前端（H5 构建产物由 nginx 提供并反向代理 `/api`）。
后端通过 `depends_on: postgres: condition: service_healthy` 与启动重试逻辑保证在 PostgreSQL 就绪后再建表；`embeddings` 表的 HNSW 索引会在首次启动时创建。
