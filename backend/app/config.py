"""Settings read from environment variables or the project's `.env` file.

`.env` sits in the repository root (next to docker-compose.yml) and is never
committed; `.env.example` lists the names. Real environment variables win
over values in the file, which is how CI passes its own DATABASE_URL.
"""

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# app/config.py -> app -> backend -> repository root
REPO_ROOT = Path(__file__).resolve().parents[2]
_PROCESS_KEY = secrets.token_bytes(32)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Safe by default: anything but "development" or "test" is treated as a real server
    # (Secure cookie, SECRET_KEY required, no API docs, no demo seed). `.env.example`
    # sets "development" for a developer's PC, and CI sets "test".
    app_env: str = "production"
    # Required, no default: a password must never be written into the code.
    database_url: str
    # Signs the 10-minute proof links (IT-04). Optional in development: without it each
    # run of the server makes a random one, so old links simply stop working on restart.
    # Required in production (see `signing_key`).
    secret_key: str | None = None
    # Proof photos are kept here, outside the web app (never served as static files).
    proof_dir: Path = REPO_ROOT / "var" / "proofs"

    @property
    def is_local(self) -> bool:
        return self.app_env in {"development", "test"}

    @property
    def signing_key(self) -> bytes:
        if self.secret_key:
            return self.secret_key.encode()
        if not self.is_local:
            raise RuntimeError("Set SECRET_KEY outside local development.")
        return _PROCESS_KEY


@lru_cache
def get_settings() -> Settings:
    return Settings()  # database_url and the rest come from the environment
