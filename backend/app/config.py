"""Application configuration managed by Pydantic Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Conversational Analyst API"
    app_env: str = "development"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # MySQL Read-Only Runtime Connection
    mysql_host: str = "127.0.0.1"
    mysql_port: int = Field(default=3306, ge=1, le=65535)
    mysql_database: str = "conversational_analyst"
    mysql_user: str = "analyst_readonly"
    mysql_password: str = "AnalystReadOnly_2026!"

    # Admin Credentials (used strictly by seed_runner CLI)
    mysql_admin_user: str = "root"
    mysql_admin_password: str = ""

    # Guardrail Limits
    db_max_rows: int = Field(default=100, ge=1, le=1000)
    db_query_timeout_ms: int = Field(default=5000, ge=500, le=30000)
    db_pool_size: int = Field(default=10, ge=1, le=32)
    mask_pii_fields: bool = True
    max_question_length: int = Field(default=500, ge=20, le=2000)

    # Heavy Traffic, Multi-Threading, Celery & Idempotency
    execution_mode: Literal["threaded", "celery"] = "threaded"
    worker_threads: int = Field(default=8, ge=1, le=64)
    celery_broker_url: str = "redis://127.0.0.1:6379/0"
    celery_result_backend: str = "redis://127.0.0.1:6379/1"
    celery_task_wait_timeout_s: float = Field(default=15.0, ge=1.0, le=120.0)
    idempotency_ttl_seconds: int = Field(default=300, ge=10, le=86400)
    redis_url: str = ""

    # Optional LLM settings
    llm_provider: Literal["none", "openai", "gemini"] = "none"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    @field_validator("cors_origins")
    @classmethod
    def _strip_cors(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
