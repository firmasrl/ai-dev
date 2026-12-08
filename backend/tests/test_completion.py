"""UT-08 and the completion rules (FR-04, FR-11, NFR-05, FU-08; Stage 1 Figures 7-8).

Technique: boundary values on time (72 h, 5-minute clock tolerance, local
midnight) with fixed times, and equivalence partitioning for who may complete.
"""

from datetime import date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.domain.completion import Proof, ProofLevel, check_vouch, complete_occurrence
from app.domain.errors import DeadlinePassed, InvalidTransition, NotAllowed, RuleViolation
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus

KYIV = "Europe/Kyiv"
DAY = date(2026, 12, 7)
DEVICE = datetime(2026, 12, 7, 18, 0, tzinfo=ZoneInfo(KYIV))  # 18:00 on the occurrence's day
OWNER = uuid4()


def occurrence(status=OccurrenceStatus.PLANNED, **kwargs) -> GoalOccurrence:
    return GoalOccurrence(
        goal_id=uuid4(), participant_id=OWNER, scheduled_date=DAY, status=status, **kwargs
    )


def complete(target, device, received, *, completer=OWNER, proofs=None):
    return complete_occurrence(
        target,
        completer_id=completer,
        level=ProofLevel.NOTE_OR_PHOTO,
        proofs=[Proof.note("Gym done")] if proofs is None else proofs,
        device_completed_at=device,
        received_at=received,
        owner_time_zone=KYIV,
        client_request_id=uuid4(),
    )


def test_online_completion_on_its_own_day() -> None:
    target = occurrence()

    completion = complete(target, DEVICE, DEVICE + timedelta(seconds=2))

    assert target.status is OccurrenceStatus.COMPLETED
    assert completion.completed_at == DEVICE
    assert completion.occurrence_id == target.id
    assert completion.level is ProofLevel.NOTE_OR_PHOTO


def test_ut08_offline_completion_arriving_after_exactly_72_hours_keeps_device_time() -> None:
    target = occurrence(OccurrenceStatus.MISSED)  # the server marked it missed while offline

    completion = complete(target, DEVICE, DEVICE + timedelta(hours=72))

    assert completion.completed_at == DEVICE
    assert target.status is OccurrenceStatus.COMPLETED


def test_ut08_offline_completion_older_than_72_hours_is_refused() -> None:
    target = occurrence(OccurrenceStatus.MISSED)

    with pytest.raises(DeadlinePassed):
        complete(target, DEVICE, DEVICE + timedelta(hours=72, seconds=1))
    assert target.status is OccurrenceStatus.MISSED


@pytest.mark.parametrize(
    ("ahead", "accepted"), [(timedelta(minutes=5), True), (timedelta(minutes=5, seconds=1), False)]
)
def test_a_phone_clock_more_than_5_minutes_ahead_is_refused(ahead, accepted) -> None:
    target = occurrence()

    if accepted:
        complete(target, DEVICE, DEVICE - ahead)
    else:
        with pytest.raises(RuleViolation, match="clock"):
            complete(target, DEVICE, DEVICE - ahead)


@pytest.mark.parametrize(
    ("local_time", "accepted"),
    [((7, 23, 59, 59), True), ((8, 0, 0, 0), False)],
)
def test_the_day_ends_at_local_midnight(local_time, accepted) -> None:
    day, hour, minute, second = local_time
    now = datetime(2026, 12, day, hour, minute, second, tzinfo=ZoneInfo(KYIV))
    target = occurrence()

    if accepted:
        complete(target, now, now)
    else:
        with pytest.raises(DeadlinePassed):
            complete(target, now, now)


def test_only_the_assigned_member_can_complete() -> None:
    target = occurrence()

    with pytest.raises(NotAllowed):
        complete(target, DEVICE, DEVICE, completer=uuid4())
    assert target.status is OccurrenceStatus.PLANNED


def test_a_cancelled_occurrence_cannot_be_completed() -> None:
    with pytest.raises(InvalidTransition):
        complete(occurrence(OccurrenceStatus.CANCELLED), DEVICE, DEVICE)


def test_missing_proof_is_refused_and_nothing_changes() -> None:
    target = occurrence()

    with pytest.raises(RuleViolation):
        complete(target, DEVICE, DEVICE, proofs=[])
    assert target.status is OccurrenceStatus.PLANNED


def test_a_one_off_goal_can_be_done_early_but_not_before_it_starts() -> None:
    early = GoalOccurrence(uuid4(), OWNER, date(2026, 12, 13), available_from=DAY)
    complete(early, DEVICE, DEVICE)
    assert early.status is OccurrenceStatus.COMPLETED

    not_yet = GoalOccurrence(uuid4(), OWNER, date(2026, 12, 13), available_from=date(2026, 12, 8))
    with pytest.raises(RuleViolation, match="not due yet"):
        complete(not_yet, DEVICE, DEVICE)


def test_a_teammate_can_vouch_but_not_the_completer() -> None:
    completion = complete(occurrence(), DEVICE, DEVICE)

    check_vouch(completion, uuid4())
    with pytest.raises(NotAllowed):
        check_vouch(completion, OWNER)
