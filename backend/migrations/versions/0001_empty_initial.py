"""Empty initial revision: the starting point later migrations build on.

The tables from the Stage 1 ERD are added in build step 3 as revision 0002.

Revision ID: 0001
Revises:
Create Date: 2026-12-02 00:00:00+00:00
"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
