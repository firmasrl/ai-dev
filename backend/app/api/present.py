"""Domain objects -> contract bodies. Privacy (FR-09) is applied here, in one place."""

import copy
from datetime import datetime, timedelta
from uuid import UUID

from app.adapters.files import LocalFileStore
from app.api.schemas import (
    WEEKDAYS,
    Author,
    CompletionOut,
    EncouragementOut,
    GoalOut,
    Member,
    PhotoOut,
    TimelineItem,
)
from app.domain.completion import Completion, ProofKind
from app.domain.goals import Goal, can_see_details
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus
from app.domain.teams import Role, Team
from app.domain.users import User
from app.ports.repositories import StoredEncouragement, TimelineEntry

# Until the offline queue (build step 7) sends its own flag, a completion that arrives
# more than 5 minutes after the phone recorded it is shown as "was offline".
OFFLINE_AFTER = timedelta(minutes=5)


def member(user: User, team: Team) -> Member:
    # Members cannot leave a team in Stage 2; MEMBER is only a safe default for later.
    role = team.members.get(user.id, Role.MEMBER)
    return Member(id=user.id, display_name=user.display_name, role=role)


def members_of(team: Team, users: dict[UUID, User]) -> list[Member]:
    """Sorted by name, never ranked (Q-07)."""
    found = [member(users[uid], team) for uid in team.members if uid in users]
    return sorted(found, key=lambda m: (m.display_name.casefold(), str(m.id)))


def as_seen_now(occurrence: GoalOccurrence, now: datetime, time_zone: str) -> GoalOccurrence:
    """FR-15: still PLANNED after 00:05 the next day (owner's zone) is shown as MISSED,
    even before the background job has saved it. The stored object is not changed."""
    seen = copy.copy(occurrence)
    seen.mark_missed_if_due(now, time_zone)
    return seen


def timeline_item(
    entry: TimelineEntry,
    viewer_id: UUID,
    completion: Completion | None,
) -> TimelineItem:
    occurrence = entry.occurrence
    visible = can_see_details(entry.visibility, entry.owner_id, viewer_id)
    done = visible and completion is not None and occurrence.status is OccurrenceStatus.COMPLETED
    return TimelineItem(
        id=occurrence.id,
        goal_id=entry.goal_id,
        member_id=occurrence.participant_id,
        title=entry.title if visible else None,
        category=entry.category if visible else None,
        visibility=entry.visibility,
        frequency=entry.frequency,
        available_from=occurrence.available_from or occurrence.scheduled_date,
        scheduled_date=occurrence.scheduled_date,
        status=occurrence.status,
        completed_at=completion.completed_at if done and completion else None,
        proof_level=completion.level if done and completion else None,
    )


def entry_for(goal: Goal, occurrence: GoalOccurrence) -> TimelineEntry:
    return TimelineEntry(
        occurrence=occurrence,
        goal_id=goal.id,
        owner_id=goal.owner_id,
        title=goal.plan.title,
        category=goal.category,
        visibility=goal.plan.visibility,
        frequency=goal.plan.rule.frequency,
    )


def goal_out(goal: Goal) -> GoalOut:
    rule = goal.plan.rule
    return GoalOut(
        id=goal.id,
        title=goal.plan.title,
        category=goal.category,
        visibility=goal.plan.visibility,
        frequency=rule.frequency,
        times_per_week=rule.times_per_week,
        weekdays=[WEEKDAYS[d] for d in sorted(rule.weekdays)] or None,
        start_date=goal.plan.start_date,
        due_date=goal.plan.due_date,
    )


def completion_out(completion: Completion, files: LocalFileStore, now: datetime) -> CompletionOut:
    note = next((p.note_text for p in completion.proofs if p.kind is ProofKind.NOTE), None)
    photo = next((p for p in completion.proofs if p.kind is ProofKind.PHOTO), None)
    photo_out = None
    if photo is not None and photo.file_key:
        url, expires_at = files.signed_url(photo.file_key, now)
        photo_out = PhotoOut(
            url=url,
            expires_at=expires_at,
            captured_at=photo.captured_at,
            captured_in_app=photo.captured_in_app,
        )
    return CompletionOut(
        id=completion.id,
        occurrence_id=completion.occurrence_id,
        proof_level=completion.level,
        completed_at=completion.completed_at,
        received_at=completion.received_at,
        was_offline=completion.received_at - completion.completed_at > OFFLINE_AFTER,
        note=note,
        photo=photo_out,
    )


def encouragement_out(stored: StoredEncouragement, author: User | None) -> EncouragementOut:
    is_reaction = stored.kind == "REACTION"
    return EncouragementOut(
        id=stored.id,
        occurrence_id=stored.occurrence_id,
        author=Author(
            id=stored.author_id,
            display_name=author.display_name if author else "Former member",
        ),
        kind="REACTION" if is_reaction else "TEXT",
        text=None if is_reaction else stored.text,
        emoji=stored.text if is_reaction else None,
        created_at=stored.created_at,
    )
