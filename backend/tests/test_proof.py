"""UT-07: proof levels (FR-11, FU-10) and the proof itself.

Technique: equivalence partitioning - for each level, one class of evidence that
must pass and one that must fail; boundary values for the stamped-photo time.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.completion import Proof, ProofKind, ProofLevel, proof_policy_for
from app.domain.errors import RuleViolation

NOW = datetime(2026, 12, 7, 18, 0, tzinfo=UTC)
NOTE = Proof.note("Ran 5 km")
PHOTO = Proof.photo("proofs/run.jpg")
STAMPED = Proof.photo(
    "proofs/run.jpg", captured_in_app=True, captured_at=NOW - timedelta(minutes=1)
)
L = ProofLevel


@pytest.mark.parametrize(
    ("level", "proofs", "accepted"),
    [
        (L.NOTE_OR_PHOTO, [NOTE], True),
        (L.NOTE_OR_PHOTO, [PHOTO], True),
        (L.NOTE_OR_PHOTO, [], False),
        (L.PHOTO, [PHOTO], True),
        (L.PHOTO, [NOTE, PHOTO], True),
        (L.PHOTO, [NOTE], False),
        (L.PHOTO, [], False),
        (L.STAMPED_PHOTO, [STAMPED], True),
        (L.STAMPED_PHOTO, [PHOTO], False),
        (L.STAMPED_PHOTO, [NOTE], False),
    ],
)
def test_ut07_each_level_accepts_and_rejects_the_right_evidence(level, proofs, accepted) -> None:
    policy = proof_policy_for(level)

    if accepted:
        policy.check(proofs, NOW)
    else:
        with pytest.raises(RuleViolation):
            policy.check(proofs, NOW)


@pytest.mark.parametrize(("minutes_after", "accepted"), [(5, True), (6, False)])
def test_ut07_a_stamped_photo_cannot_be_taken_after_the_completion(minutes_after, accepted) -> None:
    photo = Proof.photo(
        "proofs/run.jpg", captured_in_app=True, captured_at=NOW + timedelta(minutes=minutes_after)
    )
    policy = proof_policy_for(L.STAMPED_PHOTO)

    if accepted:
        policy.check([photo], NOW)
    else:
        with pytest.raises(RuleViolation):
            policy.check([photo], NOW)


def test_the_level_can_be_given_as_text() -> None:
    assert proof_policy_for("PHOTO").level is L.PHOTO  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"kind": ProofKind.NOTE, "note_text": ""},
        {"kind": ProofKind.NOTE, "note_text": "   "},
        {"kind": ProofKind.NOTE, "note_text": "a" * 501},
        {"kind": ProofKind.NOTE, "note_text": "ok", "file_key": "x.jpg"},
        {"kind": ProofKind.PHOTO},
        {"kind": ProofKind.PHOTO, "file_key": "x.jpg", "note_text": "hi"},
        {"kind": ProofKind.PHOTO, "file_key": "x.jpg", "latitude": 51.5},
        {"kind": ProofKind.PHOTO, "file_key": "x.jpg", "latitude": 91.0, "longitude": 0.0},
        {"kind": ProofKind.PHOTO, "file_key": "x.jpg", "latitude": 0.0, "longitude": -181.0},
    ],
)
def test_invalid_proofs_are_rejected(kwargs: dict) -> None:
    with pytest.raises(RuleViolation):
        Proof(**kwargs)


def test_a_note_of_500_characters_is_kept_trimmed() -> None:
    assert Proof.note("  " + "a" * 500 + " ").note_text == "a" * 500


def test_a_location_is_optional_but_complete() -> None:
    proof = Proof(ProofKind.PHOTO, file_key="x.jpg", latitude=51.50735, longitude=-0.12776)

    assert (proof.latitude, proof.longitude) == (51.50735, -0.12776)
