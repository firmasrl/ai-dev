"""Time-zone helpers.

Moments are stored in UTC. Rules about days and hours (the 00:05 missed check,
quiet hours, digests, "today") are decided in the user's own time zone, because
the two brothers may live in different zones (Stage 1, AT05).
"""

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.errors import RuleViolation


def zone(name: str) -> ZoneInfo:
    """The IANA time zone called `name`, e.g. "Europe/London"."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise RuleViolation(f"Unknown time zone: {name!r}.") from exc


def as_utc(moment: datetime) -> datetime:
    """`moment` in UTC. A naive datetime is a programming error, not a user error."""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("Times must carry a time zone (aware datetime).")
    return moment.astimezone(UTC)


def local_date(moment: datetime, tz: str) -> date:
    """The calendar day it is at `moment` in zone `tz`."""
    return as_utc(moment).astimezone(zone(tz)).date()


def local_time(moment: datetime, tz: str) -> time:
    """The wall-clock time at `moment` in zone `tz`."""
    return as_utc(moment).astimezone(zone(tz)).time()


def at_local(day: date, clock_time: time, tz: str) -> datetime:
    """The UTC moment when it is `clock_time` on `day` in zone `tz`."""
    return datetime.combine(day, clock_time, tzinfo=zone(tz)).astimezone(UTC)
