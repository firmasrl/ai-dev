"""AccessPolicy (Stage 1 §4.1, NFR-04): who may see and do what.

Every API route asks these checks before any business rule runs. They answer with
NotAllowed (API: 403), so a member of another team learns nothing about the data.
Keeping them in one module means one place to read and test the security rules.
"""

from uuid import UUID

from app.domain.errors import NotAllowed
from app.domain.goals import Visibility, can_see_details
from app.domain.teams import Team

NOT_A_MEMBER = "You are not a member of this team."


def require_member(team: Team | None, user_id: UUID) -> Team:
    """The team, if `user_id` belongs to it. A missing team gets the same answer (IT-01).

    Owner-only actions (inviting) are checked by `Team` itself, after this check.
    """
    if team is None or not team.is_member(user_id):
        raise NotAllowed(NOT_A_MEMBER)
    return team


def require_goal_details(visibility: Visibility, owner_id: UUID, viewer_id: UUID) -> None:
    """FR-09: someone else's private goal is a "Private" bar, never its details or proof."""
    if not can_see_details(visibility, owner_id, viewer_id):
        raise NotAllowed("This goal is private.")
