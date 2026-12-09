"""Accounts and sessions through the API (contract §3.1-3.4), with IT-03."""

from collections.abc import Callable
from datetime import timedelta
from uuid import uuid4

from api_helpers import PASSWORD, register
from conftest import FixedClock
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session


def test_register_logs_in_with_a_safe_cookie(new_client: Callable[[], TestClient]) -> None:
    client = new_client()
    answer = client.post(
        "/v1/auth/register",
        json={
            "email": "  Alex.Example@Example.COM ",
            "password": PASSWORD,
            "displayName": "  Alex  ",
            "timeZone": "Europe/Kyiv",
        },
    )
    assert answer.status_code == 201
    body = answer.json()
    assert body["email"] == "alex.example@example.com"  # stored in lower case
    assert body["displayName"] == "Alex"
    assert body["teams"] == []

    cookie = answer.headers["set-cookie"].lower()
    assert cookie.startswith("ym_session=")
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "max-age=2592000" in cookie  # 30 days
    assert client.get("/v1/me").json()["id"] == body["id"]


def test_it03_password_is_stored_only_as_an_argon2id_hash(
    new_client: Callable[[], TestClient], db: Session
) -> None:
    """IT-03 (NFR-04): the stored value starts with $argon2id$; the password is nowhere."""
    client = new_client()
    member = register(client, "Sam")
    stored = db.execute(
        text("SELECT password_hash FROM users WHERE id = :id"), {"id": member.id}
    ).scalar_one()
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored

    # Nor in any other text column of any table, and the session token is stored hashed.
    token = client.cookies.get("ym_session")
    assert token
    dump = db.execute(
        text(
            "SELECT string_agg(t::text, ' ') FROM (SELECT * FROM users) t "
            "UNION ALL SELECT string_agg(s::text, ' ') FROM (SELECT * FROM sessions) s"
        )
    ).scalars()
    everything = " ".join(row or "" for row in dump)
    assert PASSWORD not in everything
    assert token not in everything


def test_the_same_email_twice_is_409(new_client: Callable[[], TestClient]) -> None:
    body = {
        "email": f"jo.{uuid4().hex[:8]}@example.com",
        "password": PASSWORD,
        "displayName": "Jo",
        "timeZone": "Europe/London",
    }
    assert new_client().post("/v1/auth/register", json=body).status_code == 201
    again = new_client().post("/v1/auth/register", json={**body, "email": body["email"].upper()})
    assert again.status_code == 409
    assert again.json() == {"detail": "An account with this email already exists."}


def test_register_rules_answer_422_with_one_sentence(
    new_client: Callable[[], TestClient],
) -> None:
    client = new_client()
    good = {
        "email": "kit@example.com",
        "password": PASSWORD,
        "displayName": "Kit",
        "timeZone": "Europe/Kyiv",
    }
    cases = [
        ({"password": "x" * 9}, "A password has 10 to 128 characters."),
        ({"displayName": "K" * 41}, "A name can have at most 40 characters."),
        ({"email": "not-an-email"}, "Enter a valid email address."),
        ({"timeZone": "Mars/Olympus"}, "Unknown time zone: 'Mars/Olympus'."),
    ]
    for change, sentence in cases:
        answer = client.post("/v1/auth/register", json={**good, **change})
        assert answer.status_code == 422, change
        assert answer.json() == {"detail": sentence}

    missing = client.post("/v1/auth/register", json={"email": "kit@example.com"})
    assert missing.status_code == 422
    assert isinstance(missing.json()["detail"], str)  # one sentence, not FastAPI's list


def test_password_of_exactly_10_characters_is_accepted(
    new_client: Callable[[], TestClient],
) -> None:
    answer = new_client().post(
        "/v1/auth/register",
        json={
            "email": f"lee.{uuid4().hex[:8]}@example.com",
            "password": "x" * 10,
            "displayName": "Lee",
            "timeZone": "Europe/Kyiv",
        },
    )
    assert answer.status_code == 201


def test_login_does_not_reveal_who_has_an_account(new_client: Callable[[], TestClient]) -> None:
    member = register(new_client(), "Robin")
    email = member.me["email"]
    client = new_client()

    wrong_password = client.post("/v1/auth/login", json={"email": email, "password": "x" * 12})
    unknown_email = client.post(
        "/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    too_long = client.post("/v1/auth/login", json={"email": email, "password": "x" * 129})
    for answer in (wrong_password, unknown_email, too_long):
        assert answer.status_code == 401
        assert answer.json() == {"detail": "Email or password is incorrect."}

    ok = client.post("/v1/auth/login", json={"email": email.upper(), "password": PASSWORD})
    assert ok.status_code == 200
    assert ok.json()["id"] == member.id
    assert client.get("/v1/me").status_code == 200


def test_me_without_a_session_is_401(new_client: Callable[[], TestClient]) -> None:
    client = new_client()
    assert client.get("/v1/me").status_code == 401
    client.cookies.set("ym_session", "made-up-token")
    answer = client.get("/v1/me")
    assert answer.status_code == 401
    assert answer.json() == {"detail": "Please log in to continue."}


def test_logout_ends_the_session_on_the_server(new_client: Callable[[], TestClient]) -> None:
    client = new_client()
    register(client, "Ash")
    token = client.cookies.get("ym_session")
    assert token

    answer = client.post("/v1/auth/logout")
    assert answer.status_code == 204
    assert 'ym_session=""' in answer.headers["set-cookie"]

    # A copy of the old cookie (a shared phone) no longer works.
    copy = new_client()
    copy.cookies.set("ym_session", token)
    assert copy.get("/v1/me").status_code == 401
    # Logging out twice, or without a session, is harmless.
    assert new_client().post("/v1/auth/logout").status_code == 204


def test_a_session_expires_after_30_days(
    new_client: Callable[[], TestClient], clock: FixedClock
) -> None:
    client = new_client()
    register(client, "Max")
    clock.advance(timedelta(days=30, seconds=-1))
    assert client.get("/v1/me").status_code == 200
    clock.advance(timedelta(seconds=1))
    assert client.get("/v1/me").status_code == 401
