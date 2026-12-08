"""UT-03: encouragement messages (FR-06). Technique: boundary values (0, 1, 280, 281 characters)."""

from uuid import uuid4

import pytest

from app.domain.encouragement import (
    check_can_encourage,
    check_voice_duration,
    clean_text_message,
)
from app.domain.errors import NotAllowed, RuleViolation
from app.domain.occurrence import OccurrenceStatus


@pytest.mark.parametrize("text", ["a", "a" * 280, "  " + "a" * 280 + "  "])
def test_ut03_messages_of_1_to_280_characters_are_accepted(text: str) -> None:
    assert clean_text_message(text) == text.strip()


@pytest.mark.parametrize("text", ["", "   ", "a" * 281])
def test_ut03_empty_and_281_character_messages_are_rejected(text: str) -> None:
    with pytest.raises(RuleViolation):
        clean_text_message(text)


@pytest.mark.parametrize(("seconds", "ok"), [(0, False), (1, True), (60, True), (61, False)])
def test_voice_note_lasts_1_to_60_seconds(seconds: int, ok: bool) -> None:
    if ok:
        check_voice_duration(seconds)
    else:
        with pytest.raises(RuleViolation):
            check_voice_duration(seconds)


def test_encouragement_is_for_a_teammates_completed_goal() -> None:
    owner, teammate = uuid4(), uuid4()

    check_can_encourage(OccurrenceStatus.COMPLETED, owner, teammate)  # allowed
    with pytest.raises(NotAllowed):
        check_can_encourage(OccurrenceStatus.COMPLETED, owner, owner)
    with pytest.raises(RuleViolation):
        check_can_encourage(OccurrenceStatus.PLANNED, owner, teammate)
