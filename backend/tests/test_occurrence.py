"""UT-06: GoalOccurrence states (Stage 1 Figure 11, FR-15).

Technique: white-box state-transition testing, plus boundary values for the
00:05 missed check in the owner's own time zone.
"""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from app.domain.errors import InvalidRescheduleDate, InvalidTransition, RuleViolation
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus

KYIV = "Europe/Kyiv"  # UTC+2 in December
DAY = date(2026, 12, 7)
S = OccurrenceStatus


def make(status: OccurrenceStatus = S.PLANNED) -> GoalOccurrence:
    return GoalOccurrence(
        goal_id=uuid4(), participant_id=uuid4(), scheduled_date=DAY, status=status
    )


def utc(day: int, hour: int, minute: int, second: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, second, tzinfo=UTC)


def test_ut06_missed_at_five_past_midnight_in_the_owners_zone() -> None:
    occurrence = make()

    assert occurrence.missed_at(KYIV) == utc(7, 22, 5)  # 00:05 on 8 Dec in Kyiv
    assert not occurrence.mark_missed_if_due(utc(7, 22, 4, 59), KYIV)
    assert occurrence.status is S.PLANNED
    assert occurrence.mark_missed_if_due(utc(7, 22, 5), KYIV)
    assert occurrence.status is S.MISSED


def test_ut06_the_same_moment_is_not_missed_further_west() -> None:
    # 22:05 UTC is 17:05 in New York: that member's day has not ended yet.
    assert not make().mark_missed_if_due(utc(7, 22, 5), "America/New_York")


@pytest.mark.parametrize("status", [S.COMPLETED, S.RESCHEDULED, S.CANCELLED])
def test_ut06_only_planned_or_missed_occurrences_can_be_completed(status) -> None:
    occurrence = make(status)

    with pytest.raises(InvalidTransition, match=status.lower()):
        occurrence.mark_completed()
    assert occurrence.status is status


@pytest.mark.parametrize("status", [S.PLANNED, S.MISSED])
def test_planned_and_missed_occurrences_can_be_completed(status) -> None:
    occurrence = make(status)

    occurrence.mark_completed()

    assert occurrence.status is S.COMPLETED


def test_a_completed_occurrence_is_never_marked_missed() -> None:
    occurrence = make(S.COMPLETED)

    assert not occurrence.mark_missed_if_due(utc(31, 0, 0), KYIV)
    assert occurrence.status is S.COMPLETED


@pytest.mark.parametrize("status", [S.COMPLETED, S.MISSED, S.RESCHEDULED, S.CANCELLED])
def test_only_planned_occurrences_can_be_cancelled(status) -> None:
    with pytest.raises(InvalidTransition):
        make(status).cancel()


def test_comeback_creates_a_new_planned_occurrence() -> None:
    missed = make(S.MISSED)

    comeback = missed.reschedule(date(2026, 12, 9), now=utc(8, 9, 0), tz=KYIV)

    assert missed.status is S.RESCHEDULED
    assert comeback.status is S.PLANNED
    assert comeback.scheduled_date == date(2026, 12, 9)
    assert comeback.rescheduled_from_id == missed.id
    assert (comeback.goal_id, comeback.participant_id) == (missed.goal_id, missed.participant_id)


def test_comeback_today_is_allowed() -> None:
    comeback = make(S.MISSED).reschedule(date(2026, 12, 8), now=utc(8, 9, 0), tz=KYIV)

    assert comeback.scheduled_date == date(2026, 12, 8)


def test_comeback_in_the_past_offers_today_instead() -> None:
    missed = make(S.MISSED)

    with pytest.raises(InvalidRescheduleDate) as refused:
        missed.reschedule(date(2026, 12, 7), now=utc(8, 9, 0), tz=KYIV)

    assert refused.value.next_valid_date == date(2026, 12, 8)
    assert missed.status is S.MISSED


def test_only_a_missed_occurrence_can_be_rescheduled() -> None:
    with pytest.raises(InvalidTransition):
        make(S.PLANNED).reschedule(date(2026, 12, 9), now=utc(8, 9, 0), tz=KYIV)


def test_an_occurrence_cannot_open_after_its_own_day() -> None:
    with pytest.raises(RuleViolation):
        GoalOccurrence(uuid4(), uuid4(), DAY, available_from=date(2026, 12, 8))
