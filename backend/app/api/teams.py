"""Teams, members and invite links (contract §3.5-3.8; FR-01, FU-06, FU-07)."""

import re
from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, Db, ReposDep
from app.api.present import members_of
from app.api.schemas import InviteCreated, Members, Redeemed, TeamIn, TeamRef
from app.domain.access import require_member
from app.domain.errors import Gone
from app.domain.teams import JoinResult, Role, Team

router = APIRouter(tags=["teams"])

EXPIRED_INVITE = "This invite has expired. Ask for a new link."
INVITE_CODE = re.compile(r"[A-Za-z0-9_-]{1,64}")  # what secrets.token_urlsafe makes


@router.post("/teams", status_code=status.HTTP_201_CREATED)
def create_team(body: TeamIn, user: CurrentUser, db: Db, repos: ReposDep) -> TeamRef:
    team = Team(name=body.name, owner_id=user.id)  # the creator is the owner
    repos.teams.add(team)
    db.commit()
    return TeamRef(id=team.id, name=team.name, role=Role.OWNER)


@router.get("/teams/{team_id}/members")
def list_members(team_id: UUID, user: CurrentUser, repos: ReposDep) -> Members:
    team = require_member(repos.teams.get(team_id), user.id)
    return Members(members=members_of(team, repos.users.get_many(list(team.members))))


@router.post("/teams/{team_id}/invites", status_code=status.HTTP_201_CREATED)
def create_invite(
    team_id: UUID, user: CurrentUser, db: Db, repos: ReposDep, clock: ClockDep
) -> InviteCreated:
    team = require_member(repos.teams.get(team_id), user.id)
    invite = team.create_invite(user.id, clock.now())  # only the owner (403 otherwise)
    repos.teams.add_invite(invite)
    db.commit()
    return InviteCreated(
        code=invite.code,
        url=f"/join/{invite.code}",
        expires_at=invite.expires_at or invite.created_at,
    )


@router.post("/invites/{code}/redeem")
def redeem_invite(
    code: str, user: CurrentUser, db: Db, repos: ReposDep, clock: ClockDep
) -> Redeemed:
    # Lock the invite, then the team, until commit: one link joins one person, and two
    # people joining at the same moment cannot take a team past 8 members.
    if not INVITE_CODE.fullmatch(code):  # never send odd text (a NUL) to the database
        raise Gone(EXPIRED_INVITE)
    invite = repos.teams.get_invite(code, lock=True)
    team = repos.teams.get(invite.team_id, lock=True) if invite else None
    if invite is None or team is None:
        raise Gone(EXPIRED_INVITE)
    result = team.redeem(invite, user.id, clock.now())  # 410 expired/used, 409 full
    if result is JoinResult.JOINED:
        repos.teams.save(team)
        repos.teams.save_invite(invite)
        db.commit()
    return Redeemed(
        result=result,
        team=TeamRef(id=team.id, name=team.name, role=team.members[user.id]),
    )
