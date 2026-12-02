"""Settings come from the environment; the code holds no database password."""

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_database_url_is_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pw@localhost:5432/test")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.database_url == "postgresql+psycopg://user:pw@localhost:5432/test"


def test_missing_database_url_is_an_error_not_a_built_in_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Guards the "no secrets in code" rule: if someone adds a default URL with a
    # password to Settings, this test fails.
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)  # type: ignore[call-arg]
