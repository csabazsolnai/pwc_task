"""Runtime settings, read from environment variables or a .env file."""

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
