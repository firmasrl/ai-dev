"""Encouragement on a teammate's completed goal (FR-06, FR-12)."""

from uuid import UUID

from app.domain.errors import NotAllowed, RuleViolation
from app.domain.occurrence import OccurrenceStatus

TEXT_MAX_LENGTH = 280  # FR-06
VOICE_MAX_SECONDS = 60  # FR-12 (voice notes are left for Stage 3; the limit is kept here)


def clean_text_message(text: str) -> str:
    """The message as it will be stored: trimmed, 1-280 characters."""
    cleaned = text.strip()
    if not cleaned:
        raise RuleViolation("Write a message first.")
    if len(cleaned) > TEXT_MAX_LENGTH:
        raise RuleViolation(f"A message can have at most {TEXT_MAX_LENGTH} characters.")
    return cleaned


def check_voice_duration(seconds: int) -> None:
    if not 1 <= seconds <= VOICE_MAX_SECONDS:
        raise RuleViolation(f"A voice note lasts 1 to {VOICE_MAX_SECONDS} seconds.")


def check_can_encourage(status: OccurrenceStatus, owner_id: UUID, author_id: UUID) -> None:
    """FR-06 speaks of a *teammate's completed* goal: not your own, and only once it is done."""
    if author_id == owner_id:
        raise NotAllowed("Encouragement is for teammates' goals.")
    if status is not OccurrenceStatus.COMPLETED:
        raise RuleViolation("You can encourage a goal once it is completed.")
