"""知识库服务——文档加载、文本切分、向量化入库、文件清单管理（全异步）。

核心流程：
1. 上传文件 → 保存原文到 data/raw/（以 file_id 命名，避免文件名冲突）
2. LangChain loader 按格式加载（PDF/DOCX/TXT/MD）
3. RecursiveCharacterTextSplitter 按中文标点递归切分（chunk_size=500, overlap=50）
4. 调用 rag.add_documents 写入 pgvector 的 embeddings 表
5. 同时在 knowledge_files 表（PostgreSQL）记录文件清单
"""

import asyncio
import os
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.core.rag import add_documents, delete_by_file_id
from app.core.context import get_current_user
from app.db import AsyncSessionLocal
from app.db.models import KnowledgeFile

# 原始文件存储目录（backend/data/raw/）
RAW_DIR = Path(settings.raw_dir)


# ---------- 文档加载（LangChain loaders）----------
def _load_documents(path: Path, ext: str):
    ext = ext.lower()
    if ext == ".pdf":
        return PyPDFLoader(str(path)).load()
    if ext == ".docx":
        return Docx2txtLoader(str(path)).load()
    if ext in (".txt", ".md"):
        return TextLoader(str(path), encoding="utf-8").load()
    raise ValueError(f"不支持的文件类型：{ext}")


def _load_and_split(save_path: Path, ext: str, filename: str, file_id: str):
    """加载并切分文档（CPU/IO 阻塞，放到线程池执行）。"""
    raw_docs = _load_documents(save_path, ext)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "\n", "。", "；", "，", " "],
    )
    chunks = splitter.split_documents(raw_docs)
    for d in chunks:
        d.metadata["source"] = filename
        d.metadata["file_id"] = file_id
    return chunks


# ---------- 入库流程（两步：先建待索引记录，后台任务再做索引）----------
async def create_pending_file(filename: str, content: bytes) -> dict:
    """第一步（快）：落盘原始文件 + 建 status=pending 的记录，立即返回。

    索引（加载/切分/向量化，耗时）由 run_indexing 在后台任务中执行，
    前端可通过 list_files 轮询 status（pending→indexing→indexed/failed）。
    """
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".pdf", ".docx", ".txt", ".md"):
        raise ValueError(f"不支持的文件类型：{ext}")

    file_id = uuid.uuid4().hex[:12]
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    save_path = RAW_DIR / f"{file_id}{ext}"
    save_path.write_bytes(content)

    async with AsyncSessionLocal() as session:
        session.add(
            KnowledgeFile(
                id=file_id,
                filename=filename,
                filetype=ext.lstrip("."),
                size=len(content),
                chunks=0,
                status="pending",
                user_id=get_current_user(),
                created_at=datetime.utcnow(),
            )
        )
        await session.commit()

    return {
        "id": file_id,
        "filename": filename,
        "filetype": ext.lstrip("."),
        "size": len(content),
        "chunks": 0,
        "status": "pending",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


async def run_indexing(file_id: str, filename: str, ext: str) -> None:
    """第二步（慢，后台任务）：加载+切分+向量化，然后更新状态为 indexed/failed。"""
    save_path = RAW_DIR / f"{file_id}{ext}"
    status, error, n = "indexed", None, 0
    try:
        # 先标记 indexing
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(KnowledgeFile).where(KnowledgeFile.id == file_id)
            )
            rec = result.scalars().first()
            if rec:
                rec.status = "indexing"
                await session.commit()

        chunks = await asyncio.to_thread(_load_and_split, save_path, ext, filename, file_id)
        await add_documents(chunks)
        n = len(chunks)
    except Exception as e:  # noqa: BLE001
        status, error = "failed", str(e)[:500]

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(KnowledgeFile).where(KnowledgeFile.id == file_id)
        )
        rec = result.scalars().first()
        if rec:
            rec.status = status
            rec.chunks = n
            rec.error = error
            await session.commit()


async def list_files() -> list:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(KnowledgeFile)
            .where(KnowledgeFile.user_id == get_current_user())
            .order_by(KnowledgeFile.created_at.desc())
        )
        rows = result.scalars().all()
        return [
            {
                "id": r.id,
                "filename": r.filename,
                "filetype": r.filetype,
                "size": r.size,
                "chunks": r.chunks,
                "status": r.status,
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M")
                if r.created_at
                else "",
            }
            for r in rows
        ]


async def delete_file(file_id: str) -> bool:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(KnowledgeFile).where(
                KnowledgeFile.id == file_id,
                KnowledgeFile.user_id == get_current_user(),
            )
        )
        rec = result.scalars().first()
        if not rec:
            return False
        await delete_by_file_id(file_id)
        for f in RAW_DIR.glob(f"{file_id}.*"):
            f.unlink(missing_ok=True)
        await session.delete(rec)
        await session.commit()
        return True
