"""Settings read from environment variables or the project's `.env` file.

`.env` sits in the repository root (next to docker-compose.yml) and is never
committed; `.env.example` lists the names. Real environment variables win
over values in the file, which is how CI passes its own DATABASE_URL.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# app/config.py -> app -> backend -> repository root
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    # Required, no default: a password must never be written into the code.
    database_url: str


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
