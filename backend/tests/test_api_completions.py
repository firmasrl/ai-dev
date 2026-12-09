"""Completing with proof, proof links and encouragement through the API (contract §3.12-3.13).

Includes IT-02 (a repeated request gives one record) and IT-04 (the proof link works at
9 min 59 s and fails at 10 min 1 s).
"""

from collections.abc import Callable
from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from api_helpers import TINY_PNG, Member, completion_form, goal_body
from conftest import FixedClock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import text
from sqlalchemy.orm import Session
from test_api_teams import join, owner_with_team

from app.api.deps import get_file_store


@pytest.fixture
def pair(new_client: Callable[[], TestClient]) -> tuple[Member, Member, str]:
    """Alex (owner) with a one-day goal on Monday 7 December, and teammate Sam."""
    alex = owner_with_team(new_client)
    sam = join(alex, new_client, "Sam")
    alex.post(f"/v1/teams/{alex.team_id}/goals", json=goal_body(dueDate="2026-12-07"))
    items = alex.get(
        f"/v1/teams/{alex.team_id}/timeline", params={"from": "2026-12-07", "to": "2026-12-07"}
    ).json()["items"]
    return alex, sam, items[0]["id"]


def complete(member: Member, occurrence_id: str, **form: str | None) -> Response:
    return member.post(f"/v1/occurrences/{occurrence_id}/completion", data=completion_form(**form))


def test_complete_with_a_note(pair: tuple[Member, Member, str]) -> None:
    alex, _, occurrence_id = pair
    answer = complete(alex, occurrence_id)
    assert answer.status_code == 201
    body = answer.json()
    completion = body["completion"]
    assert completion["occurrenceId"] == occurrence_id
    assert completion["proofLevel"] == "NOTE_OR_PHOTO"
    assert completion["note"] == "Leg day done"
    assert completion["photo"] is None
    assert completion["completedAt"] == "2026-12-07T09:30:00Z"  # the phone's time counts
    assert completion["receivedAt"] == "2026-12-07T10:00:00Z"
    assert completion["wasOffline"] is True  # arrived 30 minutes later
    assert body["occurrence"]["status"] == "COMPLETED"
    assert body["occurrence"]["proofLevel"] == "NOTE_OR_PHOTO"


def test_it02_the_same_request_twice_gives_one_record(
    pair: tuple[Member, Member, str], db: Session
) -> None:
    """IT-02 (NFR-05) through the API: a retry gets the first answer, with 200."""
    alex, _, occurrence_id = pair
    form = completion_form()
    first = alex.post(f"/v1/occurrences/{occurrence_id}/completion", data=form)
    again = alex.post(f"/v1/occurrences/{occurrence_id}/completion", data=form)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["completion"]["id"] == first.json()["completion"]["id"]
    count = db.execute(
        text("SELECT count(*) FROM completions WHERE occurrence_id = :id"), {"id": occurrence_id}
    ).scalar_one()
    assert count == 1


def test_a_second_completion_is_409(pair: tuple[Member, Member, str]) -> None:
    alex, _, occurrence_id = pair
    assert complete(alex, occurrence_id).status_code == 201
    second = complete(alex, occurrence_id)  # a new clientRequestId
    assert second.status_code == 409
    assert second.json() == {"detail": "This goal is already completed."}


def test_only_the_planned_member_completes(pair: tuple[Member, Member, str]) -> None:
    _, sam, occurrence_id = pair
    answer = complete(sam, occurrence_id)
    assert answer.status_code == 403
    assert answer.json() == {"detail": "Only the member this goal is planned for can complete it."}


@pytest.mark.parametrize(
    ("form", "sentence"),
    [
        ({"note": None}, "Add a note or a photo as proof."),
        ({"proofLevel": "PHOTO"}, "This level needs a photo."),
        ({"proofLevel": "STAMPED_PHOTO"}, "This level needs a photo taken in the app."),
        ({"note": "x" * 501}, "A note can have at most 500 characters."),
        (
            {"completedAt": "2026-12-07T10:05:01Z"},
            "The phone's clock is ahead of the server. Check the phone's time.",
        ),
        ({"completedAt": "2026-12-06T21:00:00Z"}, "This goal is not due yet."),  # Sun in Kyiv
    ],
)
def test_completion_rules_answer_422(
    pair: tuple[Member, Member, str], form: dict[str, str | None], sentence: str
) -> None:
    alex, _, occurrence_id = pair
    answer = complete(alex, occurrence_id, **form)
    assert answer.status_code == 422
    assert answer.json() == {"detail": sentence}


def test_a_time_without_a_zone_is_refused(pair: tuple[Member, Member, str]) -> None:
    alex, _, occurrence_id = pair
    answer = complete(alex, occurrence_id, completedAt="2026-12-07T09:30:00")
    assert answer.status_code == 422
    assert answer.json()["detail"].startswith("completedAt: Input should have timezone info")


def test_after_the_day_has_ended_it_cannot_be_completed(
    pair: tuple[Member, Member, str], clock: FixedClock
) -> None:
    alex, _, occurrence_id = pair
    clock.advance(timedelta(hours=14))  # Tuesday 02:00 in Kyiv
    answer = complete(alex, occurrence_id, completedAt="2026-12-07T23:59:00Z")
    assert answer.status_code == 422
    assert answer.json() == {"detail": "This day has ended. Plan a comeback instead."}


def test_photo_proof_and_its_10_minute_link(
    pair: tuple[Member, Member, str], clock: FixedClock
) -> None:
    """IT-04 (NFR-04): the link works at 9 min 59 s and fails at 10 min 1 s."""
    alex, sam, occurrence_id = pair
    answer = alex.post(
        f"/v1/occurrences/{occurrence_id}/completion",
        data=completion_form(
            proofLevel="STAMPED_PHOTO",
            note=None,
            photoCapturedInApp="true",
            photoCapturedAt="2026-12-07T09:29:00Z",
        ),
        files={"photo": ("anything.txt", TINY_PNG, "text/plain")},  # the bytes decide
    )
    assert answer.status_code == 201, answer.text
    photo = answer.json()["completion"]["photo"]
    assert photo["capturedInApp"] is True
    assert photo["capturedAt"] == "2026-12-07T09:29:00Z"
    assert photo["expiresAt"] == "2026-12-07T10:10:00Z"
    assert photo["url"].startswith("/v1/files/")
    assert photo["url"].split("?")[0].endswith(".png")

    # A teammate opens the goal and gets a fresh link.
    clock.advance(timedelta(minutes=1))
    url = sam.get(f"/v1/occurrences/{occurrence_id}").json()["completion"]["photo"]["url"]
    clock.advance(timedelta(minutes=9, seconds=59))
    image = sam.get(url)
    assert image.status_code == 200
    assert image.content == TINY_PNG
    assert image.headers["content-type"] == "image/png"
    assert image.headers["cache-control"] == "private, max-age=600"
    assert image.headers["x-content-type-options"] == "nosniff"

    clock.advance(timedelta(seconds=2))  # 10 min 1 s
    expired = sam.get(url)
    assert expired.status_code == 403
    assert expired.json() == {"detail": "This link has expired. Open the goal again."}


def test_a_changed_link_does_not_work(pair: tuple[Member, Member, str]) -> None:
    alex, _, occurrence_id = pair
    alex.post(
        f"/v1/occurrences/{occurrence_id}/completion",
        data=completion_form(proofLevel="PHOTO"),
        files={"photo": ("p.png", TINY_PNG, "image/png")},
    )
    url = alex.get(f"/v1/occurrences/{occurrence_id}").json()["completion"]["photo"]["url"]
    parts = urlsplit(url)
    longer = parts.query.replace("expires=", "expires=9")  # try to extend the link
    assert alex.get(f"{parts.path}?{longer}").status_code == 403
    other_file = parts.path.replace(parts.path[10:14], "0000")
    assert alex.get(f"{other_file}?{parts.query}").status_code == 403
    assert alex.get("/v1/files/..%2F..%2F.env?expires=1&sig=x").status_code in {403, 404}


def test_only_real_images_are_accepted(pair: tuple[Member, Member, str]) -> None:
    alex, _, occurrence_id = pair
    answer = alex.post(
        f"/v1/occurrences/{occurrence_id}/completion",
        data=completion_form(proofLevel="PHOTO"),
        files={"photo": ("evil.png", b"<script>alert(1)</script>", "image/png")},
    )
    assert answer.status_code == 422
    assert answer.json() == {"detail": "A photo must be a JPEG, PNG or WebP image."}


def test_a_refused_completion_leaves_no_file(
    pair: tuple[Member, Member, str], api_app: FastAPI
) -> None:
    _, sam, occurrence_id = pair
    store = api_app.dependency_overrides[get_file_store]()
    answer = sam.post(
        f"/v1/occurrences/{occurrence_id}/completion",
        data=completion_form(proofLevel="PHOTO"),
        files={"photo": ("p.png", TINY_PNG, "image/png")},
    )
    assert answer.status_code == 403
    assert not store.root.exists() or not any(store.root.iterdir())


# ---------------------------------------------------------------------- encouragement
def test_teammates_encourage_a_completed_goal(
    pair: tuple[Member, Member, str], clock: FixedClock
) -> None:
    alex, sam, occurrence_id = pair
    url = f"/v1/occurrences/{occurrence_id}/encouragements"

    early = sam.post(url, json={"kind": "REACTION", "emoji": "👏"})
    assert early.status_code == 422
    assert early.json() == {"detail": "You can encourage a goal once it is completed."}

    complete(alex, occurrence_id)
    reaction = sam.post(url, json={"kind": "REACTION", "emoji": "👏"})
    assert reaction.status_code == 201
    assert reaction.json() | {"id": None} == {
        "id": None,
        "occurrenceId": occurrence_id,
        "author": {"id": sam.id, "displayName": "Sam"},
        "kind": "REACTION",
        "text": None,
        "emoji": "👏",
        "createdAt": "2026-12-07T10:00:00Z",
    }
    # A moment later, as in real use. With the clock frozen, both would share one time
    # and their order would depend on random IDs (this test failed now and then).
    clock.advance(timedelta(seconds=5))
    message = sam.post(url, json={"kind": "TEXT", "text": "  Nice one, Alex!  "})
    assert message.status_code == 201
    assert message.json()["text"] == "Nice one, Alex!"

    detail = alex.get(f"/v1/occurrences/{occurrence_id}").json()
    assert [(e["kind"], e["emoji"] or e["text"]) for e in detail["encouragements"]] == [
        ("REACTION", "👏"),
        ("TEXT", "Nice one, Alex!"),
    ]


@pytest.mark.parametrize(
    ("body", "sentence"),
    [
        ({"kind": "TEXT", "text": "   "}, "Write a message first."),
        ({"kind": "TEXT", "text": "x" * 281}, "A message can have at most 280 characters."),
        ({"kind": "REACTION", "emoji": "💩"}, "Choose one of the four reactions."),
        ({"kind": "VOICE"}, "Voice notes are not available yet."),
    ],
)
def test_encouragement_rules(
    pair: tuple[Member, Member, str], body: dict[str, str], sentence: str
) -> None:
    alex, sam, occurrence_id = pair
    complete(alex, occurrence_id)
    answer = sam.post(f"/v1/occurrences/{occurrence_id}/encouragements", json=body)
    assert answer.status_code == 422
    assert answer.json() == {"detail": sentence}


def test_a_message_of_exactly_280_characters_is_accepted(
    pair: tuple[Member, Member, str],
) -> None:
    alex, sam, occurrence_id = pair
    complete(alex, occurrence_id)
    answer = sam.post(
        f"/v1/occurrences/{occurrence_id}/encouragements", json={"kind": "TEXT", "text": "x" * 280}
    )
    assert answer.status_code == 201


def test_no_encouraging_your_own_goal(pair: tuple[Member, Member, str]) -> None:
    alex, _, occurrence_id = pair
    complete(alex, occurrence_id)
    answer = alex.post(
        f"/v1/occurrences/{occurrence_id}/encouragements", json={"kind": "REACTION", "emoji": "🔥"}
    )
    assert answer.status_code == 403
    assert answer.json() == {"detail": "Encouragement is for teammates' goals."}
