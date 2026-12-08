"""RecurrenceRule: turns a goal's repeat setting into the days it is planned (FR-02).

The four settings match the `goals.frequency` column of the Stage 1 data design:
ONCE, DAILY, TIMES_PER_WEEK (1-7) and WEEKDAYS (stored as one number, one bit
per day: Monday = 1, Tuesday = 2, ... Sunday = 64, so 1-127).
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from itertools import groupby

from app.domain.errors import RuleViolation

ALL_WEEKDAYS = frozenset(range(7))  # date.weekday(): Monday = 0 ... Sunday = 6


class Frequency(StrEnum):
    ONCE = "ONCE"
    DAILY = "DAILY"
    TIMES_PER_WEEK = "TIMES_PER_WEEK"
    WEEKDAYS = "WEEKDAYS"


@dataclass(frozen=True, slots=True)
class RecurrenceRule:
    frequency: Frequency
    times_per_week: int | None = None
    weekdays: frozenset[int] = frozenset()

    def __post_init__(self) -> None:
        if self.frequency is Frequency.TIMES_PER_WEEK:
            if self.times_per_week is None or not 1 <= self.times_per_week <= 7:
                raise RuleViolation("Choose between 1 and 7 times per week.")
        elif self.times_per_week is not None:
            raise RuleViolation("Only the 'times per week' setting takes a count.")

        if self.frequency is Frequency.WEEKDAYS:
            if not self.weekdays or not self.weekdays <= ALL_WEEKDAYS:
                raise RuleViolation("Choose at least one weekday.")
        elif self.weekdays:
            raise RuleViolation("Only the 'chosen weekdays' setting takes weekdays.")

    # ------------------------------------------------------------------ constructors
    @classmethod
    def once(cls) -> "RecurrenceRule":
        return cls(Frequency.ONCE)

    @classmethod
    def daily(cls) -> "RecurrenceRule":
        return cls(Frequency.DAILY)

    @classmethod
    def times_a_week(cls, count: int) -> "RecurrenceRule":
        return cls(Frequency.TIMES_PER_WEEK, times_per_week=count)

    @classmethod
    def on_weekdays(cls, *days: int) -> "RecurrenceRule":
        return cls(Frequency.WEEKDAYS, weekdays=frozenset(days))

    @classmethod
    def from_mask(cls, mask: int) -> "RecurrenceRule":
        """Rebuild a WEEKDAYS rule from the database's bit mask (1-127)."""
        if not 1 <= mask <= 127:
            raise RuleViolation("Choose at least one weekday.")
        return cls.on_weekdays(*(day for day in range(7) if mask & (1 << day)))

    @property
    def weekdays_mask(self) -> int:
        """The chosen weekdays as the database stores them (0 when not WEEKDAYS)."""
        return sum(1 << day for day in self.weekdays)

    # ------------------------------------------------------------------ planning
    def dates(self, start: date, due: date) -> list[date]:
        """The days this rule plans between `start` and `due` (both included)."""
        if due < start:
            raise RuleViolation("The due date cannot be before the start date.")

        days = [start + timedelta(days=n) for n in range((due - start).days + 1)]
        match self.frequency:
            case Frequency.ONCE:
                return [due]
            case Frequency.DAILY:
                return days
            case Frequency.WEEKDAYS:
                return [day for day in days if day.weekday() in self.weekdays]
            case Frequency.TIMES_PER_WEEK:
                return self._spread_per_week(days)

    def _spread_per_week(self, days: list[date]) -> list[date]:
        """Plan `times_per_week` days in each Monday-Sunday week, spread out evenly.

        ASSUMPTION (not in the Stage 1 design, to confirm with the client): a week
        that is cut short by the start or due date gets a share of the count, rounded
        up. "3 times per week" starting on a Thursday (4 days left) plans
        ceil(3 * 4 / 7) = 2 days that week, not 3 days in a row.
        """
        per_week = self.times_per_week or 0  # never 0: __post_init__ checks 1-7
        planned: list[date] = []
        for _, week_iter in groupby(days, key=lambda d: d.isocalendar()[:2]):
            week = list(week_iter)
            count = -(-per_week * len(week) // 7)  # ceiling division
            planned.extend(week[(i * len(week)) // count] for i in range(count))
        return planned
