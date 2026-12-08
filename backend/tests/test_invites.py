"""UT-04: invites and team size (FR-01, FU-06, FU-07; Stage 1 Figure 9).

Techniques: boundary values (7 days minus/plus one second, 8th and 9th member)
and equivalence partitioning (valid, expired, used, foreign, already a member).
"""

import re
from datetime import timedelta
from uuid import uuid4

import pytest

from app.domain.errors import Conflict, Gone, NotAllowed, RuleViolation
from app.domain.teams import MAX_MEMBERS, JoinResult, Role, Team, new_invite_code

SECOND = timedelta(seconds=1)
WEEK = timedelta(days=7)


@pytest.fixture
def owner():
    return uuid4()


@pytest.fixture
def team(owner):
    return Team("Brothers", owner_id=owner)


def test_ut04_invite_works_until_one_second_before_seven_days(team, owner, clock) -> None:
    friend = uuid4()
    invite = team.create_invite(owner, clock.now())

    result = team.redeem(invite, friend, clock.now() + WEEK - SECOND)

    assert result is JoinResult.JOINED
    assert team.members[friend] is Role.MEMBER
    assert invite.used_by == friend


@pytest.mark.parametrize("age", [WEEK, WEEK + SECOND])
def test_ut04_invite_is_gone_from_seven_days(team, owner, clock, age) -> None:
    friend = uuid4()
    invite = team.create_invite(owner, clock.now())

    with pytest.raises(Gone):
        team.redeem(invite, friend, clock.now() + age)
    assert not team.is_member(friend)


def test_ut04_a_used_invite_is_gone(team, owner, clock) -> None:
    invite = team.create_invite(owner, clock.now())
    team.redeem(invite, uuid4(), clock.now())

    with pytest.raises(Gone):
        team.redeem(invite, uuid4(), clock.now())


def test_ut04_eighth_member_joins_and_ninth_gets_conflict(team, owner, clock) -> None:
    while len(team.members) < MAX_MEMBERS:
        team.redeem(team.create_invite(owner, clock.now()), uuid4(), clock.now())
    assert len(team.members) == 8

    invite = team.create_invite(owner, clock.now())
    with pytest.raises(Conflict):
        team.redeem(invite, uuid4(), clock.now())
    assert invite.used_at is None  # the link can still be used if someone leaves


def test_already_a_member_changes_nothing(team, owner, clock) -> None:
    invite = team.create_invite(owner, clock.now())

    assert team.redeem(invite, owner, clock.now()) is JoinResult.ALREADY_MEMBER
    assert invite.used_at is None


def test_only_the_owner_can_invite(team, owner, clock) -> None:
    member = uuid4()
    team.redeem(team.create_invite(owner, clock.now()), member, clock.now())

    with pytest.raises(NotAllowed):
        team.create_invite(member, clock.now())
    with pytest.raises(NotAllowed):
        team.create_invite(uuid4(), clock.now())


def test_an_invite_for_another_team_is_gone(owner, clock) -> None:
    other_team = Team("Other", owner_id=uuid4())
    invite = other_team.create_invite(other_team.owner_id, clock.now())

    with pytest.raises(Gone):
        Team("Brothers", owner_id=owner).redeem(invite, uuid4(), clock.now())


def test_invite_codes_are_22_url_safe_characters_and_unique() -> None:
    codes = {new_invite_code() for _ in range(200)}

    assert len(codes) == 200
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{22}", code) for code in codes)


def test_team_target_is_owner_only_and_at_least_one(team, owner) -> None:
    team.set_weekly_target(owner, 5)
    assert team.weekly_target == 5
    team.set_weekly_target(owner, None)
    assert team.weekly_target is None

    with pytest.raises(RuleViolation):
        team.set_weekly_target(owner, 0)
    with pytest.raises(NotAllowed):
        team.set_weekly_target(uuid4(), 3)


@pytest.mark.parametrize("name", ["", "   ", "a" * 81])
def test_team_name_is_1_to_80_characters(name: str) -> None:
    with pytest.raises(RuleViolation):
        Team(name, owner_id=uuid4())
