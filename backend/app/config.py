"""应用全局配置——从 .env 读取所有运行参数。

必须配置项：
  LLM_API_KEY         大模型 API Key
  EMBED_DIM           向量维度（必须与 EMBEDDING_MODEL 一致）

可选覆盖：
  所有参数均有合理的默认值，可通过 .env 覆盖。
  完整配置清单参见 backend/.env.example。
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 自动加载项目根目录下的 .env 文件
load_dotenv()

# backend/ 目录（config.py 位于 backend/app/config.py）
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    """统一管理所有配置项，通过环境变量注入。

    设计原则：
    - 所有配置项均有默认值，开箱可跑（除必须的 API Key）
    - 敏感信息（Key/Password）仅从环境变量读取，不硬编码
    - 兼容 OpenAI 兼容接口体系（DeepSeek / 通义千问 / 智谱 GLM 等）
    """
    def __init__(self):
        self.llm_api_key = os.getenv("LLM_API_KEY", "")
        self.llm_base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
        self.llm_model = os.getenv("LLM_MODEL", "deepseek-chat")

        self.embedding_provider = os.getenv("EMBEDDING_PROVIDER", "api")  # local | api
        self.embedding_api_key = os.getenv("EMBEDDING_API_KEY", self.llm_api_key)
        self.embedding_base_url = os.getenv("EMBEDDING_BASE_URL", self.llm_base_url)
        self.embedding_model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

        self.raw_dir = os.getenv("RAW_DIR", str(BASE_DIR / "data" / "raw"))
        self.collection_name = os.getenv("COLLECTION_NAME", "personal_kb")
        self.top_k = int(os.getenv("TOP_K", "5"))

        # ===== RAG 检索质量参数 =====
        # 相似度阈值：低于此分数的结果会被过滤掉（cosine distance → score = 1 - distance）
        self.similarity_threshold = float(os.getenv("SIMILARITY_THRESHOLD", "0.3"))
        # 混合检索：向量 + 全文（PostgreSQL FTS），用 RRF 融合
        self.enable_hybrid_search = os.getenv("ENABLE_HYBRID_SEARCH", "true").lower() == "true"
        # RRF 参数：k 越大，排名差异对最终分数影响越平滑
        self.rrf_k = int(os.getenv("RRF_K", "60"))
        # 混合检索时各路的候选数量（取 Top-N 做融合）
        self.hybrid_candidate_k = int(os.getenv("HYBRID_CANDIDATE_K", "20"))

        # 向量维度：必须与 EMBEDDING_MODEL 匹配！
        #   text-embedding-3-small = 1536
        #   text-embedding-3-large = 3072
        #   BAAI/bge-m3            = 1024
        #   BAAI/bge-base-zh-v1.5  = 768
        # 修改 EMBEDDING_MODEL 后务必同步修改 EMBED_DIM（且需清空 embeddings 表）。
        self.embed_dim = int(os.getenv("EMBED_DIM", "1536"))

        # ===== PostgreSQL + pgvector 配置（向量与业务数据共用同一库）=====
        self.pg_host = os.getenv("POSTGRES_HOST", "postgres")
        self.pg_port = int(os.getenv("POSTGRES_PORT", "5432"))
        self.pg_user = os.getenv("POSTGRES_USER", "job_agent")
        self.pg_password = os.getenv("POSTGRES_PASSWORD", "job_agent123")
        self.pg_database = os.getenv("POSTGRES_DB", "job_agent")
        # 若直接给定完整连接串则优先使用（覆盖上面的分项配置）
        self._database_url = os.getenv("DATABASE_URL")

        # CORS 允许的前端来源（逗号分隔；默认仅允许本地开发端口）
        self.cors_origins = [
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
            if o.strip()
        ]

    @property
    def database_url(self) -> str:
        if self._database_url:
            return self._database_url
        return (
            f"postgresql+psycopg2://{self.pg_user}:{self.pg_password}"
            f"@{self.pg_host}:{self.pg_port}/{self.pg_database}"
        )

    def validate(self):
        if not self.llm_api_key:
            raise ValueError("LLM_API_KEY 未配置，请在 .env 中设置")
        if self.embedding_provider == "api" and not self.embedding_api_key:
            raise ValueError("EMBEDDING_PROVIDER=api 但未配置 EMBEDDING_API_KEY")


settings = Settings()
