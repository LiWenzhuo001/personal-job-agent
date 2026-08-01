"""PostgreSQL + pgvector 异步数据层（SQLAlchemy 2.0 async + asyncpg）。

提供：
- async_engine / AsyncSessionLocal / Base
- get_db 依赖（FastAPI 用，AsyncSession）
- init_db：启动等待 Postgres 就绪、启用 vector 扩展并建表（幂等）

说明：
- 全部使用 SQLAlchemy 2.0 风格 select()/session.execute()，不再用 1.x 的 query()。
- pgvector 的 Vector 列、cosine_distance 比较器、TSVECTOR 生成列在异步下同样可用。
"""
import asyncio

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base

from app.config import settings

# 异步连接串（postgresql+asyncpg://...），向量与业务数据共用同一库
ASYNC_DATABASE_URL = settings.async_database_url

async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    pool_pre_ping=True,  # 自动剔除失效连接
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,  # 提交后对象仍可用，避免懒加载触发额外 IO
    autoflush=False,
)

Base = declarative_base()

# 确保模型被注册到 Base.metadata（必须在 Base 定义后导入）
from app.db import models  # noqa: E402,F401


async def get_db():
    """FastAPI 依赖：每次请求一个异步会话，结束自动关闭。"""
    async with AsyncSessionLocal() as session:
        yield session


async def init_db(max_retries: int = 30, retry_interval: float = 2.0) -> None:
    """等待 Postgres 就绪并初始化（幂等）。

    1) 重试连接（docker-compose 中后端依赖 postgres 的 healthcheck，
       本地直接跑也可能遇到 Postgres 尚未就绪，这里做重试兜底）；
    2) 启用 pgvector 扩展（仅需一次；docker 环境下由 initdb 脚本预建）；
    3) 创建所有表；
    4) 为 embeddings.embedding 建 HNSW 索引、为 search_vector 建 GIN 索引。
    """
    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            async with async_engine.connect() as conn:
                pass
            break
        except OperationalError as e:
            last_err = e
            if attempt < max_retries:
                await asyncio.sleep(retry_interval)
    else:
        raise last_err  # type: ignore[misc]

    # 启用 pgvector 扩展（非超级用户无权限时跳过，依赖 initdb 脚本预建）
    try:
        async with async_engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    except Exception as e:  # noqa: BLE001
        print(f"[INFO] 跳过 CREATE EXTENSION vector（可能已由初始化脚本创建或无权限）：{e}")

    # 建表（同步 DDL，经 run_sync 在异步连接上执行）
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # 轻量"迁移"：给已存在的表补新增列（create_all 不会为已有表加列，幂等）
        await conn.execute(
            text("ALTER TABLE knowledge_files ADD COLUMN IF NOT EXISTS error TEXT")
        )
        # 多租户隔离列：补列 + 把历史 NULL 行归到默认用户（不影响旧数据可见性）
        for tbl in ("embeddings", "knowledge_files", "chat_sessions"):
            await conn.execute(
                text(f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS user_id VARCHAR(64)")
            )
            await conn.execute(
                text(f"UPDATE {tbl} SET user_id = :u WHERE user_id IS NULL")
                .bindparams(u=settings.default_user)
            )

    # HNSW 索引（余弦检索加速）+ GIN 索引（全文检索加速）
    async with async_engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS embeddings_embedding_idx "
                "ON embeddings USING hnsw (embedding vector_cosine_ops)"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS embeddings_search_vector_idx "
                "ON embeddings USING gin (search_vector)"
            )
        )
