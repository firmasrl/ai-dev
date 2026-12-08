"""When to notify (FR-05, FR-08, FR-16, NFR-03; Stage 1 UC-13 and Figure 10).

NotificationService decides *what* goes out and when it is planned for;
the worker asks `decide_delivery` at sending time whether to send now, wait
for the end of quiet hours, or merge the item into the next digest.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import StrEnum

from app.domain.errors import RuleViolation
from app.domain.localtime import as_utc, at_local, local_date, local_time, zone

DAILY_MAX_LIMIT = 20  # Table 12: notification_preferences.daily_max CHECK 1-20


class NotificationKind(StrEnum):
    MESSAGE = "MESSAGE"  # EncouragementSent: always live (FU-12 "messages delivered at once")
    MOVE = "MOVE"  # GoalCompleted / relay baton: live only if the member turned live moves on


class Decision(StrEnum):
    SEND = "SEND"
    DELAY = "DELAY"  # inside quiet hours: wait until they end (UC-13 A1)
    MERGE = "MERGE"  # daily maximum reached: goes into the next digest (UC-13 A2)


@dataclass(frozen=True, slots=True)
class Delivery:
    decision: Decision
    at: datetime  # when to send (SEND: now; DELAY: end of quiet hours; MERGE: next digest)


@dataclass(frozen=True, slots=True)
class NotificationPreferences:
    """FR-16 defaults (FU-12).

    Quiet 22:00-08:00, at most 4 a day, digests at 08:00 and 20:00, live moves off.
    """

    time_zone: str = "UTC"  # replaced by the zone the device reports at sign-up
    quiet_start: time = time(22, 0)
    quiet_end: time = time(8, 0)
    daily_max: int = 4
    morning_digest: time = time(8, 0)
    evening_digest: time = time(20, 0)
    live_moves: bool = False

    def __post_init__(self) -> None:
        zone(self.time_zone)  # raises RuleViolation for an unknown zone
        if not 1 <= self.daily_max <= DAILY_MAX_LIMIT:
            raise RuleViolation(f"The daily maximum is 1 to {DAILY_MAX_LIMIT} notifications.")
        if self.morning_digest >= self.evening_digest:
            raise RuleViolation("The morning digest must come before the evening digest.")

    # ------------------------------------------------------------------ quiet hours
    def in_quiet_hours(self, moment: datetime) -> bool:
        """True during quiet hours in the member's own zone. Handles windows past midnight."""
        start, end, now = self.quiet_start, self.quiet_end, local_time(moment, self.time_zone)
        if start == end:
            return False  # no quiet hours
        if start < end:
            return start <= now < end
        return now >= start or now < end

    def quiet_hours_end(self, moment: datetime) -> datetime:
        """The first moment at or after `moment` that is outside quiet hours."""
        if not self.in_quiet_hours(moment):
            return as_utc(moment)
        day = local_date(moment, self.time_zone)
        if local_time(moment, self.time_zone) >= self.quiet_end:
            day += timedelta(days=1)  # evening part of a window that ends tomorrow morning
        return at_local(day, self.quiet_end, self.time_zone)

    # ------------------------------------------------------------------ digests
    def next_digest(self, moment: datetime) -> datetime:
        """The next morning or evening digest strictly after `moment`."""
        moment = as_utc(moment)
        day = local_date(moment, self.time_zone)
        for offset in (0, 1):
            for at in (self.morning_digest, self.evening_digest):
                candidate = at_local(day + timedelta(days=offset), at, self.time_zone)
                if candidate > moment:
                    return candidate
        raise AssertionError("unreachable: tomorrow's morning digest is always later")

    def next_evening_digest(self, moment: datetime) -> datetime:
        moment = as_utc(moment)
        day = local_date(moment, self.time_zone)
        candidate = at_local(day, self.evening_digest, self.time_zone)
        if candidate <= moment:
            candidate = at_local(day + timedelta(days=1), self.evening_digest, self.time_zone)
        return candidate


def plan_notification(
    kind: NotificationKind, prefs: NotificationPreferences, now: datetime
) -> datetime:
    """When a new notification is planned for (UC-13 step 2)."""
    if kind is NotificationKind.MESSAGE or prefs.live_moves:
        return as_utc(now)
    return prefs.next_evening_digest(now)  # FU-12: teammates' completions in the evening digest


def decide_delivery(
    prefs: NotificationPreferences, now: datetime, delivered_today: int
) -> Delivery:
    """The worker's check before sending (UC-13 step 3, NFR-03).

    `delivered_today` counts everything already sent to this member on their own
    local calendar day, digests included, so the daily maximum is never exceeded.
    ASSUMPTION (to confirm): a digest that would go over the maximum is itself merged
    into the following digest, rather than being allowed as an extra notification.
    """
    if prefs.in_quiet_hours(now):
        return Delivery(Decision.DELAY, prefs.quiet_hours_end(now))
    if delivered_today >= prefs.daily_max:
        return Delivery(Decision.MERGE, prefs.next_digest(now))
    return Delivery(Decision.SEND, as_utc(now))
