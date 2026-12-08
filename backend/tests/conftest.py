from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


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
