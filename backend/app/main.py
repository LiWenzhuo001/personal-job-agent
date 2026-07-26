"""FastAPI 应用入口——启动、中间件、健康检查。

职责：
1. 应用生命周期管理（lifespan）：建目录、连库建表、预热 embedding
2. CORS 中间件配置
3. 路由注册（/api/chat、/api/kb、/api/resume）
4. 健康检查接口（/health）
"""

import asyncio
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.config import settings
from app.api import chat, knowledge, resume
from app.db import init_db, engine
from sqlalchemy import text as sql_text


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.raw_dir, exist_ok=True)
    # 等待 Postgres 就绪并建表（含 pgvector 扩展与 HNSW 索引）；
    # 若仍连不上则告警但不阻断启动
    app.state.db_ready = False
    try:
        init_db()
        app.state.db_ready = True
    except Exception as e:  # noqa: BLE001
        print(f"[WARNING] PostgreSQL 初始化失败，数据库相关功能将不可用：{e}")

    # 预热 embedding 模型：本地模型首次加载需读盘（必要时经镜像下载），
    # 提前在启动阶段完成，避免首个聊天请求被阻塞到网关超时。
    if settings.embedding_provider == "local":
        try:
            from app.core.embed import get_embeddings

            await asyncio.to_thread(get_embeddings)
            print("[INFO] embedding 模型预热完成")
        except Exception as e:  # noqa: BLE001
            print(f"[WARNING] embedding 模型预热失败：{e}")

    # 预热 cross-encoder 重排模型：首次启用会下载（走 HF_ENDPOINT 镜像）。
    # 提前加载，避免首个检索请求被大模型下载阻塞；失败仅告警，不阻断启动。
    if settings.enable_reranker:
        try:
            from app.core.rerank import get_reranker

            await asyncio.to_thread(get_reranker)
            print(f"[INFO] reranker 模型预热完成（{settings.reranker_model}）")
        except Exception as e:  # noqa: BLE001
            print(f"[WARNING] reranker 模型预热失败（检索将回退为重排关闭）：{e}")
    yield


app = FastAPI(title="李文卓求职 Agent", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

app.include_router(chat.router, prefix="/api")
app.include_router(knowledge.router, prefix="/api")
app.include_router(resume.router, prefix="/api")


@app.get("/health")
def health():
    db_ok = getattr(app.state, "db_ready", False)
    if db_ok:
        try:
            with engine.connect() as conn:
                conn.execute(sql_text("SELECT 1"))
        except Exception:
            db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "unavailable",
        "message": "个人求职 Agent 服务正常" if db_ok else "数据库不可用",
    }
