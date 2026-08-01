from app.config import settings
from langchain_openai import ChatOpenAI


def get_llm(streaming: bool = False, temperature: float = 0.7) -> ChatOpenAI:
    """返回 LangChain ChatOpenAI（兼容 DeepSeek / 通义 / 智谱等 OpenAI 接口）。"""
    settings.validate()
    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        temperature=temperature,
        streaming=streaming,
        timeout=settings.llm_timeout,  # 单次请求超时（秒），防止网络抖动挂起
        max_retries=settings.llm_max_retries,  # 失败自动重试次数
    )
