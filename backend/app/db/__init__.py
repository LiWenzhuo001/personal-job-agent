"""PostgreSQL + pgvector 数据层（SQLAlchemy 2.0 + psycopg2）。

提供：
- engine / SessionLocal / Base
- get_db 依赖（FastAPI 用）
- init_db：启动等待 Postgres 就绪、启用 vector 扩展并建表
"""
import time

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

# PostgreSQL 连接串（向量与业务数据共用同一库）
DATABASE_URL = settings.database_url

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # 自动剔除失效连接
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

# 确保模型被注册到 Base.metadata（必须在 Base 定义后导入）
from app.db import models  # noqa: E402,F401


def get_db():
    """FastAPI 依赖：每次请求一个会话，结束自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(max_retries: int = 30, retry_interval: float = 2.0) -> None:
    """等待 Postgres 就绪并初始化（幂等）。

    1) 重试连接（docker-compose 中后端依赖 postgres 的 healthcheck，
       本地直接跑也可能遇到 Postgres 尚未就绪，这里做重试兜底）；
    2) 启用 pgvector 扩展（仅需一次；docker 环境下由 initdb 脚本预建）；
    3) 创建所有表；
    4) 为 embeddings.embedding 建 HNSW 索引（加速余弦检索）。
    """
    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            conn = engine.connect()
            conn.close()
            break
        except OperationalError as e:
            last_err = e
            if attempt < max_retries:
                time.sleep(retry_interval)
    else:
        # 全部重试失败
        raise last_err  # type: ignore[misc]

    # 启用 pgvector 扩展（非超级用户无权限时跳过，依赖 initdb 脚本预建）
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    except Exception as e:  # noqa: BLE001
        print(f"[INFO] 跳过 CREATE EXTENSION vector（可能已由初始化脚本创建或无权限）：{e}")

    Base.metadata.create_all(bind=engine)

    # HNSW 索引：余弦检索加速；维度固定时方可创建（已在 Embedding 模型声明）
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS embeddings_embedding_idx "
                "ON embeddings USING hnsw (embedding vector_cosine_ops)"
            )
        )
        # GIN 索引：全文检索加速（混合检索的关键词路径）
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS embeddings_search_vector_idx "
                "ON embeddings USING gin (search_vector)"
            )
        )
