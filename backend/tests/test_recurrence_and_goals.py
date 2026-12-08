"""UT-01 and UT-02: repeat rules and goal dates (FR-02), plus goal editing and privacy.

Techniques: equivalence partitioning (each repeat setting) and boundary values
(week boundaries, due date equal to / one day before the start date).
"""

from datetime import date
from uuid import uuid4

import pytest

from app.domain.errors import RuleViolation
from app.domain.goals import (
    GoalPlan,
    Visibility,
    can_see_details,
    plan_occurrences,
    replan_occurrences,
)
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus
from app.domain.recurrence import Frequency, RecurrenceRule

MON, TUE, WED, THU, FRI, SAT, SUN = range(7)


def d(day: int) -> date:
    return date(2026, 12, day)


# ---------------------------------------------------------------------- UT-01
def test_ut01_three_times_a_week_across_week_boundaries() -> None:
    # Thursday 3 Dec to Wednesday 16 Dec: a short week (4 days), a full week, a short week (3 days).
    days = RecurrenceRule.times_a_week(3).dates(d(3), d(16))

    assert days == [d(3), d(5), d(7), d(9), d(11), d(14), d(15)]


@pytest.mark.parametrize("count", range(1, 8))
def test_ut01_a_full_week_gets_exactly_the_count(count: int) -> None:
    days = RecurrenceRule.times_a_week(count).dates(d(7), d(13))  # Monday to Sunday

    assert len(days) == len(set(days)) == count


def test_ut01_chosen_weekdays_across_a_week_boundary() -> None:
    days = RecurrenceRule.on_weekdays(MON, THU).dates(d(3), d(14))

    assert days == [d(3), d(7), d(10), d(14)]


def test_daily_plans_every_day_and_once_plans_the_due_date() -> None:
    assert RecurrenceRule.daily().dates(d(7), d(9)) == [d(7), d(8), d(9)]
    assert RecurrenceRule.once().dates(d(7), d(13)) == [d(13)]


def test_weekday_mask_round_trip() -> None:
    rule = RecurrenceRule.on_weekdays(MON, THU)

    assert rule.weekdays_mask == 9
    assert RecurrenceRule.from_mask(9) == rule
    assert RecurrenceRule.from_mask(127).weekdays == frozenset(range(7))


@pytest.mark.parametrize("mask", [0, 128, -1])
def test_weekday_mask_out_of_range_is_rejected(mask: int) -> None:
    with pytest.raises(RuleViolation):
        RecurrenceRule.from_mask(mask)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"frequency": Frequency.TIMES_PER_WEEK, "times_per_week": 0},
        {"frequency": Frequency.TIMES_PER_WEEK, "times_per_week": 8},
        {"frequency": Frequency.TIMES_PER_WEEK},
        {"frequency": Frequency.WEEKDAYS},
        {"frequency": Frequency.WEEKDAYS, "weekdays": frozenset({7})},
        {"frequency": Frequency.DAILY, "times_per_week": 3},
        {"frequency": Frequency.ONCE, "weekdays": frozenset({MON})},
    ],
)
def test_invalid_repeat_settings_are_rejected(kwargs: dict) -> None:
    with pytest.raises(RuleViolation):
        RecurrenceRule(**kwargs)


# ---------------------------------------------------------------------- UT-02
def test_ut02_due_date_before_start_date_is_rejected() -> None:
    with pytest.raises(RuleViolation, match="due date"):
        GoalPlan("Gym", start_date=d(7), due_date=d(6))


def test_ut02_due_date_on_the_start_date_is_accepted() -> None:
    plan = GoalPlan("Gym", start_date=d(7), due_date=d(7))

    assert plan.occurrence_windows() == [(d(7), d(7))]


def test_ut02_the_rule_itself_also_refuses_reversed_dates() -> None:
    with pytest.raises(RuleViolation):
        RecurrenceRule.daily().dates(d(8), d(7))


@pytest.mark.parametrize(
    ("title", "ok"), [("", False), ("   ", False), ("a" * 80, True), ("a" * 81, False)]
)
def test_goal_title_is_1_to_80_characters(title: str, ok: bool) -> None:
    if ok:
        assert GoalPlan(title, d(7), d(7)).title == title
    else:
        with pytest.raises(RuleViolation):
            GoalPlan(title, d(7), d(7))


def test_goal_title_is_trimmed() -> None:
    assert GoalPlan("  Gym  ", d(7), d(7)).title == "Gym"


# ---------------------------------------------------------------------- occurrences
def test_shared_goal_plans_one_occurrence_per_participant_per_day() -> None:
    plan = GoalPlan("Run", d(7), d(9), rule=RecurrenceRule.daily())
    alex, sam = uuid4(), uuid4()

    occurrences = plan_occurrences(uuid4(), plan, [alex, sam])

    assert len(occurrences) == 6
    assert {o.participant_id for o in occurrences} == {alex, sam}
    assert all(o.status is OccurrenceStatus.PLANNED for o in occurrences)


def test_one_off_goal_may_be_done_any_day_from_start_to_due() -> None:
    plan = GoalPlan("Book the dentist", d(7), d(13))

    [occurrence] = plan_occurrences(uuid4(), plan, [uuid4()])

    assert (occurrence.available_from, occurrence.scheduled_date) == (d(7), d(13))


def test_a_goal_needs_a_participant() -> None:
    with pytest.raises(RuleViolation):
        plan_occurrences(uuid4(), GoalPlan("Gym", d(7), d(7)), [])


def test_editing_a_goal_replaces_future_planned_days_and_keeps_the_past() -> None:
    goal, owner = uuid4(), uuid4()
    existing = plan_occurrences(goal, GoalPlan("Gym", d(7), d(13), RecurrenceRule.daily()), [owner])
    existing[0].status = OccurrenceStatus.COMPLETED  # Monday 7th, done
    existing[1].status = OccurrenceStatus.MISSED  # Tuesday 8th, missed

    new_plan = GoalPlan("Gym", d(7), d(13), RecurrenceRule.on_weekdays(MON, WED, FRI))
    cancelled, created = replan_occurrences(goal, existing, new_plan, [owner], today=d(9))

    assert [o.scheduled_date for o in cancelled] == [d(9), d(10), d(11), d(12), d(13)]
    assert [o.scheduled_date for o in created] == [d(9), d(11)]
    assert existing[0].status is OccurrenceStatus.COMPLETED
    assert existing[1].status is OccurrenceStatus.MISSED


def test_editing_never_duplicates_a_day_that_is_already_done() -> None:
    goal, owner = uuid4(), uuid4()
    done_early = GoalOccurrence(goal, owner, d(13), available_from=d(7))
    done_early.status = OccurrenceStatus.COMPLETED

    cancelled, created = replan_occurrences(
        goal, [done_early], GoalPlan("Dentist", d(7), d(13)), [owner], today=d(9)
    )

    assert (cancelled, created) == ([], [])


# ---------------------------------------------------------------------- FR-09 privacy
def test_private_goal_details_are_visible_only_to_their_owner() -> None:
    owner, teammate = uuid4(), uuid4()

    assert can_see_details(Visibility.PRIVATE, owner, owner)
    assert not can_see_details(Visibility.PRIVATE, owner, teammate)
    assert can_see_details(Visibility.TEAM, owner, teammate)
