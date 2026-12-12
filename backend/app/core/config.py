"""Application settings, loaded from environment variables or a .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Leadora API"
    database_url: str = "postgresql+psycopg2://leadora:leadora@localhost:5432/leadora"
    jwt_secret: str = "change-me-in-.env"  # replaced by get_settings() when left as is
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24  # FR-M01-03: 24 hours
    max_failed_logins: int = 5  # FR-M01-04
    lockout_minutes: int = 15
    cors_origins: list[str] = ["http://localhost:5173"]

    public_base_url: str = "http://localhost:8000"  # used in unsubscribe links
    frontend_base_url: str = "http://localhost:5173"  # used in password-reset and invite links
    reset_minutes: int = 30  # FR-M01-06
    invite_days: int = 7  # FR-M01-05
    run_scheduler: bool = True
    send_gap_seconds: int = 60  # FR-M08-03
    followup_days: int = 4  # FR-M09-04
    max_followups: int = 2

    # LLM gateway (L2). Used from Sprint 2 onwards.
    ollama_base_url: str = "http://host.docker.internal:11434"
    model_extract: str = "qwen2.5:7b"
    model_write: str = "qwen2.5:7b"
    model_classify: str = "qwen2.5:3b"
    model_embed: str = "nomic-embed-text"
    semantic_scoring: bool = True  # FR-M06-03: FitScore = 0.6 rule + 0.4 semantic when embeddings are available
    llm_num_ctx: int = 8192  # tokens the model reads at once
    # Layers to put on the GPU. Empty = Ollama decides. On a 4 GB card the 7B model can crash when Ollama puts all
    # of it on the GPU (lab PC, Dec 10); LLM_NUM_GPU=20 keeps part of it on the CPU.
    llm_num_gpu: int | None = None
    llm_timeout_s: int = 300


DEFAULT_JWT_SECRET = "change-me-in-.env"


def _own_secret() -> str:
    """Never sign tokens with the public default secret: anyone reading GitHub could forge a login.
    Without JWT_SECRET in .env, a random secret is made once and kept in backend/.jwt_secret (git-ignored)."""
    import secrets
    from pathlib import Path
    f = Path(__file__).resolve().parents[2] / ".jwt_secret"
    if f.exists() and len(f.read_text().strip()) >= 32:
        return f.read_text().strip()
    value = secrets.token_urlsafe(48)
    f.write_text(value)
    return value


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.jwt_secret == DEFAULT_JWT_SECRET:
        s.jwt_secret = _own_secret()
    return s
