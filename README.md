# 个人求职 Agent

一个**关于你自己的专属求职 Agent**：以你的简历、项目经验、教育背景、技能证书为个人知识库，借助 LangChain + 大模型（RAG 检索增强）实现**智能问答、角色扮演、简历生成**，帮助你高效地在求职中展示自己。

## 功能特性

- **知识库管理**：上传 PDF / Word(.docx) / TXT / MD，自动解析、递归切分并用 Chroma 本地向量库持久化（个人简历不出本地）。
- **智能问答**：基于个人资料回答关于背景、经验、技能的问题，并附带来源引用。
- **角色扮演**：支持「项目经理」与「大学生」两种预设视角，通过 system prompt 切换回答口吻与侧重点。
- **简历生成**：输入目标岗位 / 公司，从知识库检索并生成结构化 Markdown 简历，一键导出 **Word / PDF**。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | Python 3.12 + FastAPI + **LangChain**（ChatOpenAI / OpenAIEmbeddings / Chroma / RecursiveCharacterTextSplitter） |
| 前端 | Vue 3 + Vite + TypeScript + TailwindCSS + lucide-vue-next + vue-router |
| 大模型 | OpenAI 兼容接口（DeepSeek / 通义千问 / 智谱 GLM 等，在 `.env` 配置 `base_url` 与 `api_key`） |
| 向量库 | Chroma（本地持久化，零外部依赖） |

## 目录结构

```
e:/self/
├── backend/                 # FastAPI + LangChain 后端
│   ├── app/
│   │   ├── core/            # llm / embed / rag / roles 核心封装
│   │   ├── services/        # kb_service（解析入库）、resume_service（生成导出）
│   │   ├── api/             # chat / knowledge / resume 路由
│   │   ├── models/          # Pydantic schemas
│   │   ├── config.py        # 配置
│   │   └── main.py          # 入口
│   ├── data/                # 上传原文 + Chroma 向量（已在 .gitignore）
│   ├── requirements.txt
│   ├── .env.example
│   └── Dockerfile
├── frontend/                # Vue 3 前端
│   ├── src/components/      # ChatPanel / RoleSwitcher / KnowledgeManager / ResumeGenerator
│   ├── src/views/           # ChatView / ResumeView
│   ├── src/api/client.ts    # axios + SSE 流式封装
│   └── Dockerfile / nginx.conf
└── docker-compose.yml
```

## 快速开始（本地开发）

### 1. 后端

```bash
cd backend
pip install -r requirements.txt          # 建议使用虚拟环境
cp .env.example .env                     # 然后填写你的 API Key
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`.env` 关键配置：

```ini
LLM_API_KEY=你的key
LLM_BASE_URL=https://api.deepseek.com/v1   # 或通义/智谱的兼容地址
LLM_MODEL=deepseek-chat
EMBEDDING_PROVIDER=api                     # api 走兼容接口；local 走本地 bge
EMBEDDING_API_KEY=你的embedding_key
EMBEDDING_MODEL=text-embedding-3-small     # 或 bge-m3
```

### 2. 前端

```bash
cd frontend
npm install
npm run dev                                # 默认 http://localhost:5173
```

前端通过 Vite 代理把 `/api` 转发到后端 `http://localhost:8000`（见 `vite.config.ts`）。

## 使用流程

1. 在右侧「我的知识库」上传简历、项目经验、教育背景、技能证书等资料（自动切分入库）。
2. 顶部切换「项目经理 / 大学生」视角。
3. 在对话区提问，或进入「简历生成」页填写目标岗位后一键生成并导出。

## LangChain 架构要点

整条链路遵循标准 LangChain Agent / RAG 范式：

```
Document Loaders (PyPDFLoader / Docx2txtLoader / TextLoader)
   └─ RecursiveCharacterTextSplitter  →  Chroma（本地持久化向量库）
          └─ as_retriever()  →  ChatPromptTemplate | ChatOpenAI  (LCEL)
                 └─ astream()  →  SSE 流式返回前端
```

- **解析与入库**：`services/kb_service.py` 用 LangChain 文档加载器读取多种格式，按中文分隔符递归切分，写入 Chroma。
- **问答 / 角色扮演**：`api/chat.py` 用检索器取 Top-K 资料，拼入角色化 system prompt，通过 LCEL 链 `prompt | ChatOpenAI` 以 `astream` 流式输出，前端用 SSE 接收。
- **简历生成**：`services/resume_service.py` 用检索结果 + `ChatPromptTemplate` 生成 Markdown，再经 `python-docx` / `reportlab` 导出 Word / PDF。

## 常见问题

- **缺少 API Key**：聊天与上传资料（需 embedding）都会校验 Key，请先在 `.env` 配置。
- **8000 端口被占用**：用 `uvicorn ... --port 8010` 并同步修改 `vite.config.ts` 的 proxy 目标。
- **本地 Embedding**：将 `EMBEDDING_PROVIDER` 设为 `local` 可免去 embedding 费用，但需已安装 `sentence-transformers` 且首次会下载 bge 模型。
- **PDF 解析质量**：使用 `pypdf`，复杂排版（多栏/表格）可能需后期校对。

## Docker 部署

```bash
docker compose up --build
```

将同时启动后端（:8000）与前端（:5173，由 nginx 提供并反向代理 `/api`）。
