import os
import json
import uuid
from datetime import datetime
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.core.rag import get_vectorstore

INDEX_PATH = Path(settings.raw_dir) / "index.json"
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


# ---------- 文件索引管理 ----------
def _read_index() -> dict:
    if INDEX_PATH.exists():
        return json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    return {"files": []}


def _write_index(data: dict):
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- 入库流程（LangChain 切分 + Chroma 持久化）----------
def save_and_index(filename: str, content: bytes) -> dict:
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".pdf", ".docx", ".txt", ".md"):
        raise ValueError("仅支持 PDF / Word(.docx) / TXT / MD 文件")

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
        get_vectorstore().add_documents(chunks)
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
    data = _read_index()
    data["files"].append(info)
    _write_index(data)
    return info


def list_files() -> list:
    return _read_index().get("files", [])


def delete_file(file_id: str) -> bool:
    data = _read_index()
    files = data.get("files", [])
    target = next((f for f in files if f["id"] == file_id), None)
    if not target:
        return False
    from app.core.rag import delete_by_source

    delete_by_source(target["filename"])
    for f in RAW_DIR.glob(f"{file_id}.*"):
        f.unlink(missing_ok=True)
    data["files"] = [f for f in files if f["id"] != file_id]
    _write_index(data)
    return True
