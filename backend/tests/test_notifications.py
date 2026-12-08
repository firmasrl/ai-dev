"""UT-05: quiet hours, daily maximum and digests (NFR-03, FR-16, FU-12).

Technique: boundary values with a fixed time, in a zone that is not UTC
(Kyiv is UTC+2 in December), so the local-time conversion is tested too.
"""

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.domain.errors import RuleViolation
from app.domain.localtime import as_utc, zone
from app.domain.notifications import (
    Decision,
    NotificationKind,
    NotificationPreferences,
    decide_delivery,
    plan_notification,
)

KYIV = "Europe/Kyiv"
PREFS = NotificationPreferences(time_zone=KYIV)  # defaults: quiet 22:00-08:00, max 4


def kyiv(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, second, tzinfo=ZoneInfo(KYIV))


@pytest.mark.parametrize(
    ("moment", "quiet"),
    [
        (kyiv(7, 21, 59, 59), False),
        (kyiv(7, 22, 0, 0), True),
        (kyiv(8, 3, 0, 0), True),
        (kyiv(8, 7, 59, 59), True),
        (kyiv(8, 8, 0, 0), False),
        (kyiv(8, 12, 0, 0), False),
    ],
)
def test_ut05_quiet_hours_run_past_midnight(moment: datetime, quiet: bool) -> None:
    assert PREFS.in_quiet_hours(moment) is quiet


def test_ut05_late_evening_waits_until_eight_next_morning() -> None:
    delivery = decide_delivery(PREFS, kyiv(7, 23, 30), delivered_today=0)

    assert delivery.decision is Decision.DELAY
    assert delivery.at == kyiv(8, 8, 0)


def test_ut05_early_morning_waits_until_eight_the_same_day() -> None:
    delivery = decide_delivery(PREFS, kyiv(8, 6, 0), delivered_today=0)

    assert (delivery.decision, delivery.at) == (Decision.DELAY, kyiv(8, 8, 0))


@pytest.mark.parametrize(("already_sent", "decision"), [(3, Decision.SEND), (4, Decision.MERGE)])
def test_ut05_the_fifth_notification_of_the_day_goes_to_the_digest(
    already_sent: int, decision: Decision
) -> None:
    delivery = decide_delivery(PREFS, kyiv(8, 12, 0), delivered_today=already_sent)

    assert delivery.decision is decision
    expected_at = kyiv(8, 12, 0) if decision is Decision.SEND else kyiv(8, 20, 0)
    assert delivery.at == expected_at


def test_merging_after_the_evening_digest_goes_to_next_morning() -> None:
    delivery = decide_delivery(PREFS, kyiv(8, 21, 0), delivered_today=4)

    assert (delivery.decision, delivery.at) == (Decision.MERGE, kyiv(9, 8, 0))


def test_messages_go_live_and_moves_wait_for_the_evening_digest() -> None:
    noon = kyiv(8, 12, 0)

    assert plan_notification(NotificationKind.MESSAGE, PREFS, noon) == noon
    assert plan_notification(NotificationKind.MOVE, PREFS, noon) == kyiv(8, 20, 0)
    assert plan_notification(NotificationKind.MOVE, PREFS, kyiv(8, 20, 30)) == kyiv(9, 20, 0)


def test_live_moves_on_sends_completions_at_once() -> None:
    prefs = NotificationPreferences(time_zone=KYIV, live_moves=True)

    assert plan_notification(NotificationKind.MOVE, prefs, kyiv(8, 12, 0)) == kyiv(8, 12, 0)


def test_quiet_hours_within_one_day() -> None:
    prefs = NotificationPreferences(time_zone=KYIV, quiet_start=time(13), quiet_end=time(15))

    assert prefs.in_quiet_hours(kyiv(8, 14, 0))
    assert not prefs.in_quiet_hours(kyiv(8, 15, 0))
    assert prefs.quiet_hours_end(kyiv(8, 14, 0)) == kyiv(8, 15, 0)
    assert prefs.quiet_hours_end(kyiv(8, 16, 0)) == kyiv(8, 16, 0)


def test_equal_start_and_end_means_no_quiet_hours() -> None:
    prefs = NotificationPreferences(time_zone=KYIV, quiet_start=time(0), quiet_end=time(0))

    assert not prefs.in_quiet_hours(kyiv(8, 3, 0))


def test_next_digest_is_the_next_of_morning_or_evening() -> None:
    assert PREFS.next_digest(kyiv(8, 7, 0)) == kyiv(8, 8, 0)
    assert PREFS.next_digest(kyiv(8, 8, 0)) == kyiv(8, 20, 0)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"time_zone": "Mars/Olympus_Mons"},
        {"daily_max": 0},
        {"daily_max": 21},  # Table 12: CHECK daily_max BETWEEN 1 AND 20
        {"morning_digest": time(20), "evening_digest": time(8)},
    ],
)
def test_preferences_are_checked(kwargs: dict) -> None:
    with pytest.raises(RuleViolation):
        NotificationPreferences(**kwargs)


def test_time_helpers_refuse_naive_times_and_unknown_zones() -> None:
    with pytest.raises(ValueError, match="time zone"):
        as_utc(datetime(2026, 12, 8, 12, 0))  # naive on purpose
    with pytest.raises(RuleViolation):
        zone("../etc/passwd")
    assert as_utc(kyiv(8, 12, 0)) == datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
