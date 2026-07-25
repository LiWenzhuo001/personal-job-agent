"""知识库服务——文档加载、文本切分、向量化入库、文件清单管理。

核心流程：
1. 上传文件 → 保存原文到 data/raw/（以 file_id 命名，避免文件名冲突）
2. LangChain loader 按格式加载（PDF/DOCX/TXT/MD）
3. RecursiveCharacterTextSplitter 按中文标点递归切分（chunk_size=500, overlap=50）
4. 调用 rag.add_documents 写入 pgvector 的 embeddings 表
5. 同时在 knowledge_files 表（PostgreSQL）记录文件清单
"""

import os
import uuid
from datetime import datetime
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.core.rag import add_documents
from app.db import SessionLocal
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


# ---------- 入库流程（LangChain 切分 + pgvector 持久化 + Postgres 记录）----------
def save_and_index(filename: str, content: bytes) -> dict:
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".pdf", ".docx", ".txt", ".md"):
        raise ValueError(f"不支持的文件类型：{ext}")

    file_id = uuid.uuid4().hex[:12]
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    save_path = RAW_DIR / f"{file_id}{ext}"
    save_path.write_bytes(content)

    try:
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
        add_documents(chunks)
    except Exception as e:
        save_path.unlink(missing_ok=True)
        raise e

    info = {
        "id": file_id,
        "filename": filename,
        "filetype": ext.lstrip("."),
        "size": len(content),
        "chunks": len(chunks),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    # 写入 Postgres（替代原 raw/index.json）
    db = SessionLocal()
    try:
        db.add(
            KnowledgeFile(
                id=file_id,
                filename=filename,
                filetype=ext.lstrip("."),
                size=len(content),
                chunks=len(chunks),
                status="indexed",
                created_at=datetime.utcnow(),
            )
        )
        db.commit()
    finally:
        db.close()

    return info


def list_files() -> list:
    db = SessionLocal()
    try:
        rows = (
            db.query(KnowledgeFile)
            .order_by(KnowledgeFile.created_at.desc())
            .all()
        )
        return [
            {
                "id": r.id,
                "filename": r.filename,
                "filetype": r.filetype,
                "size": r.size,
                "chunks": r.chunks,
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M")
                if r.created_at
                else "",
            }
            for r in rows
        ]
    finally:
        db.close()


def delete_file(file_id: str) -> bool:
    db = SessionLocal()
    try:
        rec = (
            db.query(KnowledgeFile).filter(KnowledgeFile.id == file_id).first()
        )
        if not rec:
            return False
        from app.core.rag import delete_by_file_id

        delete_by_file_id(file_id)
        for f in RAW_DIR.glob(f"{file_id}.*"):
            f.unlink(missing_ok=True)
        db.delete(rec)
        db.commit()
        return True
    finally:
        db.close()
