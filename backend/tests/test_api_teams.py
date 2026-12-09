"""Teams, invites and the AccessPolicy through the API (contract §3.5-3.8), with IT-01."""

from collections.abc import Callable
from datetime import timedelta
from uuid import uuid4

import pytest
from api_helpers import Member, completion_form, goal_body, refresh, register
from conftest import FixedClock
from fastapi.testclient import TestClient


def owner_with_team(new_client: Callable[[], TestClient], name: str = "Alex") -> Member:
    owner = register(new_client(), name)
    answer = owner.post("/v1/teams", json={"name": "  Weekly Movers "})
    assert answer.status_code == 201
    assert answer.json()["name"] == "Weekly Movers"
    assert answer.json()["role"] == "OWNER"
    return refresh(owner)


def join(owner: Member, new_client: Callable[[], TestClient], name: str) -> Member:
    code = owner.post(f"/v1/teams/{owner.team_id}/invites").json()["code"]
    member = register(new_client(), name)
    answer = member.post(f"/v1/invites/{code}/redeem")
    assert answer.status_code == 200, answer.text
    return refresh(member)


def test_create_team_and_list_members_by_name(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    join(owner, new_client, "Sam")
    join(owner, new_client, "jo")

    answer = owner.get(f"/v1/teams/{owner.team_id}/members")
    assert answer.status_code == 200
    members = answer.json()["members"]
    assert [m["displayName"] for m in members] == ["Alex", "jo", "Sam"]  # by name, not ranked
    assert {m["role"] for m in members} == {"OWNER", "MEMBER"}


def test_team_name_rules(new_client: Callable[[], TestClient]) -> None:
    member = register(new_client())
    assert member.post("/v1/teams", json={"name": "   "}).json() == {
        "detail": "Give the team a name."
    }
    assert member.post("/v1/teams", json={"name": "x" * 81}).status_code == 422
    assert member.post("/v1/teams", json={"name": "x" * 80}).status_code == 201


def test_invite_link_rules(new_client: Callable[[], TestClient], clock: FixedClock) -> None:
    owner = owner_with_team(new_client)
    answer = owner.post(f"/v1/teams/{owner.team_id}/invites")
    assert answer.status_code == 201
    invite = answer.json()
    assert len(invite["code"]) == 22
    assert invite["url"] == f"/join/{invite['code']}"
    assert invite["expiresAt"] == "2026-12-14T10:00:00Z"  # 7 days (FU-06)

    sam = register(new_client(), "Sam")
    joined = sam.post(f"/v1/invites/{invite['code']}/redeem")
    assert joined.json() == {
        "result": "JOINED",
        "team": {"id": owner.team_id, "name": "Weekly Movers", "role": "MEMBER"},
    }
    # Already a member: 200, nothing changes.
    again = sam.post(f"/v1/invites/{invite['code']}/redeem")
    assert again.status_code == 200
    assert again.json()["result"] == "ALREADY_MEMBER"
    # The link works once.
    used = register(new_client(), "Jo").post(f"/v1/invites/{invite['code']}/redeem")
    assert used.status_code == 410
    assert used.json() == {"detail": "This invite has expired. Ask for a new link."}
    # Unknown code.
    unknown = register(new_client(), "Kit").post("/v1/invites/" + "x" * 22 + "/redeem")
    assert unknown.status_code == 410


def test_invite_expires_after_7_days(
    new_client: Callable[[], TestClient], clock: FixedClock
) -> None:
    owner = owner_with_team(new_client)
    code = owner.post(f"/v1/teams/{owner.team_id}/invites").json()["code"]
    late = register(new_client(), "Late")
    clock.advance(timedelta(days=7))
    assert late.post(f"/v1/invites/{code}/redeem").status_code == 410

    code = owner.post(f"/v1/teams/{owner.team_id}/invites").json()["code"]
    clock.advance(timedelta(days=7, seconds=-1))
    assert late.post(f"/v1/invites/{code}/redeem").status_code == 200


def test_only_the_owner_invites(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    sam = join(owner, new_client, "Sam")
    answer = sam.post(f"/v1/teams/{owner.team_id}/invites")
    assert answer.status_code == 403
    assert answer.json() == {"detail": "Only the team owner can invite people."}


def test_the_ninth_member_is_refused(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    for n in range(7):
        join(owner, new_client, f"Member{n}")
    code = owner.post(f"/v1/teams/{owner.team_id}/invites").json()["code"]
    ninth = register(new_client(), "Ninth").post(f"/v1/invites/{code}/redeem")
    assert ninth.status_code == 409
    assert ninth.json() == {"detail": "This team is full (8 members)."}


def test_me_lists_the_team_with_the_role(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    sam = join(owner, new_client, "Sam")
    assert sam.me["teams"] == [{"id": owner.team_id, "name": "Weekly Movers", "role": "MEMBER"}]


# ---------------------------------------------------------------------- IT-01
@pytest.fixture
def team_and_outsider(new_client: Callable[[], TestClient]) -> tuple[Member, Member, str]:
    """A team whose owner has a goal (with one occurrence completed), and an outsider."""
    owner = owner_with_team(new_client)
    goal = owner.post(f"/v1/teams/{owner.team_id}/goals", json=goal_body()).json()["goal"]
    timeline = owner.get(
        f"/v1/teams/{owner.team_id}/timeline", params={"from": "2026-12-07", "to": "2026-12-07"}
    ).json()
    occurrence_id = timeline["items"][0]["id"]
    assert timeline["items"][0]["goalId"] == goal["id"]
    done = owner.post(f"/v1/occurrences/{occurrence_id}/completion", data=completion_form())
    assert done.status_code == 201

    outsider = register(new_client(), "Outsider")
    outsider.post("/v1/teams", json={"name": "Another team"})
    return owner, refresh(outsider), occurrence_id


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("get", "/v1/teams/{team}/timeline?from=2026-12-07&to=2026-12-13", None),
        ("get", "/v1/teams/{team}/members", None),
        ("post", "/v1/teams/{team}/invites", None),
        ("post", "/v1/teams/{team}/goals", {"json": goal_body()}),
        ("get", "/v1/occurrences/{occurrence}", None),
        ("post", "/v1/occurrences/{occurrence}/completion", {"data": completion_form()}),
        (
            "post",
            "/v1/occurrences/{occurrence}/encouragements",
            {"json": {"kind": "REACTION", "emoji": "👏"}},
        ),
    ],
)
def test_it01_a_non_member_gets_403_everywhere(
    team_and_outsider: tuple[Member, Member, str],
    method: str,
    path: str,
    payload: dict | None,
) -> None:
    """IT-01 (NFR-04, OWASP broken access control): another team's data is never shown."""
    owner, outsider, occurrence_id = team_and_outsider
    url = path.format(team=owner.team_id, occurrence=occurrence_id)
    answer = getattr(outsider.client, method)(url, **(payload or {}))
    assert answer.status_code == 403, answer.text
    assert answer.json() == {"detail": "You are not a member of this team."}
    assert "Gym" not in answer.text


def test_it01_an_unknown_team_looks_the_same_as_someone_elses(
    new_client: Callable[[], TestClient],
) -> None:
    """403 for a team that does not exist too, so IDs cannot be probed."""
    member = register(new_client())
    answer = member.get(f"/v1/teams/{uuid4()}/members")
    assert answer.status_code == 403


def test_every_route_but_register_and_login_needs_a_session(
    new_client: Callable[[], TestClient],
) -> None:
    anonymous = new_client()
    team, occurrence = uuid4(), uuid4()
    for method, url in [
        ("get", "/v1/me"),
        ("post", "/v1/teams"),
        ("get", f"/v1/teams/{team}/members"),
        ("post", f"/v1/teams/{team}/invites"),
        ("post", "/v1/invites/abc/redeem"),
        ("get", f"/v1/teams/{team}/timeline?from=2026-12-07&to=2026-12-07"),
        ("post", f"/v1/teams/{team}/goals"),
        ("get", f"/v1/occurrences/{occurrence}"),
        ("post", f"/v1/occurrences/{occurrence}/completion"),
        ("post", f"/v1/occurrences/{occurrence}/encouragements"),
    ]:
        answer = getattr(anonymous, method)(url)
        # The session is checked before the body is read, so even an empty request gets 401.
        assert answer.status_code == 401, (method, url, answer.status_code)
