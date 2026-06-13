from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Job Application Agent"
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://jobagent:jobagent@localhost:5432/jobagent"
    sync_database_url: str = "postgresql+psycopg://jobagent:jobagent@localhost:5432/jobagent"
    redis_url: str = "redis://localhost:6379/0"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    storage_dir: Path = Path("storage")
    scraper_max_concurrency: int = Field(default=2, ge=1, le=2)
    scraper_min_delay_seconds: float = Field(default=10.0, ge=0)
    scraper_max_delay_seconds: float = Field(default=30.0, ge=0)
    log_level: str = "INFO"
    default_user_email: str = "owner@example.com"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    (settings.storage_dir / "resumes").mkdir(parents=True, exist_ok=True)
    (settings.storage_dir / "generated").mkdir(parents=True, exist_ok=True)
    (settings.storage_dir / "screenshots").mkdir(parents=True, exist_ok=True)
    return settings

