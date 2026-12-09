"""Completing with proof, and encouragement (contract §3.12-3.13; FR-04, FR-06, FR-11, NFR-05)."""

from dataclasses import replace
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Response, UploadFile, status
from pydantic import AwareDatetime
from sqlalchemy.exc import IntegrityError

from app.api.deps import ClockDep, CurrentUser, Db, FilesDep, ReposDep
from app.api.goals import load_occurrence
from app.api.present import completion_out, encouragement_out, entry_for, timeline_item
from app.api.schemas import (
    NO_NUL,
    NUL,
    REACTIONS,
    CompletionResult,
    EncouragementIn,
    EncouragementOut,
)
from app.domain.access import require_goal_details
from app.domain.completion import Completion, Proof, ProofKind, ProofLevel, complete_occurrence
from app.domain.encouragement import check_can_encourage, clean_text_message
from app.domain.errors import Conflict, RuleViolation
from app.domain.goals import Goal
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus
from app.ports.security import FileStore

router = APIRouter(tags=["completions"])

MAX_PHOTO_BYTES = 10 * 1024 * 1024  # 10 MB
ALREADY_DONE = "This goal is already completed."


def photo_extension(data: bytes) -> str:
    """The real type from the file's first bytes; the name and Content-Type are not trusted."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise RuleViolation("A photo must be a JPEG, PNG or WebP image.")


def read_photo(photo: UploadFile | None) -> tuple[bytes, str] | None:
    if photo is None:
        return None
    data = photo.file.read(MAX_PHOTO_BYTES + 1)
    if not data:
        return None
    if len(data) > MAX_PHOTO_BYTES:
        raise RuleViolation("A photo can be at most 10 MB.")
    return data, photo_extension(data)


def proofs_from(
    note: str | None, photo: tuple[bytes, str] | None, *, in_app: bool, at: datetime | None
) -> list[Proof]:
    if note is not None and NUL in note:
        raise RuleViolation(NO_NUL)
    proofs = [Proof.note(note)] if note is not None and note.strip() else []
    if photo is not None:  # the real file key is known once the rules have passed
        proofs.append(Proof.photo("pending", captured_in_app=in_app, captured_at=at))
    return proofs


def with_file_key(completion: Completion, key: str) -> Completion:
    proofs = tuple(
        replace(p, file_key=key) if p.kind is ProofKind.PHOTO else p for p in completion.proofs
    )
    return replace(completion, proofs=proofs)


def result_body(
    completion: Completion,
    goal: Goal,
    occurrence: GoalOccurrence,
    files: FileStore,
    now: datetime,
) -> CompletionResult:
    return CompletionResult(
        completion=completion_out(completion, files, now),
        occurrence=timeline_item(entry_for(goal, occurrence), completion.completer_id, completion),
    )


@router.post("/occurrences/{occurrence_id}/completion", status_code=status.HTTP_201_CREATED)
def complete(
    occurrence_id: UUID,
    client_request_id: Annotated[UUID, Form(alias="clientRequestId")],
    proof_level: Annotated[ProofLevel, Form(alias="proofLevel")],
    completed_at: Annotated[AwareDatetime, Form(alias="completedAt")],
    response: Response,
    user: CurrentUser,
    db: Db,
    repos: ReposDep,
    clock: ClockDep,
    files: FilesDep,
    note: Annotated[str | None, Form()] = None,
    photo: Annotated[UploadFile | None, File()] = None,
    photo_captured_at: Annotated[AwareDatetime | None, Form(alias="photoCapturedAt")] = None,
    photo_captured_in_app: Annotated[bool, Form(alias="photoCapturedInApp")] = False,
) -> CompletionResult:
    occurrence, goal, _team = load_occurrence(occurrence_id, user, repos)  # 404 / 403
    now = clock.now()

    # IT-02: the same clientRequestId again (a retry, an offline sync) gets the first answer.
    earlier = repos.completions.get_by_request(client_request_id)
    if earlier is not None:
        if earlier.occurrence_id != occurrence.id:
            raise Conflict("This request was already used for another goal.")
        response.status_code = status.HTTP_200_OK
        return result_body(earlier, goal, occurrence, files, now)
    if occurrence.status is OccurrenceStatus.COMPLETED:
        raise Conflict(ALREADY_DONE)

    upload = read_photo(photo)
    proofs = proofs_from(note, upload, in_app=photo_captured_in_app, at=photo_captured_at)
    owner = repos.users.get(occurrence.participant_id)
    completion = complete_occurrence(  # assignment 403, state/deadline/proof 422
        occurrence,
        completer_id=user.id,
        level=proof_level,
        proofs=proofs,
        device_completed_at=completed_at,
        received_at=now,
        owner_time_zone=owner.time_zone if owner else user.time_zone,
        client_request_id=client_request_id,
    )

    # Only now is the photo written: a refused completion leaves no file behind.
    key = files.save(*upload) if upload is not None else None
    if key is not None:
        completion = with_file_key(completion, key)
    kept = False
    try:
        stored, is_new = repos.completions.add_once(completion)
        if is_new:
            repos.goals.save_occurrences([occurrence])
            db.commit()
            kept = True
    except IntegrityError as error:  # another request completed it first
        db.rollback()
        raise Conflict(ALREADY_DONE) from error
    finally:
        if key is not None and not kept:  # no saved completion points to the file
            files.delete(key)
    if not is_new:  # the same request arrived twice at the same moment (IT-02)
        response.status_code = status.HTTP_200_OK
    return result_body(stored, goal, occurrence, files, now)


@router.post("/occurrences/{occurrence_id}/encouragements", status_code=status.HTTP_201_CREATED)
def encourage(
    occurrence_id: UUID,
    body: EncouragementIn,
    user: CurrentUser,
    db: Db,
    repos: ReposDep,
    clock: ClockDep,
) -> EncouragementOut:
    occurrence, goal, _team = load_occurrence(occurrence_id, user, repos)  # 404 / 403
    require_goal_details(goal.plan.visibility, goal.owner_id, user.id)  # FR-09
    check_can_encourage(occurrence.status, occurrence.participant_id, user.id)

    if body.kind == "VOICE":
        raise RuleViolation("Voice notes are not available yet.")  # Stage 3 backlog (FR-12)
    if body.kind == "TEXT":
        text = clean_text_message(body.text or "")
    else:
        text = (body.emoji or "").strip()
        if text not in REACTIONS:
            raise RuleViolation("Choose one of the four reactions.")

    stored = repos.encouragements.add(occurrence.id, user.id, body.kind, text, clock.now())
    db.commit()
    return encouragement_out(stored, user)
