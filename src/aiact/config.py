"""Runtime settings, read from environment variables or a .env file."""

from datetime import date
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_base_url: str = "http://localhost:8000/v1"
    llm_served_name: str = "qwen3.5-9b"
    llm_api_key: str = "not-needed"  # vLLM does not check it
    llm_temperature: float = 0.0
    llm_seed: int = 0
    llm_timeout_s: float = 120.0

    database_url: str = "postgresql://aiact:aiact@localhost:5433/aiact"

    embedding_model: str = "BAAI/bge-m3"
    embedding_revision: str = "5617a9f61b028005a4858fdac845db406aefb181"
    embedding_dim: int = 1024
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    reranker_revision: str = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
    device: str = "cpu"  # embedder and reranker; the GPU is left to vLLM

    index_questions: bool = True  # index generated questions with each chunk (doc2query)

    retrieval_k: int = 5  # chunks per search query
    retrieval_candidates: int = 20  # per method, before fusion
    retrieval_rerank: bool = False  # +0.02 recall at ~7 s per query on CPU (docs/decisions.md)

    today: date | None = None  # fixed "today" for reproducible evaluation; None = real date

    rag_max_attempts: int = 2  # searches per piece of information (first try + 1 rewrite)
    rag_grader: str = "llm"  # "llm" (grade results, drop irrelevant ones) or "none"
    # LLM review in `verify` (code checks always run). Off: on the dev set it rejected 13 of
    # 14 answers, added 43% latency and did not improve quality (docs/decisions.md).
    verify_llm: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()


def today() -> date:
    return get_settings().today or date.today()
