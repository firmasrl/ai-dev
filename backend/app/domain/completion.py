"""Completing an occurrence with proof (FR-04, FR-11, FR-17, NFR-05).

Proof rules are Strategy objects (Stage 1 section 4.4): the member chooses a level
in the proof form (FU-10), and `proof_policy_for(level)` returns the policy that
checks the evidence. A new level is one new class; `complete_occurrence` does not change.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID, uuid4

from app.domain.errors import DeadlinePassed, NotAllowed, RuleViolation
from app.domain.localtime import as_utc, local_date
from app.domain.occurrence import GoalOccurrence

NOTE_MAX_LENGTH = 500  # proofs.note_text
DEVICE_CLOCK_TOLERANCE = timedelta(minutes=5)  # completions: completed_at <= received_at + 5 min
OFFLINE_GRACE = timedelta(hours=72)  # FU-08: device time counts if it arrives within 72 h


class ProofLevel(StrEnum):
    NOTE_OR_PHOTO = "NOTE_OR_PHOTO"  # level 1
    PHOTO = "PHOTO"  # level 2
    STAMPED_PHOTO = "STAMPED_PHOTO"  # level 3: photo taken in the app, time-stamped


class ProofKind(StrEnum):
    NOTE = "NOTE"
    PHOTO = "PHOTO"


@dataclass(frozen=True, slots=True)
class Proof:
    kind: ProofKind
    note_text: str | None = None
    file_key: str | None = None
    captured_in_app: bool = False
    captured_at: datetime | None = None
    latitude: float | None = None  # optional, opt-in only
    longitude: float | None = None

    def __post_init__(self) -> None:
        if self.kind is ProofKind.NOTE:
            text = (self.note_text or "").strip()
            if not text:
                raise RuleViolation("A note proof needs some text.")
            if len(text) > NOTE_MAX_LENGTH:
                raise RuleViolation(f"A note can have at most {NOTE_MAX_LENGTH} characters.")
            if self.file_key is not None:
                raise RuleViolation("A note proof cannot carry a file.")
            object.__setattr__(self, "note_text", text)
        else:
            if not self.file_key:
                raise RuleViolation("A photo proof needs the uploaded photo.")
            if self.note_text is not None:
                raise RuleViolation("A photo proof cannot carry note text.")
        if self.captured_at is not None:
            object.__setattr__(self, "captured_at", as_utc(self.captured_at))
        if (self.latitude is None) != (self.longitude is None):
            raise RuleViolation("A location needs both latitude and longitude.")
        if (
            self.latitude is not None
            and self.longitude is not None
            and not (-90 <= self.latitude <= 90 and -180 <= self.longitude <= 180)
        ):
            raise RuleViolation("That location is not on Earth.")

    @classmethod
    def note(cls, text: str) -> "Proof":
        return cls(ProofKind.NOTE, note_text=text)

    @classmethod
    def photo(
        cls,
        file_key: str,
        *,
        captured_in_app: bool = False,
        captured_at: datetime | None = None,
    ) -> "Proof":
        return cls(
            ProofKind.PHOTO,
            file_key=file_key,
            captured_in_app=captured_in_app,
            captured_at=captured_at,
        )


# ---------------------------------------------------------------------- strategies
class ProofPolicy(Protocol):
    level: ProofLevel

    def check(self, proofs: Sequence[Proof], completed_at: datetime) -> None:
        """Raise RuleViolation if `proofs` are not enough for this level."""


class NoteOrPhotoPolicy:
    level = ProofLevel.NOTE_OR_PHOTO

    def check(self, proofs: Sequence[Proof], completed_at: datetime) -> None:
        if not proofs:
            raise RuleViolation("Add a note or a photo as proof.")


class PhotoPolicy:
    level = ProofLevel.PHOTO

    def check(self, proofs: Sequence[Proof], completed_at: datetime) -> None:
        if not any(p.kind is ProofKind.PHOTO for p in proofs):
            raise RuleViolation("This level needs a photo.")


class StampedPhotoPolicy:
    """Level 3: at least one photo taken with the in-app camera, with its capture time.

    ASSUMPTION (to confirm with the client): the capture time may not be later than
    the completion time (plus the 5-minute clock tolerance). The design does not
    say how OLD a stamped photo may be, so no lower limit is enforced yet.
    """

    level = ProofLevel.STAMPED_PHOTO

    def check(self, proofs: Sequence[Proof], completed_at: datetime) -> None:
        latest_allowed = as_utc(completed_at) + DEVICE_CLOCK_TOLERANCE
        if not any(
            p.kind is ProofKind.PHOTO
            and p.captured_in_app
            and p.captured_at is not None
            and p.captured_at <= latest_allowed
            for p in proofs
        ):
            raise RuleViolation("This level needs a photo taken in the app.")


_POLICIES: dict[ProofLevel, ProofPolicy] = {
    policy.level: policy for policy in (NoteOrPhotoPolicy(), PhotoPolicy(), StampedPhotoPolicy())
}


def proof_policy_for(level: ProofLevel) -> ProofPolicy:
    """ProofPolicyFactory from the Stage 1 class diagram."""
    return _POLICIES[ProofLevel(level)]


# ---------------------------------------------------------------------- completion
@dataclass(frozen=True, slots=True)
class Completion:
    occurrence_id: UUID
    completer_id: UUID
    level: ProofLevel
    proofs: tuple[Proof, ...]
    completed_at: datetime  # the time that counts (device time if it arrived within 72 h)
    received_at: datetime  # server time
    client_request_id: UUID  # created on the device; makes a repeated sync harmless (IT-02)
    id: UUID = field(default_factory=uuid4)


def effective_completion_time(device_completed_at: datetime, received_at: datetime) -> datetime:
    """FU-08: the phone's time counts if the completion arrives within 72 h; else arrival."""
    device, received = as_utc(device_completed_at), as_utc(received_at)
    if device > received + DEVICE_CLOCK_TOLERANCE:
        raise RuleViolation("The phone's clock is ahead of the server. Check the phone's time.")
    return device if received - device <= OFFLINE_GRACE else received


def complete_occurrence(
    occurrence: GoalOccurrence,
    *,
    completer_id: UUID,
    level: ProofLevel,
    proofs: Sequence[Proof],
    device_completed_at: datetime,
    received_at: datetime,
    owner_time_zone: str,
    client_request_id: UUID,
) -> Completion:
    """Check every completion rule, then mark the occurrence COMPLETED.

    Order: assignment (403) -> state (422) -> deadline (422) -> proof (422).
    Team membership is checked earlier, by AccessPolicy in the API layer.
    """
    if completer_id != occurrence.participant_id:
        raise NotAllowed("Only the member this goal is planned for can complete it.")
    occurrence.ensure_can_complete()

    counted_at = effective_completion_time(device_completed_at, received_at)
    day = local_date(counted_at, owner_time_zone)
    if day > occurrence.scheduled_date:
        raise DeadlinePassed("This day has ended. Plan a comeback instead.")
    if occurrence.available_from is not None and day < occurrence.available_from:
        raise RuleViolation("This goal is not due yet.")

    proof_policy_for(level).check(proofs, counted_at)

    occurrence.mark_completed()
    return Completion(
        occurrence_id=occurrence.id,
        completer_id=completer_id,
        level=ProofLevel(level),
        proofs=tuple(proofs),
        completed_at=counted_at,
        received_at=as_utc(received_at),
        client_request_id=client_request_id,
    )


def check_vouch(completion: Completion, voucher_id: UUID) -> None:
    """FR-17: a teammate can say "Seen it"; the completer cannot vouch for themself.

    Vouching twice is stopped by a UNIQUE constraint in the database (build step 3).
    """
    if voucher_id == completion.completer_id:
        raise NotAllowed("You cannot vouch for your own completion.")
