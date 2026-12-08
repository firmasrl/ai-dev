"""SQLAlchemy ORM models: the PostgreSQL schema from the Stage 1 data design (Figure 13, Table 12).

Business rules that the database can guard on its own are written as constraints too,
so a bug in the code cannot store data the design forbids:

* UNIQUE completions.occurrence_id       -> at most one completion per occurrence
* UNIQUE completions.client_request_id   -> a repeated offline sync is stored once (IT-02)
* one OWNER per team (partial unique index), CHECKs for every enum, length and range.

Build step 3 covers the tables the Stage 2 scope needs. Notifications, push subscriptions,
calendar feeds and monthly check-ins are left for later (see HANDOFF "Plan to 10 December").
"""

import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Time,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.adapters.db import Base


def _enum_check(column: str, values: list[str]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


# ---------------------------------------------------------------------- accounts
class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email) AND position('@' in email) > 1", name="email_format"),
        CheckConstraint("length(display_name) BETWEEN 1 AND 50", name="display_name_length"),
    )

    id: Mapped[uuid.UUID] = _pk()
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)
    time_zone: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    preferences: Mapped["NotificationPreferencesRow"] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )


class NotificationPreferencesRow(Base):
    __tablename__ = "notification_preferences"
    __table_args__ = (
        CheckConstraint("daily_max BETWEEN 1 AND 20", name="daily_max_range"),
        CheckConstraint("morning_digest < evening_digest", name="digest_order"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    quiet_start: Mapped[time] = mapped_column(Time, nullable=False, server_default="22:00")
    quiet_end: Mapped[time] = mapped_column(Time, nullable=False, server_default="08:00")
    daily_max: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="4")
    morning_digest: Mapped[time] = mapped_column(Time, nullable=False, server_default="08:00")
    evening_digest: Mapped[time] = mapped_column(Time, nullable=False, server_default="20:00")
    live_moves: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")

    user: Mapped[UserRow] = relationship(back_populates="preferences")


class SessionRow(Base):
    """A login session. Only a SHA-256 hash of the cookie token is stored (NFR-04)."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = _created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# ---------------------------------------------------------------------- teams
class TeamRow(Base):
    __tablename__ = "teams"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 80", name="name_length"),
        CheckConstraint("max_members BETWEEN 2 AND 8", name="max_members_range"),
        CheckConstraint("weekly_target IS NULL OR weekly_target >= 1", name="weekly_target_min"),
    )

    id: Mapped[uuid.UUID] = _pk()
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    max_members: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="8")
    weekly_target: Mapped[int | None] = mapped_column(SmallInteger)
    # Relay baton (FR-05). use_alter breaks the teams -> completions -> ... -> teams cycle.
    last_move_completion_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("completions.id", ondelete="SET NULL", use_alter=True)
    )
    created_at: Mapped[datetime] = _created_at()

    memberships: Mapped[list["MembershipRow"]] = relationship(
        back_populates="team", cascade="all, delete-orphan"
    )


class MembershipRow(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint(_enum_check("role", ["OWNER", "MEMBER"]), name="role_enum"),
        # One OWNER per team (Table 12).
        Index(
            "uq_memberships_one_owner",
            "team_id",
            unique=True,
            postgresql_where=text("role = 'OWNER'"),
        ),
    )

    team_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    joined_at: Mapped[datetime] = _created_at()

    team: Mapped[TeamRow] = relationship(back_populates="memberships")


class InviteRow(Base):
    __tablename__ = "invites"
    __table_args__ = (
        CheckConstraint("length(code) = 22", name="code_length"),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        CheckConstraint("(used_at IS NULL) = (used_by IS NULL)", name="used_together"),
    )

    id: Mapped[uuid.UUID] = _pk()
    code: Mapped[str] = mapped_column(String(22), nullable=False, unique=True)
    team_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


# ---------------------------------------------------------------------- goals
FREQUENCIES = ["ONCE", "DAILY", "TIMES_PER_WEEK", "WEEKDAYS"]
OCCURRENCE_STATUSES = ["PLANNED", "COMPLETED", "MISSED", "RESCHEDULED", "CANCELLED"]


class GoalRow(Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 80", name="title_length"),
        CheckConstraint("due_date >= start_date", name="due_after_start"),
        CheckConstraint(_enum_check("frequency", FREQUENCIES), name="frequency_enum"),
        CheckConstraint(_enum_check("visibility", ["TEAM", "PRIVATE"]), name="visibility_enum"),
        CheckConstraint(
            "(frequency = 'TIMES_PER_WEEK') = (times_per_week IS NOT NULL)"
            " AND (times_per_week IS NULL OR times_per_week BETWEEN 1 AND 7)",
            name="times_per_week_rule",
        ),
        CheckConstraint(
            "(frequency = 'WEEKDAYS') = (weekdays IS NOT NULL)"
            " AND (weekdays IS NULL OR weekdays BETWEEN 1 AND 127)",
            name="weekdays_rule",
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    team_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str | None] = mapped_column(String(30))
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    frequency: Mapped[str] = mapped_column(String(14), nullable=False)
    times_per_week: Mapped[int | None] = mapped_column(SmallInteger)
    weekdays: Mapped[int | None] = mapped_column(SmallInteger)  # bit mask, Monday = 1
    visibility: Mapped[str] = mapped_column(String(7), nullable=False, server_default="TEAM")
    created_at: Mapped[datetime] = _created_at()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    participants: Mapped[list["GoalParticipantRow"]] = relationship(
        cascade="all, delete-orphan", order_by="GoalParticipantRow.user_id"
    )


class GoalParticipantRow(Base):
    __tablename__ = "goal_participants"

    goal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class OccurrenceRow(Base):
    __tablename__ = "goal_occurrences"
    __table_args__ = (
        CheckConstraint(_enum_check("status", OCCURRENCE_STATUSES), name="status_enum"),
        CheckConstraint("available_from <= scheduled_date", name="available_before_day"),
        # NFR-08: the timeline is loaded with one query on (goal_id, scheduled_date).
        Index("ix_goal_occurrences_goal_day", "goal_id", "scheduled_date"),
        Index("ix_goal_occurrences_participant_day", "participant_id", "scheduled_date"),
    )

    id: Mapped[uuid.UUID] = _pk()
    goal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), nullable=False
    )
    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    available_from: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(11), nullable=False, server_default="PLANNED")
    rescheduled_from_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("goal_occurrences.id", ondelete="SET NULL")
    )


# ---------------------------------------------------------------------- completion
class CompletionRow(Base):
    __tablename__ = "completions"
    __table_args__ = (
        CheckConstraint(
            _enum_check("proof_level", ["NOTE_OR_PHOTO", "PHOTO", "STAMPED_PHOTO"]),
            name="proof_level_enum",
        ),
        CheckConstraint(
            "completed_at <= received_at + interval '5 minutes'", name="device_clock_tolerance"
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    occurrence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goal_occurrences.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    completer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    proof_level: Mapped[str] = mapped_column(String(13), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    client_request_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, unique=True)

    proofs: Mapped[list["ProofRow"]] = relationship(
        cascade="all, delete-orphan", order_by="ProofRow.position"
    )


class ProofRow(Base):
    __tablename__ = "proofs"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'NOTE' AND note_text IS NOT NULL AND file_key IS NULL)"
            " OR (kind = 'PHOTO' AND file_key IS NOT NULL AND note_text IS NULL)",
            name="kind_content",
        ),
        CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name="location_pair"),
        CheckConstraint(
            "latitude IS NULL OR (latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="location_range",
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    completion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("completions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    kind: Mapped[str] = mapped_column(String(5), nullable=False)
    note_text: Mapped[str | None] = mapped_column(String(500))
    file_key: Mapped[str | None] = mapped_column(String(255))
    captured_in_app: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(8, 5))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(8, 5))


class VouchRow(Base):
    __tablename__ = "vouches"

    completion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("completions.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = _created_at()


class EncouragementRow(Base):
    __tablename__ = "encouragements"
    __table_args__ = (
        CheckConstraint(_enum_check("kind", ["REACTION", "TEXT", "VOICE"]), name="kind_enum"),
        CheckConstraint(
            "(kind = 'TEXT' AND length(text) BETWEEN 1 AND 280 AND duration_sec IS NULL)"
            " OR (kind = 'REACTION' AND length(text) BETWEEN 1 AND 16 AND duration_sec IS NULL)"
            " OR (kind = 'VOICE' AND file_key IS NOT NULL AND duration_sec BETWEEN 1 AND 60)",
            name="kind_content",
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    occurrence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goal_occurrences.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    text: Mapped[str | None] = mapped_column(String(280))  # message, or the reaction emoji
    file_key: Mapped[str | None] = mapped_column(String(255))
    duration_sec: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = _created_at()
