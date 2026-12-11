"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repository root so commands work from either repo root or backend/
REPO_ROOT = Path(__file__).resolve().parents[3]
ROOT_ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    """Strongly typed runtime configuration."""

    app_name: str = "Jobbie API"
    app_env: str = "development"
    app_debug: bool = True

    database_url: str = "postgresql+psycopg://jobbie:jobbie_dev_password@localhost:5432/jobbie"

    # Data paths
    data_dir: Path = REPO_ROOT / "data"

    # Optional external job API credentials (JSearch via RapidAPI)
    jsearch_api_key: str | None = None
    jsearch_api_host: str = "jsearch.p.rapidapi.com"

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
