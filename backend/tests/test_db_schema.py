"""Integration tests: the database itself guards the rules (Stage 1 Table 12).

These insert rows directly, without the business layer, to show that a bug in
the code still cannot store data the design forbids.
"""

from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from uuid import UUID, uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.db import Base
from app.adapters.orm import MembershipRow, NotificationPreferencesRow, TeamRow, UserRow
from app.adapters.sql_repositories import (
    SqlCompletionRepository,
    SqlGoalRepository,
    SqlTeamRepository,
)
from app.domain.completion import Completion, Proof, ProofLevel
from app.domain.goals import Goal, GoalPlan
from app.domain.teams import Team
from app.domain.users import User

AddUser = Callable[..., User]
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)


def test_migrations_match_the_models(db_engine: Engine) -> None:
    """The migrations build exactly the schema the ORM models describe (`alembic check`)."""
    with db_engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert differences == []


def test_a_team_has_only_one_owner(db: Session, add_user: AddUser) -> None:
    alex, sam = add_user("Alex"), add_user("Sam")
    team = Team("Brothers", alex.id)
    SqlTeamRepository(db).add(team)

    db.add(MembershipRow(team_id=team.id, user_id=sam.id, role="OWNER"))
    with pytest.raises(IntegrityError, match="uq_memberships_one_owner"):
        db.flush()


def test_a_team_name_cannot_be_empty(db: Session) -> None:
    db.add(TeamRow(name=""))
    with pytest.raises(IntegrityError, match="ck_teams_name_length"):
        db.flush()


def test_daily_maximum_above_twenty_is_refused(db: Session) -> None:
    user = UserRow(
        email="limit@example.com",
        password_hash="x",
        display_name="Limit",
        time_zone="UTC",
        preferences=NotificationPreferencesRow(daily_max=21),
    )
    db.add(user)
    with pytest.raises(IntegrityError, match="ck_notification_preferences_daily_max_range"):
        db.flush()


def test_email_must_be_stored_lower_case(db: Session) -> None:
    db.add(UserRow(email="Alex@Example.com", password_hash="x", display_name="A", time_zone="UTC"))
    with pytest.raises(IntegrityError, match="ck_users_email_format"):
        db.flush()


def test_digest_times_keep_their_order(db: Session) -> None:
    db.add(
        UserRow(
            email="order@example.com",
            password_hash="x",
            display_name="Order",
            time_zone="UTC",
            preferences=NotificationPreferencesRow(morning_digest=time(21), evening_digest=time(8)),
        )
    )
    with pytest.raises(IntegrityError, match="ck_notification_preferences_digest_order"):
        db.flush()


def _completion_for(occurrence_id: UUID, completer_id: UUID, completed_at: datetime) -> Completion:
    return Completion(
        occurrence_id=occurrence_id,
        completer_id=completer_id,
        level=ProofLevel.NOTE_OR_PHOTO,
        proofs=(Proof.note("Done"),),
        completed_at=completed_at,
        received_at=NOW,
        client_request_id=uuid4(),
    )


@pytest.fixture
def occurrence_and_member(db: Session, add_user: AddUser) -> tuple[UUID, UUID]:
    alex = add_user()
    team = Team("Solo", alex.id)
    SqlTeamRepository(db).add(team)
    goal = Goal(team.id, alex.id, GoalPlan("Stretch", NOW.date(), NOW.date()), (alex.id,))
    occurrences = goal.plan_occurrences()
    SqlGoalRepository(db).add(goal, occurrences)
    return occurrences[0].id, alex.id


def test_phone_clock_more_than_five_minutes_ahead_is_refused(
    db: Session, occurrence_and_member: tuple[UUID, UUID]
) -> None:
    occurrence_id, alex_id = occurrence_and_member
    ahead = _completion_for(occurrence_id, alex_id, NOW + timedelta(minutes=5, seconds=1))
    with pytest.raises(IntegrityError, match="ck_completions_device_clock_tolerance"):
        SqlCompletionRepository(db).add_once(ahead)


def test_a_second_completion_of_one_occurrence_is_refused(
    db: Session, occurrence_and_member: tuple[UUID, UUID]
) -> None:
    """A different clientRequestId is NOT a repeat: add_once must not hide this error."""
    occurrence_id, alex_id = occurrence_and_member
    completions = SqlCompletionRepository(db)
    first = _completion_for(occurrence_id, alex_id, NOW)
    assert completions.add_once(first)[1]

    with pytest.raises(IntegrityError, match="uq_completions_occurrence_id"):
        completions.add_once(_completion_for(occurrence_id, alex_id, NOW))
