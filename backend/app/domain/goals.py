"""Goals: the plan a member writes, and the occurrences it creates (FR-02, FR-09)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from uuid import UUID

from app.domain.errors import RuleViolation
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus
from app.domain.recurrence import Frequency, RecurrenceRule

TITLE_MAX_LENGTH = 80  # goals.title varchar(80)


class Visibility(StrEnum):
    TEAM = "TEAM"
    PRIVATE = "PRIVATE"


@dataclass(frozen=True, slots=True)
class GoalPlan:
    title: str
    start_date: date
    due_date: date
    rule: RecurrenceRule = field(default_factory=RecurrenceRule.once)
    visibility: Visibility = Visibility.TEAM

    def __post_init__(self) -> None:
        title = self.title.strip()
        if not title:
            raise RuleViolation("Give the goal a title.")
        if len(title) > TITLE_MAX_LENGTH:
            raise RuleViolation(f"A goal title can have at most {TITLE_MAX_LENGTH} characters.")
        if self.due_date < self.start_date:
            raise RuleViolation("The due date cannot be before the start date.")
        object.__setattr__(self, "title", title)

    def occurrence_windows(self) -> list[tuple[date, date]]:
        """(first day it may be done, its own day) for every planned occurrence."""
        days = self.rule.dates(self.start_date, self.due_date)
        if self.rule.frequency is Frequency.ONCE:
            return [(self.start_date, days[0])]
        return [(day, day) for day in days]


def plan_occurrences(
    goal_id: UUID, plan: GoalPlan, participant_ids: Sequence[UUID]
) -> list[GoalOccurrence]:
    """One occurrence per participant per planned day (shared goals have several)."""
    if not participant_ids:
        raise RuleViolation("A goal needs at least one participant.")
    return [
        GoalOccurrence(
            goal_id=goal_id,
            participant_id=participant,
            scheduled_date=scheduled,
            available_from=first_day,
        )
        for participant in participant_ids
        for first_day, scheduled in plan.occurrence_windows()
    ]


def replan_occurrences(
    goal_id: UUID,
    existing: Iterable[GoalOccurrence],
    new_plan: GoalPlan,
    participant_ids: Sequence[UUID],
    today: date,
) -> tuple[list[GoalOccurrence], list[GoalOccurrence]]:
    """Edit a goal: future PLANNED occurrences are replaced, done ones are kept (Edit goal, A2).

    Returns (cancelled, created). Past days and completed occurrences never change.
    """
    existing = list(existing)
    cancelled: list[GoalOccurrence] = []
    for occurrence in existing:
        if occurrence.status is OccurrenceStatus.PLANNED and occurrence.scheduled_date >= today:
            occurrence.cancel()
            cancelled.append(occurrence)

    taken = {
        (o.participant_id, o.scheduled_date)
        for o in existing
        if o.status is not OccurrenceStatus.CANCELLED
    }
    created = [
        o
        for o in plan_occurrences(goal_id, new_plan, participant_ids)
        if o.scheduled_date >= today and (o.participant_id, o.scheduled_date) not in taken
    ]
    return cancelled, created


def can_see_details(visibility: Visibility, owner_id: UUID, viewer_id: UUID) -> bool:
    """FR-09: teammates see a private goal only as a "Private" bar, never its title or proof."""
    return visibility is Visibility.TEAM or viewer_id == owner_id
