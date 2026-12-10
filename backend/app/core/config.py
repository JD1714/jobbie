"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the repository root .env file so commands work from either root or backend/
ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Strongly typed runtime configuration."""

    app_name: str = "Jobbie API"
    app_env: str = "development"
    app_debug: bool = True

    database_url: str = "postgresql+psycopg://jobbie:jobbie_dev_password@localhost:5432/jobbie"

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
