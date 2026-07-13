import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# backend/ 目录（config.py 位于 backend/app/config.py）
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    def __init__(self):
        self.llm_api_key = os.getenv("LLM_API_KEY", "")
        self.llm_base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
        self.llm_model = os.getenv("LLM_MODEL", "deepseek-chat")

        self.embedding_provider = os.getenv("EMBEDDING_PROVIDER", "api")  # local | api
        self.embedding_api_key = os.getenv("EMBEDDING_API_KEY", self.llm_api_key)
        self.embedding_base_url = os.getenv("EMBEDDING_BASE_URL", self.llm_base_url)
        self.embedding_model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

        self.chroma_persist_dir = os.getenv("CHROMA_PERSIST_DIR", str(BASE_DIR / "data" / "chroma"))
        self.raw_dir = os.getenv("RAW_DIR", str(BASE_DIR / "data" / "raw"))
        self.collection_name = os.getenv("COLLECTION_NAME", "personal_kb")
        self.top_k = int(os.getenv("TOP_K", "5"))

    def validate(self):
        if not self.llm_api_key:
            raise ValueError("LLM_API_KEY 未配置，请在 .env 中设置")
        if self.embedding_provider == "api" and not self.embedding_api_key:
            raise ValueError("EMBEDDING_PROVIDER=api 但未配置 EMBEDDING_API_KEY")


settings = Settings()
