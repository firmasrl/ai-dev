"""Integration tests: the SQL repositories against a real PostgreSQL 16 database.

Each test runs inside a transaction that is rolled back (fixture `db`), so the
tests can run in any order. They are skipped on a PC without a database and
always run in CI.
"""

from collections.abc import Callable
from datetime import date, timedelta
from uuid import uuid4

import pytest
from conftest import FixedClock  # tests/ is on sys.path (pytest "prepend" import mode)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.orm import CompletionRow
from app.adapters.sql_repositories import (
    SqlCompletionRepository,
    SqlEncouragementRepository,
    SqlGoalRepository,
    SqlSessionRepository,
    SqlTeamRepository,
    SqlUserRepository,
)
from app.domain.completion import Completion, Proof, ProofKind, ProofLevel, complete_occurrence
from app.domain.goals import Goal, GoalPlan, Visibility
from app.domain.notifications import NotificationPreferences
from app.domain.occurrence import OccurrenceStatus
from app.domain.recurrence import RecurrenceRule
from app.domain.teams import JoinResult, Role, Team
from app.domain.users import User

AddUser = Callable[..., User]
KYIV = "Europe/Kyiv"
MONDAY = date(2026, 12, 7)


def _team_with(db: Session, owner: User, *members: User) -> Team:
    team = Team("Brothers", owner.id)
    for member in members:
        team.members[member.id] = Role.MEMBER
    SqlTeamRepository(db).add(team)
    return team


def _daily_goal(db: Session, team: Team, owner: User, *others: User, days: int = 7) -> Goal:
    plan = GoalPlan("Run 5 km", MONDAY, MONDAY + timedelta(days=days - 1), RecurrenceRule.daily())
    goal = Goal(team.id, owner.id, plan, (owner.id, *(o.id for o in others)), category="Sport")
    SqlGoalRepository(db).add(goal, goal.plan_occurrences())
    return goal


# ---------------------------------------------------------------------- users and sessions
def test_user_round_trip(db: Session, add_user: AddUser) -> None:
    users = SqlUserRepository(db)
    alex = add_user("Alex")

    assert users.get(alex.id) == alex
    assert users.get_by_email(alex.email.upper()) == alex  # addresses are stored lower case
    assert users.preferences(alex.id) == NotificationPreferences(time_zone=KYIV)
    assert users.get(uuid4()) is None
    assert users.get_by_email("nobody@example.com") is None
    with pytest.raises(LookupError):
        users.preferences(uuid4())


def test_session_token_works_until_it_expires(
    db: Session, add_user: AddUser, clock: FixedClock
) -> None:
    sessions = SqlSessionRepository(db)
    alex = add_user()
    sessions.add(alex.id, "a" * 64, clock.now() + timedelta(days=30))

    assert sessions.user_for("a" * 64, clock.now()) == alex.id
    assert sessions.user_for("b" * 64, clock.now()) is None
    assert sessions.user_for("a" * 64, clock.now() + timedelta(days=30)) is None  # expired

    sessions.delete("a" * 64)  # log out
    sessions.delete("a" * 64)  # a second log out is harmless
    assert sessions.user_for("a" * 64, clock.now()) is None


# ---------------------------------------------------------------------- teams and invites
def test_team_invite_and_join_are_saved(db: Session, add_user: AddUser, clock: FixedClock) -> None:
    teams = SqlTeamRepository(db)
    owner, brother = add_user("Alex"), add_user("Sam")
    team = _team_with(db, owner)
    invite = team.create_invite(owner.id, clock.now())
    teams.add_invite(invite)

    stored_team = teams.get(team.id)
    stored_invite = teams.get_invite(invite.code)
    assert stored_team is not None
    assert stored_invite is not None
    assert stored_invite.is_valid(clock.now())

    assert stored_team.redeem(stored_invite, brother.id, clock.now()) is JoinResult.JOINED
    stored_team.set_weekly_target(owner.id, 5)
    teams.save(stored_team)
    teams.save_invite(stored_invite)

    reloaded = teams.get(team.id)
    assert reloaded is not None
    assert reloaded.members == {owner.id: Role.OWNER, brother.id: Role.MEMBER}
    assert reloaded.weekly_target == 5
    used = teams.get_invite(invite.code)
    assert used is not None
    assert used.used_by == brother.id
    assert not used.is_valid(clock.now())  # single use (FU-06)
    assert [t.id for t in teams.teams_of(brother.id)] == [team.id]
    assert teams.get(uuid4()) is None
    assert teams.get_invite("x" * 22) is None


# ---------------------------------------------------------------------- goals and timeline
@pytest.mark.parametrize(
    "rule",
    [
        RecurrenceRule.once(),
        RecurrenceRule.daily(),
        RecurrenceRule.times_a_week(3),
        RecurrenceRule.on_weekdays(0, 2, 4),
    ],
)
def test_goal_round_trip_keeps_the_repeat_rule(
    db: Session, add_user: AddUser, rule: RecurrenceRule
) -> None:
    alex = add_user()
    team = _team_with(db, alex)
    plan = GoalPlan("Read", MONDAY, MONDAY + timedelta(days=13), rule, Visibility.PRIVATE)
    goal = Goal(team.id, alex.id, plan, (alex.id,))
    SqlGoalRepository(db).add(goal, goal.plan_occurrences())

    assert SqlGoalRepository(db).get(goal.id) == goal


def test_timeline_loads_a_week_in_one_query_and_hides_cancelled(
    db: Session, add_user: AddUser
) -> None:
    goals = SqlGoalRepository(db)
    alex, sam = add_user("Alex"), add_user("Sam")
    team = _team_with(db, alex, sam)
    goal = _daily_goal(db, team, alex, sam)

    first_three = goals.timeline(team.id, MONDAY, MONDAY + timedelta(days=2))
    assert len(first_three) == 2 * 3  # two participants, three days
    assert [e.occurrence.scheduled_date for e in first_three] == sorted(
        e.occurrence.scheduled_date for e in first_three
    )
    assert {e.title for e in first_three} == {"Run 5 km"}
    assert {e.category for e in first_three} == {"Sport"}

    cancelled = first_three[0].occurrence
    cancelled.cancel()
    goals.save_occurrences([cancelled])
    assert len(goals.timeline(team.id, MONDAY, MONDAY + timedelta(days=2))) == 5
    stored = goals.get_occurrence(cancelled.id)
    assert stored is not None
    assert stored.status is OccurrenceStatus.CANCELLED
    assert goals.get(goal.id) is not None
    assert goals.get(uuid4()) is None
    assert goals.get_occurrence(uuid4()) is None


def test_comeback_plan_is_saved_with_its_link(
    db: Session, add_user: AddUser, clock: FixedClock
) -> None:
    goals = SqlGoalRepository(db)
    alex = add_user()
    goal = _daily_goal(db, _team_with(db, alex), alex, days=1)
    missed = goals.timeline(goal.team_id, MONDAY, MONDAY)[0].occurrence
    assert missed.mark_missed_if_due(clock.advance(timedelta(days=1)), KYIV)

    comeback = missed.reschedule(MONDAY + timedelta(days=2), clock.now(), KYIV)
    goals.save_occurrences([missed, comeback])

    stored_old, stored_new = goals.get_occurrence(missed.id), goals.get_occurrence(comeback.id)
    assert stored_old is not None
    assert stored_new is not None
    assert stored_old.status is OccurrenceStatus.RESCHEDULED
    assert stored_new.rescheduled_from_id == missed.id
    assert stored_new.status is OccurrenceStatus.PLANNED


# ---------------------------------------------------------------------- completion (IT-02)
def _complete_first(db: Session, add_user: AddUser, clock: FixedClock) -> tuple[Completion, User]:
    alex, sam = add_user("Alex"), add_user("Sam")
    goal = _daily_goal(db, _team_with(db, alex, sam), alex, days=1)
    occurrence = SqlGoalRepository(db).timeline(goal.team_id, MONDAY, MONDAY)[0].occurrence
    completion = complete_occurrence(
        occurrence,
        completer_id=alex.id,
        level=ProofLevel.PHOTO,
        proofs=[
            Proof.note("Done in the park"),
            Proof(ProofKind.PHOTO, file_key="proofs/run.jpg", latitude=50.45, longitude=30.52),
        ],
        device_completed_at=clock.now(),
        received_at=clock.now(),
        owner_time_zone=KYIV,
        client_request_id=uuid4(),
    )
    return completion, sam


def test_it02_the_same_offline_completion_sent_twice_is_stored_once(
    db: Session, add_user: AddUser, clock: FixedClock
) -> None:
    """IT-02 / NFR-05: a repeated sync with the same clientRequestId creates one record."""
    completions = SqlCompletionRepository(db)
    completion, sam = _complete_first(db, add_user, clock)

    stored, created = completions.add_once(completion)
    assert created
    assert stored == completion

    # The phone sends the same action again (lost reply, app restarted offline).
    repeat = Completion(
        occurrence_id=completion.occurrence_id,
        completer_id=completion.completer_id,
        level=completion.level,
        proofs=completion.proofs,
        completed_at=completion.completed_at,
        received_at=clock.advance(timedelta(minutes=3)),
        client_request_id=completion.client_request_id,
    )
    stored_again, created_again = completions.add_once(repeat)

    assert not created_again
    assert stored_again.id == completion.id  # the first record, not the repeat
    assert stored_again.proofs == completion.proofs  # note, photo and location round-trip
    count = db.scalar(
        select(func.count())
        .select_from(CompletionRow)
        .where(CompletionRow.client_request_id == completion.client_request_id)
    )
    assert count == 1
    # The duplicate was rolled back in its own savepoint: the request can carry on.
    assert completions.add_vouch(completion.id, sam.id)
    assert completions.get_by_request(completion.client_request_id) == stored_again
    assert completions.get_by_request(uuid4()) is None


def test_completions_are_found_by_occurrence(
    db: Session, add_user: AddUser, clock: FixedClock
) -> None:
    completions = SqlCompletionRepository(db)
    completion, _ = _complete_first(db, add_user, clock)
    completions.add_once(completion)

    found = completions.for_occurrences([completion.occurrence_id, uuid4()])
    assert list(found) == [completion.occurrence_id]
    assert found[completion.occurrence_id].id == completion.id
    assert completions.for_occurrences([]) == {}


def test_a_teammate_vouches_only_once(db: Session, add_user: AddUser, clock: FixedClock) -> None:
    completions = SqlCompletionRepository(db)
    completion, sam = _complete_first(db, add_user, clock)
    completions.add_once(completion)

    assert completions.add_vouch(completion.id, sam.id)
    assert not completions.add_vouch(completion.id, sam.id)


# ---------------------------------------------------------------------- encouragement
def test_encouragements_are_listed_for_their_occurrence(
    db: Session, add_user: AddUser, clock: FixedClock
) -> None:
    encouragements = SqlEncouragementRepository(db)
    completion, sam = _complete_first(db, add_user, clock)

    encouragements.add(completion.occurrence_id, sam.id, "REACTION", "🔥")
    encouragements.add(completion.occurrence_id, sam.id, "TEXT", "Great run!")

    stored = encouragements.for_occurrence(completion.occurrence_id)
    assert {(e.kind, e.text) for e in stored} == {("REACTION", "🔥"), ("TEXT", "Great run!")}
    assert {e.author_id for e in stored} == {sam.id}
    assert encouragements.for_occurrence(uuid4()) == []
