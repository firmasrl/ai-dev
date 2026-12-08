"""Weekly summary rules (FR-07, FR-14, FU-01) and the Clock adapter."""

from datetime import UTC, date, timedelta
from uuid import uuid4

import pytest

from app.adapters.clock import SystemClock
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus
from app.domain.summary import (
    MemberRow,
    TargetProgress,
    WeekCount,
    consistency_weeks,
    count_week,
    summary_rows,
)

S = OccurrenceStatus


def with_status(status: OccurrenceStatus) -> GoalOccurrence:
    return GoalOccurrence(uuid4(), uuid4(), date(2026, 12, 7), status=status)


def test_rescheduled_and_cancelled_occurrences_are_not_counted_as_planned() -> None:
    statuses = [S.COMPLETED, S.COMPLETED, S.MISSED, S.PLANNED, S.RESCHEDULED, S.CANCELLED]

    week = count_week(with_status(s) for s in statuses)

    assert (week.planned, week.completed, week.rate) == (4, 2, 0.5)


def test_a_week_with_nothing_planned_has_no_rate() -> None:
    assert WeekCount(planned=0, completed=0).rate is None


def test_members_are_listed_alphabetically_never_by_score() -> None:
    rows = [
        MemberRow("Zed", WeekCount(4, 4)),
        MemberRow("alex", WeekCount(4, 1)),
        MemberRow("Bea", WeekCount(4, 2)),
    ]

    assert [r.display_name for r in summary_rows(rows)] == ["alex", "Bea", "Zed"]


@pytest.mark.parametrize(
    ("completions", "target", "reached"), [(5, 5, True), (4, 5, False), (10, None, False)]
)
def test_team_target_progress(completions: int, target: int | None, reached: bool) -> None:
    assert TargetProgress(completions, target).reached is reached


def test_consistency_weeks_count_weeks_at_70_percent_or_more() -> None:
    weeks = [WeekCount(10, 7), WeekCount(100, 69), WeekCount(0, 0), WeekCount(3, 3)]

    assert consistency_weeks(weeks) == 2


def test_system_clock_gives_aware_utc_and_the_fixed_clock_moves_only_when_told(clock) -> None:
    assert SystemClock().now().tzinfo is UTC

    start = clock.now()
    assert clock.now() == start
    assert clock.advance(timedelta(hours=1)) == start + timedelta(hours=1)
