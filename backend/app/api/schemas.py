"""Request and response bodies of the API contract (docs/api-contract.md §2-3).

Field names are camelCase on the wire and snake_case in Python (one Pydantic setting).
Pydantic only checks shapes and types here; the business rules (lengths, dates,
proof levels) stay in `app/domain`, so their messages are written for the member.
"""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticCustomError

from app.domain.completion import ProofLevel
from app.domain.goals import Visibility
from app.domain.occurrence import OccurrenceStatus
from app.domain.recurrence import Frequency
from app.domain.teams import JoinResult, Role

# (added) The contract fixes the list; Stage 1 names a category but not its values.
Category = Literal["FITNESS", "STUDY", "WORK", "HEALTH", "HOME", "OTHER"]
Weekday = Literal["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
WEEKDAYS: tuple[Weekday, ...] = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
# (added) The four reactions W3 offers (contract §2, Encouragement).
REACTIONS = frozenset({"👏", "💪", "🔥", "🎉"})


NUL = "\x00"
NO_NUL = "Text cannot contain a null character."


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    @field_validator("*", mode="after")
    @classmethod
    def no_null_character(cls, value: object) -> object:
        """PostgreSQL cannot store the NUL character in text. Refuse it here as a 422,
        instead of failing as a 500 when the row is saved."""
        if isinstance(value, str) and NUL in value:
            raise PydanticCustomError("null_character", NO_NUL)
        return value


# ---------------------------------------------------------------------- requests
class RegisterIn(ApiModel):
    email: str
    password: str
    display_name: str
    time_zone: str


class LoginIn(ApiModel):
    email: str
    password: str


class TeamIn(ApiModel):
    name: str


class GoalIn(ApiModel):
    title: str
    category: Category
    start_date: date
    due_date: date
    frequency: Frequency
    times_per_week: int | None = None
    weekdays: list[Weekday] | None = None
    visibility: Visibility = Visibility.TEAM


class EncouragementIn(ApiModel):
    kind: Literal["TEXT", "REACTION", "VOICE"]
    text: str | None = None
    emoji: str | None = None


# ---------------------------------------------------------------------- responses
class TeamRef(ApiModel):
    id: UUID
    name: str
    role: Role


class Me(ApiModel):
    id: UUID
    email: str
    display_name: str
    time_zone: str
    teams: list[TeamRef]


class Member(ApiModel):
    id: UUID
    display_name: str
    role: Role


class Members(ApiModel):
    members: list[Member]


class InviteCreated(ApiModel):
    code: str
    url: str
    expires_at: datetime


class Redeemed(ApiModel):
    result: JoinResult
    team: TeamRef


class TimelineItem(ApiModel):
    id: UUID
    goal_id: UUID
    member_id: UUID
    title: str | None
    category: str | None
    visibility: Visibility
    frequency: Frequency
    available_from: date
    scheduled_date: date
    status: OccurrenceStatus
    completed_at: datetime | None
    proof_level: ProofLevel | None


class TeamName(ApiModel):
    id: UUID
    name: str


class Timeline(ApiModel):
    team: TeamName
    from_: date = Field(alias="from")
    to: date
    today: date
    members: list[Member]
    items: list[TimelineItem]


class GoalOut(ApiModel):
    id: UUID
    title: str
    category: str | None
    visibility: Visibility
    frequency: Frequency
    times_per_week: int | None
    weekdays: list[Weekday] | None
    start_date: date
    due_date: date


class GoalCreated(ApiModel):
    goal: GoalOut
    occurrence_count: int


class PhotoOut(ApiModel):
    url: str
    expires_at: datetime
    captured_at: datetime | None
    captured_in_app: bool


class CompletionOut(ApiModel):
    id: UUID
    occurrence_id: UUID
    proof_level: ProofLevel
    completed_at: datetime
    received_at: datetime
    was_offline: bool
    note: str | None
    photo: PhotoOut | None


class CompletionResult(ApiModel):
    completion: CompletionOut
    occurrence: TimelineItem


class Author(ApiModel):
    id: UUID
    display_name: str


class EncouragementOut(ApiModel):
    id: UUID
    occurrence_id: UUID
    author: Author
    kind: Literal["TEXT", "REACTION"]
    text: str | None
    emoji: str | None
    created_at: datetime


class OccurrenceDetail(ApiModel):
    occurrence: TimelineItem
    team_id: UUID
    owner: Member
    goal: GoalOut
    completion: CompletionOut | None
    encouragements: list[EncouragementOut]
