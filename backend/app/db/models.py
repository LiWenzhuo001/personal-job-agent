"""ORM 模型：知识库文件、聊天会话、聊天消息、RAG 向量片段。"""
import json
import uuid
from datetime import datetime

from sqlalchemy import Column, Computed, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import TSVECTOR
from pgvector.sqlalchemy import Vector

from app.config import settings
from app.db import Base


class Embedding(Base):
    """RAG 向量片段（pgvector）。

    与业务表（knowledge_files / chat_sessions / chat_messages）共享同一个
    PostgreSQL 库，实现「向量 + 关系」单库统一。embedding 列维度由
    settings.embed_dim 决定（须与 embedding 模型维度一致）。

    search_vector 为 PostgreSQL 生成的 tsvector 列，用于全文检索（混合检索）。
    """

    __tablename__ = "embeddings"

    id = Column(String(36), primary_key=True, default=lambda: uuid.uuid4().hex)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(settings.embed_dim), nullable=False)
    source = Column(String(255), nullable=False, index=True)  # 文件名
    file_id = Column(String(32), index=True)
    user_id = Column(String(64), index=True, default="default")  # 多租户隔离
    meta_json = Column(Text)  # 其它 metadata 的 JSON 字符串
    # 全文检索向量（PostgreSQL 生成列，自动从 content 生成）
    search_vector = Column(
        TSVECTOR,
        Computed("to_tsvector('simple', content)", persisted=True),
    )
    created_at = Column(DateTime, default=datetime.utcnow)


class KnowledgeFile(Base):
    """已上传并入库的知识库文件（替代原 raw/index.json）。

    status 状态机：pending（已落盘待索引）→ indexing（索引中）→ indexed（完成）/ failed（失败）。
    error 记录失败原因（便于前端展示与排查）。
    """

    __tablename__ = "knowledge_files"

    id = Column(String(32), primary_key=True)
    filename = Column(String(255), nullable=False)
    filetype = Column(String(16), default="")
    size = Column(Integer, default=0)
    chunks = Column(Integer, default=0)
    status = Column(String(16), default="pending")  # pending|indexing|indexed|failed
    error = Column(Text)  # 索引失败原因
    user_id = Column(String(64), index=True, default="default")  # 多租户隔离
    created_at = Column(DateTime, default=datetime.utcnow)


class ChatSession(Base):
    """一次连续对话的会话。"""

    __tablename__ = "chat_sessions"

    id = Column(String(32), primary_key=True)
    title = Column(String(255), default="新对话")
    role = Column(String(32), default="project_manager")
    user_id = Column(String(64), index=True, default="default")  # 多租户隔离
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ChatMessage(Base):
    """会话中的单条消息（user / assistant）。sources 以 JSON 字符串存储。"""

    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(
        String(32),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        index=True,
    )
    role = Column(String(16), nullable=False)
    content = Column(Text, default="")
    sources = Column(Text, default="[]")
    created_at = Column(DateTime, default=datetime.utcnow)
