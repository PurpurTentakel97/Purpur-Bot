"""access levels for build in commands

Revision ID: 7a1c02f4b9e1
Revises: e4a1b7c03d52
Create Date: 2026-12-20 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7a1c02f4b9e1"
down_revision: str | Sequence[str] | None = "e4a1b7c03d52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# PermissionLevel values: USER = 10, SPECIAL_USER = 20, MODERATOR = 30, ADMIN = 40
USER_LEVEL: int = 10
SPECIAL_USER_LEVEL: int = 20


def upgrade() -> None:
    op.add_column(
        "discord_feature_flags",
        sa.Column(
            "command_access_level", sa.Integer(), nullable=False, server_default=sa.text(str(SPECIAL_USER_LEVEL))
        ),
    )
    op.add_column(
        "discord_feature_flags",
        sa.Column("alias_access_level", sa.Integer(), nullable=False, server_default=sa.text(str(SPECIAL_USER_LEVEL))),
    )
    op.add_column(
        "discord_feature_flags",
        sa.Column("quote_access_level", sa.Integer(), nullable=False, server_default=sa.text(str(USER_LEVEL))),
    )
    op.add_column(
        "discord_feature_flags",
        sa.Column("timer_access_level", sa.Integer(), nullable=False, server_default=sa.text(str(SPECIAL_USER_LEVEL))),
    )
    op.add_column(
        "twitch_feature_flags",
        sa.Column(
            "command_access_level", sa.Integer(), nullable=False, server_default=sa.text(str(SPECIAL_USER_LEVEL))
        ),
    )
    op.add_column(
        "twitch_feature_flags",
        sa.Column("alias_access_level", sa.Integer(), nullable=False, server_default=sa.text(str(SPECIAL_USER_LEVEL))),
    )
    op.add_column(
        "twitch_feature_flags",
        sa.Column("quote_access_level", sa.Integer(), nullable=False, server_default=sa.text(str(USER_LEVEL))),
    )
    op.add_column(
        "twitch_feature_flags",
        sa.Column("timer_access_level", sa.Integer(), nullable=False, server_default=sa.text(str(SPECIAL_USER_LEVEL))),
    )


def downgrade() -> None:
    op.drop_column("discord_feature_flags", "timer_access_level")
    op.drop_column("discord_feature_flags", "quote_access_level")
    op.drop_column("discord_feature_flags", "alias_access_level")
    op.drop_column("discord_feature_flags", "command_access_level")
    op.drop_column("twitch_feature_flags", "timer_access_level")
    op.drop_column("twitch_feature_flags", "quote_access_level")
    op.drop_column("twitch_feature_flags", "alias_access_level")
    op.drop_column("twitch_feature_flags", "command_access_level")
