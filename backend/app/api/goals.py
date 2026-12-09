"""Goals, the shared timeline and goal detail (contract §3.9-3.11; FR-02, FR-03, FR-09)."""

from dataclasses import replace
from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import ClockDep, CurrentUser, Db, FilesDep, Repos, ReposDep
from app.api.present import (
    as_seen_now,
    completion_out,
    encouragement_out,
    entry_for,
    goal_out,
    member,
    members_of,
    timeline_item,
)
from app.api.schemas import (
    WEEKDAYS,
    GoalCreated,
    GoalIn,
    OccurrenceDetail,
    TeamName,
    Timeline,
    TimelineItem,
)
from app.domain.access import require_goal_details, require_member
from app.domain.errors import RuleViolation
from app.domain.goals import Goal, GoalPlan
from app.domain.localtime import local_date
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus
from app.domain.recurrence import RecurrenceRule
from app.domain.teams import Team
from app.domain.users import User

router = APIRouter(tags=["goals"])

MAX_TIMELINE_DAYS = 42  # six weeks: enough for a month view


def load_occurrence(
    occurrence_id: UUID, user: User, repos: Repos
) -> tuple[GoalOccurrence, Goal, Team]:
    """The occurrence with its goal and team: 404 if unknown, 403 if not a member (IT-01)."""
    occurrence = repos.goals.get_occurrence(occurrence_id)
    goal = repos.goals.get(occurrence.goal_id) if occurrence else None
    if occurrence is None or goal is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This goal no longer exists.")
    team = require_member(repos.teams.get(goal.team_id), user.id)
    return occurrence, goal, team


def viewer_order(
    item: TimelineItem, names: dict[UUID, str]
) -> tuple[date, str, str, bool, str, str]:
    """By day, then member (by name, as in `members`), then title; goals whose title this
    viewer may not see come last. Sorting by the hidden titles would let a teammate work
    one out letter by letter, by naming their own goals around it (FR-09)."""
    return (
        item.scheduled_date,
        names.get(item.member_id, ""),
        str(item.member_id),
        item.title is None,
        (item.title or "").casefold(),
        str(item.goal_id),
    )


@router.post("/teams/{team_id}/goals", status_code=status.HTTP_201_CREATED)
def create_goal(
    team_id: UUID, body: GoalIn, user: CurrentUser, db: Db, repos: ReposDep
) -> GoalCreated:
    require_member(repos.teams.get(team_id), user.id)
    rule = RecurrenceRule(  # checks that the count and weekdays fit the frequency
        body.frequency,
        times_per_week=body.times_per_week,
        weekdays=frozenset(WEEKDAYS.index(day) for day in body.weekdays or []),
    )
    plan = GoalPlan(
        title=body.title,
        start_date=body.start_date,
        due_date=body.due_date,
        rule=rule,
        visibility=body.visibility,
    )
    # Shared goals ("with chosen teammates", FR-02) are not in this version (contract §3.11).
    goal = Goal(
        team_id=team_id,
        owner_id=user.id,
        plan=plan,
        participant_ids=(user.id,),
        category=body.category,
    )
    occurrences = goal.plan_occurrences()
    repos.goals.add(goal, occurrences)
    db.commit()
    return GoalCreated(goal=goal_out(goal), occurrence_count=len(occurrences))


@router.get("/teams/{team_id}/timeline")
def timeline(
    team_id: UUID,
    from_: Annotated[date, Query(alias="from")],
    to: date,
    user: CurrentUser,
    repos: ReposDep,
    clock: ClockDep,
) -> Timeline:
    team = require_member(repos.teams.get(team_id), user.id)
    if to < from_:
        raise RuleViolation("The end date cannot be before the start date.")
    if to - from_ >= timedelta(days=MAX_TIMELINE_DAYS):
        raise RuleViolation(f"Ask for at most {MAX_TIMELINE_DAYS} days at a time.")

    users = repos.users.get_many(list(team.members))
    entries = repos.goals.timeline(team.id, from_, to)
    completions = repos.completions.for_occurrences(
        [e.occurrence.id for e in entries if e.occurrence.status is OccurrenceStatus.COMPLETED]
    )
    now = clock.now()
    items = []
    for entry in entries:
        owner = users.get(entry.occurrence.participant_id)
        seen = as_seen_now(entry.occurrence, now, owner.time_zone) if owner else entry.occurrence
        shown = replace(entry, occurrence=seen)
        items.append(timeline_item(shown, user.id, completions.get(entry.occurrence.id)))
    names = {uid: u.display_name.casefold() for uid, u in users.items()}
    items.sort(key=lambda item: viewer_order(item, names))

    return Timeline(
        team=TeamName(id=team.id, name=team.name),
        from_=from_,
        to=to,
        today=local_date(now, user.time_zone),
        members=members_of(team, users),
        items=items,
    )


@router.get("/occurrences/{occurrence_id}")
def occurrence_detail(
    occurrence_id: UUID, user: CurrentUser, repos: ReposDep, clock: ClockDep, files: FilesDep
) -> OccurrenceDetail:
    occurrence, goal, team = load_occurrence(occurrence_id, user, repos)
    require_goal_details(goal.plan.visibility, goal.owner_id, user.id)  # FR-09: 403

    stored = repos.encouragements.for_occurrence(occurrence.id)
    users = repos.users.get_many([occurrence.participant_id, *(e.author_id for e in stored)])
    owner = users[occurrence.participant_id]
    now = clock.now()
    completion = repos.completions.for_occurrences([occurrence.id]).get(occurrence.id)
    seen = as_seen_now(occurrence, now, owner.time_zone)
    return OccurrenceDetail(
        occurrence=timeline_item(entry_for(goal, seen), user.id, completion),
        team_id=team.id,
        owner=member(owner, team),
        goal=goal_out(goal),
        completion=completion_out(completion, files, now) if completion else None,
        encouragements=[encouragement_out(e, users.get(e.author_id)) for e in stored],
    )
