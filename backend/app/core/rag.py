from app.config import settings
from app.core.embed import get_embeddings
from langchain_chroma import Chroma


def get_vectorstore() -> Chroma:
    """获取 LangChain Chroma 矢量库（本地持久化）。"""
    return Chroma(
        collection_name=settings.collection_name,
        embedding_function=get_embeddings(),
        persist_directory=settings.chroma_persist_dir,
    )


def get_retriever():
    """构建检索器，供 RAG 链使用。"""
    return get_vectorstore().as_retriever(search_kwargs={"k": settings.top_k})


def query(text: str, top_k: int = None) -> list:
    """简单检索，返回与旧结构兼容的 dict 列表。"""
    k = top_k or settings.top_k
    docs = get_vectorstore().similarity_search(text, k=k)
    return [
        {
            "text": d.page_content,
            "source": d.metadata.get("source", "未知"),
            "score": 0.0,
        }
        for d in docs
    ]


def count() -> int:
    try:
        return get_vectorstore()._collection.count()
    except Exception:
        return 0


def delete_by_source(source: str):
    get_vectorstore().delete(where={"source": source})
