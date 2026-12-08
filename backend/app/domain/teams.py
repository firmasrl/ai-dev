"""Teams, memberships and invites (FR-01, FR-14; Stage 1 Figure 9, FU-06, FU-07)."""

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from app.domain.errors import Conflict, Gone, NotAllowed, RuleViolation
from app.domain.localtime import as_utc

MAX_MEMBERS = 8  # FU-07
INVITE_LIFETIME = timedelta(days=7)  # FU-06
NAME_MAX_LENGTH = 80


class Role(StrEnum):
    OWNER = "OWNER"
    MEMBER = "MEMBER"


class JoinResult(StrEnum):
    JOINED = "JOINED"
    ALREADY_MEMBER = "ALREADY_MEMBER"  # Figure 9: 200, nothing changes


def new_invite_code() -> str:
    """128 random bits as 22 URL-safe characters (invites.code char(22))."""
    return secrets.token_urlsafe(16)


@dataclass(slots=True)
class Invite:
    team_id: UUID
    created_by: UUID
    created_at: datetime
    code: str = field(default_factory=new_invite_code)
    expires_at: datetime | None = None
    used_at: datetime | None = None
    used_by: UUID | None = None

    def __post_init__(self) -> None:
        self.created_at = as_utc(self.created_at)
        if self.expires_at is None:
            self.expires_at = self.created_at + INVITE_LIFETIME

    def is_valid(self, now: datetime) -> bool:
        """Single use, and only before it expires (FU-06)."""
        expires_at = self.expires_at or self.created_at + INVITE_LIFETIME  # set in __post_init__
        return self.used_at is None and as_utc(now) < expires_at


@dataclass(slots=True)
class Team:
    name: str
    owner_id: UUID
    members: dict[UUID, Role] = field(default_factory=dict)
    weekly_target: int | None = None  # FR-14; NULL or >= 1
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if not self.name:
            raise RuleViolation("Give the team a name.")
        if len(self.name) > NAME_MAX_LENGTH:
            raise RuleViolation(f"A team name can have at most {NAME_MAX_LENGTH} characters.")
        self.members.setdefault(self.owner_id, Role.OWNER)

    def is_member(self, user_id: UUID) -> bool:
        return user_id in self.members

    def _require_owner(self, user_id: UUID, action: str) -> None:
        if self.members.get(user_id) is not Role.OWNER:
            raise NotAllowed(f"Only the team owner can {action}.")

    def set_weekly_target(self, by_user: UUID, target: int | None) -> None:
        self._require_owner(by_user, "set the team target")
        if target is not None and target < 1:
            raise RuleViolation("The team target is at least 1 completion a week.")
        self.weekly_target = target

    def create_invite(self, by_user: UUID, now: datetime) -> Invite:
        """Only the owner invites (FU-06); anyone else gets 403."""
        self._require_owner(by_user, "invite people")
        return Invite(team_id=self.id, created_by=by_user, created_at=now)

    def redeem(self, invite: Invite, user_id: UUID, now: datetime) -> JoinResult:
        """Join with an invite link (Stage 1 Figure 9 and UC-04).

        Already a member -> 200, nothing changes (the invite stays unused).
        Unknown, expired or used code -> 410. Team already has 8 members -> 409.
        """
        if invite.team_id != self.id:
            raise Gone("This invite has expired. Ask for a new link.")
        if self.is_member(user_id):
            return JoinResult.ALREADY_MEMBER
        if not invite.is_valid(now):
            raise Gone("This invite has expired. Ask for a new link.")
        if len(self.members) >= MAX_MEMBERS:
            raise Conflict(f"This team is full ({MAX_MEMBERS} members).")
        self.members[user_id] = Role.MEMBER
        invite.used_at = as_utc(now)
        invite.used_by = user_id
        return JoinResult.JOINED
