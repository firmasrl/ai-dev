"""GoalOccurrence: one planned session of a goal for one member on one day.

Its states and the allowed changes follow the Stage 1 state machine (Figure 11):

    PLANNED  --complete-->        COMPLETED
    PLANNED  --00:05 next day-->  MISSED
    MISSED   --late offline sync, device time before the deadline--> COMPLETED
    MISSED   --comeback plan-->   RESCHEDULED  (and a new PLANNED occurrence)
    PLANNED  --goal edited-->     CANCELLED

The occurrence refuses every other change ("encapsulation", Stage 1 section 4.4).
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from app.domain.errors import InvalidRescheduleDate, InvalidTransition, RuleViolation
from app.domain.localtime import as_utc, at_local, local_date

MISSED_CHECK_TIME = time(0, 5)  # FR-15: missed at 00:05 the next day, owner's time zone


class OccurrenceStatus(StrEnum):
    PLANNED = "PLANNED"
    COMPLETED = "COMPLETED"
    MISSED = "MISSED"
    RESCHEDULED = "RESCHEDULED"
    CANCELLED = "CANCELLED"


COMPLETABLE = frozenset({OccurrenceStatus.PLANNED, OccurrenceStatus.MISSED})


@dataclass(slots=True)
class GoalOccurrence:
    goal_id: UUID
    participant_id: UUID
    scheduled_date: date
    # First day it may be completed. Equal to scheduled_date for repeating goals;
    # the goal's start date for a one-off goal, which may be done any day up to its due date.
    available_from: date | None = None
    status: OccurrenceStatus = OccurrenceStatus.PLANNED
    rescheduled_from_id: UUID | None = None
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.available_from is None:
            self.available_from = self.scheduled_date
        if self.available_from > self.scheduled_date:
            raise RuleViolation("An occurrence cannot start after its own day.")

    # ------------------------------------------------------------------ missed (FR-15)
    def missed_at(self, tz: str) -> datetime:
        """When this occurrence counts as missed: 00:05 the next day in the owner's zone."""
        return at_local(self.scheduled_date + timedelta(days=1), MISSED_CHECK_TIME, tz)

    def mark_missed_if_due(self, now: datetime, tz: str) -> bool:
        """Mark a PLANNED occurrence MISSED once its check time has come. True if changed."""
        if self.status is OccurrenceStatus.PLANNED and as_utc(now) >= self.missed_at(tz):
            self.status = OccurrenceStatus.MISSED
            return True
        return False

    # ------------------------------------------------------------------ completion
    def ensure_can_complete(self) -> None:
        if self.status not in COMPLETABLE:
            raise InvalidTransition(f"A {self.status.lower()} occurrence cannot be completed.")

    def mark_completed(self) -> None:
        """Called by `complete_occurrence` after the deadline and proof checks pass."""
        self.ensure_can_complete()
        self.status = OccurrenceStatus.COMPLETED

    # ------------------------------------------------------------------ goal edited
    def cancel(self) -> None:
        if self.status is not OccurrenceStatus.PLANNED:
            raise InvalidTransition(f"A {self.status.lower()} occurrence cannot be cancelled.")
        self.status = OccurrenceStatus.CANCELLED

    # ------------------------------------------------------------------ comeback (IP-03)
    def reschedule(self, new_date: date, now: datetime, tz: str) -> "GoalOccurrence":
        """Comeback plan for a MISSED occurrence (Figure 18).

        Creates a new PLANNED occurrence on `new_date` and marks this one RESCHEDULED.
        A date before today (owner's zone) is refused, offering today instead.
        """
        if self.status is not OccurrenceStatus.MISSED:
            raise InvalidTransition("Only a missed occurrence can be rescheduled.")
        today = local_date(now, tz)
        if new_date < today:
            raise InvalidRescheduleDate("Choose today or a later day.", next_valid_date=today)
        self.status = OccurrenceStatus.RESCHEDULED
        return GoalOccurrence(
            goal_id=self.goal_id,
            participant_id=self.participant_id,
            scheduled_date=new_date,
            rescheduled_from_id=self.id,
        )
