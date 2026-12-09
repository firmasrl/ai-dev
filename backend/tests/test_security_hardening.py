"""Fixes from the security review of 9 December 2026 (AI_LOG entry 6), one test each."""

from collections.abc import Callable

import pytest
from api_helpers import completion_form, goal_body, register
from fastapi.testclient import TestClient
from test_api_teams import join, owner_with_team

from app import main as app_main
from app.adapters.passwords import Argon2idHasher
from app.config import Settings
from app.main import MAX_BODY_BYTES, create_app
from app.seed import main as seed_main

WEEK = {"from": "2026-12-07", "to": "2026-12-13"}
LOCAL_DB = "postgresql+psycopg://u:p@127.0.0.1/db"


def test_a_body_over_the_limit_is_refused_before_anything_runs(
    new_client: Callable[[], TestClient],
) -> None:
    answer = new_client().post(
        "/v1/auth/login",
        content=b"x" * (MAX_BODY_BYTES + 1),
        headers={"Content-Type": "application/json"},
    )
    assert answer.status_code == 413


def test_a_form_with_too_many_fields_is_refused(new_client: Callable[[], TestClient]) -> None:
    alex = register(new_client())
    fields = {f"field{n}": "x" for n in range(11)}
    answer = alex.post(f"/v1/occurrences/{alex.id}/completion", data=fields)
    assert answer.status_code == 400


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_csrf_writes_from_other_sites_are_refused(
    new_client: Callable[[], TestClient], site: str
) -> None:
    alex = register(new_client())
    answer = alex.post("/v1/teams", json={"name": "Not mine"}, headers={"Sec-Fetch-Site": site})
    assert answer.status_code == 403
    assert answer.json() == {"detail": "This request must come from the YourMove app itself."}
    assert alex.get("/v1/me").json()["teams"] == []


def test_csrf_check_lets_the_app_and_plain_reads_through(
    new_client: Callable[[], TestClient],
) -> None:
    alex = register(new_client())
    own = alex.post("/v1/teams", json={"name": "Mine"}, headers={"Sec-Fetch-Site": "same-origin"})
    assert own.status_code == 201
    read = alex.get("/v1/me", headers={"Sec-Fetch-Site": "cross-site"})  # a link from elsewhere
    assert read.status_code == 200


def test_api_docs_only_on_a_developers_pc(monkeypatch: pytest.MonkeyPatch) -> None:
    production = Settings(database_url=LOCAL_DB, app_env="production", secret_key="k" * 32)
    monkeypatch.setattr(app_main, "get_settings", lambda: production)
    with TestClient(create_app()) as client:
        assert client.get("/v1/docs").status_code == 404
        assert client.get("/v1/openapi.json").status_code == 404

    local = Settings(database_url=LOCAL_DB, app_env="development")
    monkeypatch.setattr(app_main, "get_settings", lambda: local)
    with TestClient(create_app()) as client:
        assert client.get("/v1/docs").status_code == 200


def test_without_app_env_the_app_counts_as_a_real_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    settings = Settings(_env_file=None, database_url=LOCAL_DB)  # type: ignore[call-arg]
    assert settings.app_env == "production"
    assert not settings.is_local


def test_the_seed_never_writes_to_a_database_elsewhere() -> None:
    remote = Settings(
        database_url="postgresql+psycopg://u:p@db.example.com/yourmove", app_env="development"
    )
    with pytest.raises(SystemExit, match="only writes to a database on this computer"):
        seed_main(remote)


def test_an_unknown_account_is_checked_like_a_real_one() -> None:
    hasher = Argon2idHasher()
    stored = hasher.hash("correct horse battery")
    assert hasher.verify(stored, "correct horse battery")
    assert not hasher.verify(stored, "wrong horse battery")
    assert not hasher.verify(None, "correct horse battery")  # no account: always False
    assert not hasher.verify("", "anything")  # a broken hash is not a match


def test_fr09_hidden_titles_do_not_decide_the_order(new_client: Callable[[], TestClient]) -> None:
    alex = owner_with_team(new_client)
    sam = join(alex, new_client, "Sam")
    goals = f"/v1/teams/{alex.team_id}/goals"
    # "Aaa" would come first by title, so its place would give its first letter away.
    sam.post(goals, json=goal_body(title="Aaa private", visibility="PRIVATE"))
    sam.post(goals, json=goal_body(title="Zumba"))

    def monday_titles(viewer: TestClient) -> list[str | None]:
        items = viewer.get(f"/v1/teams/{alex.team_id}/timeline", params=WEEK).json()["items"]
        return [i["title"] for i in items if i["scheduledDate"] == "2026-12-07"]

    assert monday_titles(alex.client) == ["Zumba", None]  # hidden ones last, whatever the title
    assert monday_titles(sam.client) == ["Aaa private", "Zumba"]  # the owner sees them in order


def test_a_null_character_is_a_422_not_a_crash(new_client: Callable[[], TestClient]) -> None:
    alex = owner_with_team(new_client)
    goal = alex.post(f"/v1/teams/{alex.team_id}/goals", json=goal_body(title="Gym\x00"))
    assert goal.status_code == 422
    assert goal.json() == {"detail": "title: Text cannot contain a null character."}

    alex.post(f"/v1/teams/{alex.team_id}/goals", json=goal_body())
    items = alex.get(f"/v1/teams/{alex.team_id}/timeline", params=WEEK).json()["items"]
    done = alex.post(
        f"/v1/occurrences/{items[0]['id']}/completion",
        data=completion_form(note="Leg day\x00 done"),
    )
    assert done.status_code == 422
    assert done.json() == {"detail": "Text cannot contain a null character."}

    assert alex.post("/v1/invites/abc%00def/redeem").status_code == 410
