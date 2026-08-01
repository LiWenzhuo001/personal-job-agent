import threading

from app.config import settings

# 进程级单例：本地模型加载昂贵（读盘 + HF hub 网络检查），
# 不能每次请求都新建，否则高延迟且在外网不可达时会触发重试风暴。
_instance = None
_lock = threading.Lock()


def get_embeddings():
    """返回 LangChain Embeddings 实例（OpenAI 兼容接口或本地 bge，进程级单例）。"""
    global _instance
    if _instance is not None:
        return _instance
    with _lock:
        if _instance is not None:
            return _instance
        if settings.embedding_provider == "local":
            from langchain_huggingface import HuggingFaceEmbeddings

            _instance = HuggingFaceEmbeddings(model_name=settings.embedding_model)
        else:
            from langchain_openai import OpenAIEmbeddings

            _instance = OpenAIEmbeddings(
                model=settings.embedding_model,
                api_key=settings.embedding_api_key,
                base_url=settings.embedding_base_url,
                timeout=settings.embedding_timeout,  # 单次请求超时（秒）
                max_retries=settings.embedding_max_retries,  # 失败自动重试
            )
    return _instance
