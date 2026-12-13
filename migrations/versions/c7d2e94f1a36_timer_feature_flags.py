"""timer feature flags

Revision ID: c7d2e94f1a36
Revises: 2fa88f04dc53
Create Date: 2026-12-13 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7d2e94f1a36"
down_revision: str | Sequence[str] | None = "2fa88f04dc53"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "discord_feature_flags",
        sa.Column("can_timer", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    )
    op.add_column(
        "twitch_feature_flags",
        sa.Column("can_timer", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    )


def downgrade() -> None:
    op.drop_column("discord_feature_flags", "can_timer")
    op.drop_column("twitch_feature_flags", "can_timer")
