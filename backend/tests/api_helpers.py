"""Small helpers for the API tests: made-up members (example.com) and common requests."""

from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from httpx2 import Response

PASSWORD = "correct horse battery"  # test-only, at least 10 characters


@dataclass
class Member:
    """One logged-in member: their own TestClient keeps their own session cookie."""

    client: TestClient
    me: dict[str, Any]

    @property
    def id(self) -> str:
        return self.me["id"]

    @property
    def team_id(self) -> str:
        return self.me["teams"][0]["id"]

    def get(self, path: str, **kwargs: Any) -> Response:
        return self.client.get(path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Response:
        return self.client.post(path, **kwargs)


def register(client: TestClient, name: str = "Alex", time_zone: str = "Europe/Kyiv") -> Member:
    answer = client.post(
        "/v1/auth/register",
        json={
            "email": f"{name.lower()}.{uuid4().hex[:8]}@example.com",
            "password": PASSWORD,
            "displayName": name,
            "timeZone": time_zone,
        },
    )
    assert answer.status_code == 201, answer.text
    return Member(client, answer.json())


def refresh(member: Member) -> Member:
    member.me = member.get("/v1/me").json()
    return member


def goal_body(**changes: Any) -> dict[str, Any]:
    body = {
        "title": "Gym",
        "category": "FITNESS",
        "startDate": "2026-12-07",
        "dueDate": "2026-12-13",
        "frequency": "DAILY",
        "timesPerWeek": None,
        "weekdays": None,
        "visibility": "TEAM",
    }
    body.update(changes)
    return body


def completion_form(**changes: Any) -> dict[str, str]:
    form = {
        "clientRequestId": str(uuid4()),
        "proofLevel": "NOTE_OR_PHOTO",
        "completedAt": "2026-12-07T09:30:00Z",
        "note": "Leg day done",
    }
    form.update(changes)
    return {k: v for k, v in form.items() if v is not None}


# The smallest valid PNG (1 x 1 pixel), so photo tests need no image files.
TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)
