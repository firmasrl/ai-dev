import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.adapters.db import make_engine
from app.adapters.files import LocalFileStore
from app.adapters.sql_repositories import SqlUserRepository
from app.api.deps import get_clock, get_db, get_file_store
from app.config import get_settings
from app.domain.notifications import NotificationPreferences
from app.domain.users import User
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]


class FixedClock:
    """A Clock (app.ports.clock) that stands still until a test moves it."""

    def __init__(self, start: datetime) -> None:
        self._now = start.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> datetime:
        self._now += delta
        return self._now


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def clock() -> FixedClock:
    """Monday 7 December 2026, 10:00 UTC."""
    return FixedClock(datetime(2026, 12, 7, 10, 0, tzinfo=UTC))


# ---------------------------------------------------------------------- database
@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    """The PostgreSQL database from DATABASE_URL, migrated to the latest revision.

    On a PC without a database the integration tests are skipped. In CI (where
    GitHub sets CI=true) a missing database is a failure instead, so the
    integration tests can never be skipped there without anyone noticing.
    """
    try:
        engine = make_engine(get_settings().database_url)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except (ValidationError, OperationalError) as error:
        if os.environ.get("CI"):
            pytest.fail(f"CI needs its PostgreSQL service: {error}")
        pytest.skip("No PostgreSQL database reachable (README: 'Run the back end').")

    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["configure_logger"] = False  # keep pytest's logging set-up
    command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db(db_engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after the test, so tests never see each other.

    `create_savepoint` turns the session's own commits and savepoints into
    SAVEPOINTs inside one outer transaction that is always rolled back.
    """
    with db_engine.connect() as connection:
        outer = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


@pytest.fixture
def add_user(db: Session) -> Callable[..., User]:
    """Store a made-up member (fictional name, example.com address) and return it."""

    def _add(name: str = "Alex", time_zone: str = "Europe/Kyiv") -> User:
        user = User(
            email=f"{name.lower()}.{uuid4().hex[:8]}@example.com",
            display_name=name,
            time_zone=time_zone,
            password_hash="$argon2id$v=19$test-only",
        )
        SqlUserRepository(db).add(user, NotificationPreferences(time_zone=time_zone))
        return user

    return _add


# ---------------------------------------------------------------------- API
@pytest.fixture
def api_app(db: Session, clock: FixedClock, tmp_path: Path) -> FastAPI:
    """The real app, on the rolled-back test session, the fixed clock and a temporary
    proof folder. Each TestClient made from it keeps its own session cookie."""
    app = create_app()
    files = LocalFileStore(tmp_path / "proofs", b"test-only-signing-key")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_clock] = lambda: clock
    app.dependency_overrides[get_file_store] = lambda: files
    return app


@pytest.fixture
def new_client(api_app: FastAPI) -> Iterator[Callable[[], TestClient]]:
    """Make a fresh "browser": one per member, as in ST-01's two browsers."""
    clients: list[TestClient] = []

    def _new() -> TestClient:
        client = TestClient(api_app)
        clients.append(client)
        return client

    yield _new
    for client in clients:
        client.close()
