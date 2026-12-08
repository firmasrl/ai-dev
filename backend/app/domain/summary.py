"""Weekly summary: completion rates, team target, private consistency count (FR-07, FR-14).

No points, rankings or winner (FR-10 is Won't): members are listed alphabetically.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.domain.occurrence import GoalOccurrence, OccurrenceStatus

CONSISTENCY_THRESHOLD = 0.70  # FU-01: a "consistency week" is one at 70% or more

# A rescheduled occurrence is replaced by its comeback, and a cancelled one was never due,
# so neither counts as planned.
_NOT_PLANNED = frozenset({OccurrenceStatus.RESCHEDULED, OccurrenceStatus.CANCELLED})


@dataclass(frozen=True, slots=True)
class WeekCount:
    planned: int
    completed: int

    @property
    def rate(self) -> float | None:
        """Completed / planned, or None for a week with nothing planned."""
        return None if self.planned == 0 else self.completed / self.planned


def count_week(occurrences: Iterable[GoalOccurrence]) -> WeekCount:
    counted = [o for o in occurrences if o.status not in _NOT_PLANNED]
    return WeekCount(
        planned=len(counted),
        completed=sum(o.status is OccurrenceStatus.COMPLETED for o in counted),
    )


@dataclass(frozen=True, slots=True)
class MemberRow:
    display_name: str
    week: WeekCount


def summary_rows(rows: Iterable[MemberRow]) -> list[MemberRow]:
    """Alphabetical order, never by score."""
    return sorted(rows, key=lambda row: row.display_name.casefold())


@dataclass(frozen=True, slots=True)
class TargetProgress:
    completions: int
    target: int | None

    @property
    def reached(self) -> bool:
        return self.target is not None and self.completions >= self.target


def consistency_weeks(weeks: Iterable[WeekCount]) -> int:
    """FU-01: weeks at 70% or more. Shown only to the member themself, never compared."""
    return sum(1 for week in weeks if week.rate is not None and week.rate >= CONSISTENCY_THRESHOLD)
