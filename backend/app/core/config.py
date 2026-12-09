"""Application settings, loaded from environment variables or a .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Leadora API"
    database_url: str = "postgresql+psycopg2://leadora:leadora@localhost:5432/leadora"
    jwt_secret: str = "change-me-in-.env"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24  # FR-M01-03: 24 hours
    max_failed_logins: int = 5  # FR-M01-04
    lockout_minutes: int = 15
    cors_origins: list[str] = ["http://localhost:5173"]

    # LLM gateway (L2). Used from Sprint 2 onwards.
    ollama_base_url: str = "http://host.docker.internal:11434"
    model_extract: str = "qwen2.5:7b"
    model_write: str = "qwen2.5:7b"
    model_classify: str = "qwen2.5:3b"
    model_embed: str = "nomic-embed-text"


@lru_cache
def get_settings() -> Settings:
    return Settings()
