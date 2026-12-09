"""Goals, the timeline, privacy and goal detail through the API (contract §3.9-3.11)."""

from collections.abc import Callable
from datetime import timedelta

from api_helpers import Member, completion_form, goal_body, refresh, register
from conftest import FixedClock
from fastapi.testclient import TestClient
from test_api_teams import join, owner_with_team

WEEK = {"from": "2026-12-07", "to": "2026-12-13"}


def timeline(member: Member, **params: str) -> dict:
    answer = member.get(f"/v1/teams/{member.team_id}/timeline", params=params or WEEK)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_create_a_daily_goal(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    answer = owner.post(f"/v1/teams/{owner.team_id}/goals", json=goal_body())
    assert answer.status_code == 201
    body = answer.json()
    assert body["occurrenceCount"] == 7
    assert body["goal"] | {"id": None} == {
        "id": None,
        "title": "Gym",
        "category": "FITNESS",
        "visibility": "TEAM",
        "frequency": "DAILY",
        "timesPerWeek": None,
        "weekdays": None,
        "startDate": "2026-12-07",
        "dueDate": "2026-12-13",
    }


def test_weekday_names_and_times_per_week(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    url = f"/v1/teams/{owner.team_id}/goals"
    chosen = owner.post(
        url, json=goal_body(frequency="WEEKDAYS", weekdays=["FRI", "MON"], dueDate="2026-12-20")
    ).json()
    assert chosen["goal"]["weekdays"] == ["MON", "FRI"]  # Monday first
    assert chosen["occurrenceCount"] == 4  # two weeks x Mon, Fri

    weekly = owner.post(url, json=goal_body(frequency="TIMES_PER_WEEK", timesPerWeek=3)).json()
    assert weekly["goal"]["timesPerWeek"] == 3
    assert weekly["occurrenceCount"] == 3  # UT-01 through the API


def test_goal_rules_answer_422_with_one_sentence(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    url = f"/v1/teams/{owner.team_id}/goals"
    cases = [
        (goal_body(dueDate="2026-12-06"), "The due date cannot be before the start date."),
        (goal_body(title="  "), "Give the goal a title."),
        (goal_body(frequency="TIMES_PER_WEEK"), "Choose between 1 and 7 times per week."),
        (goal_body(frequency="WEEKDAYS", weekdays=[]), "Choose at least one weekday."),
        (goal_body(timesPerWeek=2), "Only the 'times per week' setting takes a count."),
        (
            goal_body(dueDate="2027-12-08"),
            "A goal can run for at most a year. Choose an earlier due date.",
        ),
    ]
    for body, sentence in cases:
        answer = owner.post(url, json=body)
        assert answer.status_code == 422, body
        assert answer.json() == {"detail": sentence}

    category = owner.post(url, json=goal_body(category="GAMING"))
    assert category.status_code == 422
    assert category.json()["detail"].startswith("category: Input should be 'FITNESS'")
    # The same day as start and due is allowed (UT-02).
    same_day = owner.post(url, json=goal_body(dueDate="2026-12-07", frequency="ONCE"))
    assert same_day.status_code == 201


def test_timeline_shows_the_team_and_today(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    sam = join(owner, new_client, "Sam")
    owner.post(f"/v1/teams/{owner.team_id}/goals", json=goal_body(title="Gym"))
    sam.post(f"/v1/teams/{owner.team_id}/goals", json=goal_body(title="Read 20 pages"))

    body = timeline(sam, **{"from": "2026-12-07", "to": "2026-12-07"})
    assert body["team"] == {"id": owner.team_id, "name": "Weekly Movers"}
    assert body["from"] == body["to"] == "2026-12-07"
    assert body["today"] == "2026-12-07"
    assert [m["displayName"] for m in body["members"]] == ["Alex", "Sam"]
    assert [(i["title"], i["memberId"]) for i in body["items"]] == [
        ("Gym", owner.id),
        ("Read 20 pages", sam.id),
    ]
    assert body["items"][0]["status"] == "PLANNED"
    assert body["items"][0]["completedAt"] is None


def test_today_is_the_callers_own_day(
    new_client: Callable[[], TestClient], clock: FixedClock
) -> None:
    """Kyiv is already on Tuesday when London is still on Monday (AT05)."""
    kyiv = refresh(owner_with_team(new_client))
    london = register(new_client(), "Lon", time_zone="Europe/London")
    code = kyiv.post(f"/v1/teams/{kyiv.team_id}/invites").json()["code"]
    london.post(f"/v1/invites/{code}/redeem")
    london = refresh(london)
    clock.advance(timedelta(hours=12, minutes=30))  # Monday 22:30 UTC = Tue 00:30 in Kyiv
    assert timeline(kyiv)["today"] == "2026-12-08"
    assert timeline(london)["today"] == "2026-12-07"


def test_timeline_range_rules(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    url = f"/v1/teams/{owner.team_id}/timeline"
    backwards = owner.get(url, params={"from": "2026-12-13", "to": "2026-12-07"})
    assert backwards.json() == {"detail": "The end date cannot be before the start date."}
    # Both dates are included: 1 December to 11 January is 42 days, the most allowed.
    six_weeks = owner.get(url, params={"from": "2026-12-01", "to": "2027-01-11"})
    assert six_weeks.status_code == 200
    too_long = owner.get(url, params={"from": "2026-12-01", "to": "2027-01-12"})  # 43 days
    assert too_long.json() == {"detail": "Ask for at most 42 days at a time."}
    missing = owner.get(url, params={"from": "2026-12-01"})
    assert missing.json() == {"detail": "to is required."}


def test_a_one_off_goal_spans_from_its_start_to_its_due_date(
    new_client: Callable[[], TestClient],
) -> None:
    owner = owner_with_team(new_client)
    owner.post(
        f"/v1/teams/{owner.team_id}/goals",
        json=goal_body(title="Tax return", frequency="ONCE", dueDate="2026-12-20"),
    )
    items = timeline(owner)["items"]  # 7-13 December: before the due date
    assert len(items) == 1
    assert items[0]["availableFrom"] == "2026-12-07"
    assert items[0]["scheduledDate"] == "2026-12-20"
    assert items[0]["frequency"] == "ONCE"


def test_fr09_private_goals_show_only_a_private_bar(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    sam = join(owner, new_client, "Sam")
    owner.post(
        f"/v1/teams/{owner.team_id}/goals",
        json=goal_body(
            title="Therapy", category="HEALTH", visibility="PRIVATE", dueDate="2026-12-07"
        ),
    )
    occurrence_id = timeline(owner)["items"][0]["id"]
    owner.post(f"/v1/occurrences/{occurrence_id}/completion", data=completion_form())

    mine = timeline(owner)["items"][0]
    assert (mine["title"], mine["category"]) == ("Therapy", "HEALTH")
    assert mine["completedAt"] is not None

    theirs = sam.get(f"/v1/teams/{owner.team_id}/timeline", params=WEEK).json()["items"][0]
    assert theirs["visibility"] == "PRIVATE"
    assert theirs["status"] == "COMPLETED"
    assert theirs["title"] is None
    assert theirs["category"] is None
    assert theirs["completedAt"] is None
    assert theirs["proofLevel"] is None

    detail = sam.get(f"/v1/occurrences/{occurrence_id}")
    assert detail.status_code == 403
    assert detail.json() == {"detail": "This goal is private."}
    assert owner.get(f"/v1/occurrences/{occurrence_id}").status_code == 200


def test_fr15_planned_after_0005_next_day_is_shown_as_missed(
    new_client: Callable[[], TestClient], clock: FixedClock
) -> None:
    owner = owner_with_team(new_client)  # Kyiv: UTC+2
    owner.post(f"/v1/teams/{owner.team_id}/goals", json=goal_body(dueDate="2026-12-07"))
    clock.advance(timedelta(hours=12, minutes=4))  # 22:04 UTC = Tue 00:04 in Kyiv
    assert timeline(owner)["items"][0]["status"] == "PLANNED"
    clock.advance(timedelta(minutes=1))  # 00:05 in Kyiv
    assert timeline(owner)["items"][0]["status"] == "MISSED"


def test_goal_detail(new_client: Callable[[], TestClient]) -> None:
    owner = owner_with_team(new_client)
    created = owner.post(
        f"/v1/teams/{owner.team_id}/goals",
        json=goal_body(frequency="TIMES_PER_WEEK", timesPerWeek=2),
    ).json()
    occurrence_id = timeline(owner)["items"][0]["id"]

    answer = owner.get(f"/v1/occurrences/{occurrence_id}")
    assert answer.status_code == 200
    detail = answer.json()
    assert detail["occurrence"]["id"] == occurrence_id
    assert detail["teamId"] == owner.team_id
    assert detail["owner"] == {"id": owner.id, "displayName": "Alex", "role": "OWNER"}
    assert detail["goal"] == created["goal"]
    assert detail["completion"] is None
    assert detail["encouragements"] == []


def test_an_unknown_occurrence_is_404(new_client: Callable[[], TestClient]) -> None:
    member = register(new_client())
    answer = member.get("/v1/occurrences/00000000-0000-4000-8000-000000000000")
    assert answer.status_code == 404
    assert answer.json() == {"detail": "This goal no longer exists."}
