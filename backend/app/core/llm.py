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
    )
