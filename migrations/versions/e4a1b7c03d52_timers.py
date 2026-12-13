"""timers

Revision ID: e4a1b7c03d52
Revises: c7d2e94f1a36
Create Date: 2026-12-14 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e4a1b7c03d52"
down_revision: str | Sequence[str] | None = "c7d2e94f1a36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "timers",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("bot_id", sa.Integer, nullable=False),
        # the id that is displayed in the chat, only unique within a running scope
        sa.Column("timer_number", sa.Integer, nullable=False),
        sa.Column("name", sa.String),
        # scope: `channel_name` for Twitch, `server_id` and `channel_id` for Discord
        sa.Column("channel_name", sa.String),
        sa.Column("server_id", sa.BigInteger),
        sa.Column("channel_id", sa.BigInteger),
        # starter: one of both, depending on the platform
        sa.Column("twitch_user_name", sa.String),
        sa.Column("discord_user_id", sa.BigInteger),
        # unix timestamp in seconds
        sa.Column("started_at", sa.Float(), nullable=False),
        sa.Column("total_seconds", sa.BigInteger, nullable=False),
        sa.ForeignKeyConstraint(["bot_id"], ["bot_config.id"], ondelete="CASCADE"),
    )
    op.create_table(
        "timer_mentions",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("timer_id", sa.Integer, nullable=False),
        sa.Column("twitch_user_name", sa.String),
        sa.Column("discord_user_id", sa.BigInteger),
        sa.ForeignKeyConstraint(["timer_id"], ["timers.id"], ondelete="CASCADE"),
    )


def downgrade() -> None:
    op.drop_table("timer_mentions")
    op.drop_table("timers")
