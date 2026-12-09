"""Repository ports (Stage 1 Figure 6): how the business layer stores and loads its objects.

The SQLAlchemy adapters in `app.adapters.sql_repositories` implement these. A service
receives them already bound to one database transaction, so a request either saves
everything or nothing; committing is the caller's job (the API layer, build step 4).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from app.domain.completion import Completion
from app.domain.goals import Goal, Visibility
from app.domain.notifications import NotificationPreferences
from app.domain.occurrence import GoalOccurrence
from app.domain.recurrence import Frequency
from app.domain.teams import Invite, Team
from app.domain.users import User


@dataclass(frozen=True, slots=True)
class TimelineEntry:
    """One bar on the shared timeline: an occurrence plus the goal facts it shows (FR-03)."""

    occurrence: GoalOccurrence
    goal_id: UUID
    owner_id: UUID
    title: str
    category: str | None
    visibility: Visibility
    frequency: Frequency


@dataclass(frozen=True, slots=True)
class StoredEncouragement:
    id: UUID
    occurrence_id: UUID
    author_id: UUID
    kind: str  # REACTION or TEXT (VOICE is left for Stage 3)
    text: str
    created_at: datetime


class UserRepository(Protocol):
    def add(self, user: User, preferences: NotificationPreferences) -> None: ...
    def get(self, user_id: UUID) -> User | None: ...
    def get_many(self, user_ids: Sequence[UUID]) -> dict[UUID, User]: ...
    def get_by_email(self, email: str) -> User | None: ...
    def preferences(self, user_id: UUID) -> NotificationPreferences: ...


class SessionRepository(Protocol):
    def add(self, user_id: UUID, token_hash: str, expires_at: datetime) -> None: ...
    def user_for(self, token_hash: str, now: datetime) -> UUID | None: ...
    def delete(self, token_hash: str) -> None: ...


class TeamRepository(Protocol):
    def add(self, team: Team) -> None: ...
    def get(self, team_id: UUID, *, lock: bool = False) -> Team | None: ...
    def save(self, team: Team) -> None: ...
    def teams_of(self, user_id: UUID) -> list[Team]: ...
    def add_invite(self, invite: Invite) -> None: ...
    def get_invite(self, code: str, *, lock: bool = False) -> Invite | None: ...
    def save_invite(self, invite: Invite) -> None: ...


class GoalRepository(Protocol):
    def add(self, goal: Goal, occurrences: Sequence[GoalOccurrence]) -> None: ...
    def get(self, goal_id: UUID) -> Goal | None: ...
    def get_occurrence(self, occurrence_id: UUID) -> GoalOccurrence | None: ...
    def save_occurrences(self, occurrences: Sequence[GoalOccurrence]) -> None: ...
    def timeline(self, team_id: UUID, start: date, end: date) -> list[TimelineEntry]: ...


class CompletionRepository(Protocol):
    def add_once(self, completion: Completion) -> tuple[Completion, bool]: ...
    def get_by_request(self, client_request_id: UUID) -> Completion | None: ...
    def for_occurrences(self, occurrence_ids: Sequence[UUID]) -> dict[UUID, Completion]: ...
    def add_vouch(self, completion_id: UUID, user_id: UUID) -> bool: ...


class EncouragementRepository(Protocol):
    def add(
        self,
        occurrence_id: UUID,
        author_id: UUID,
        kind: str,
        text: str,
        created_at: datetime | None = None,
    ) -> StoredEncouragement: ...
    def for_occurrence(self, occurrence_id: UUID) -> list[StoredEncouragement]: ...
