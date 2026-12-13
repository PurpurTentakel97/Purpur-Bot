from typing import Optional

from bot.core.types.programm_parts import PROGRAMM_PARTS
from bot.core.types.result import Result
from bot.database.types.fields import FIELD_BOT_ID
from bot.database.types.fields import FIELD_DISCORD_CHANNEL_ID
from bot.database.types.fields import FIELD_DISCORD_SERVER_ID
from bot.database.types.fields import FIELD_DISCORD_USER_ID
from bot.database.types.fields import FIELD_ID
from bot.database.types.fields import FIELD_TIMER_MENTION_TIMER_ID
from bot.database.types.fields import FIELD_TIMER_NAME
from bot.database.types.fields import FIELD_TIMER_NUMBER
from bot.database.types.fields import FIELD_TIMER_STARTED_AT
from bot.database.types.fields import FIELD_TIMER_TOTAL_SECONDS
from bot.database.types.fields import FIELD_TWITCH_CHANNEL_NAME
from bot.database.types.fields import FIELD_TWITCH_USER_NAME
from bot.database.types.fields import TABLE_TIMER_MENTION_NAME
from bot.database.types.fields import TABLE_TIMER_NAME
from bot.database.types.timer import TimerDB
from bot.database.types.timer import TimerMentionDB


def select_all_timers() -> Result[list[TimerDB]]:
    return PROGRAMM_PARTS.database.select_all(table_name=TABLE_TIMER_NAME, where={}, type_=TimerDB)


def select_all_timer_mentions() -> Result[list[TimerMentionDB]]:
    return PROGRAMM_PARTS.database.select_all(table_name=TABLE_TIMER_MENTION_NAME, where={}, type_=TimerMentionDB)


def insert_timer(
    *,
    bot_id: int,
    timer_number: int,
    name: Optional[str],
    channel_name: Optional[str],
    server_id: Optional[int],
    channel_id: Optional[int],
    twitch_user_name: Optional[str],
    discord_user_id: Optional[int],
    started_at: float,
    total_seconds: int,
) -> Result[int]:
    return PROGRAMM_PARTS.database.insert(
        table_name=TABLE_TIMER_NAME,
        data={
            FIELD_BOT_ID: bot_id,
            FIELD_TIMER_NUMBER: timer_number,
            FIELD_TIMER_NAME: name,
            FIELD_TWITCH_CHANNEL_NAME: channel_name,
            FIELD_DISCORD_SERVER_ID: server_id,
            FIELD_DISCORD_CHANNEL_ID: channel_id,
            FIELD_TWITCH_USER_NAME: twitch_user_name,
            FIELD_DISCORD_USER_ID: discord_user_id,
            FIELD_TIMER_STARTED_AT: started_at,
            FIELD_TIMER_TOTAL_SECONDS: total_seconds,
        },
    )


def insert_timer_mention(
    *, timer_id: int, twitch_user_name: Optional[str], discord_user_id: Optional[int]
) -> Result[int]:
    return PROGRAMM_PARTS.database.insert(
        table_name=TABLE_TIMER_MENTION_NAME,
        data={
            FIELD_TIMER_MENTION_TIMER_ID: timer_id,
            FIELD_TWITCH_USER_NAME: twitch_user_name,
            FIELD_DISCORD_USER_ID: discord_user_id,
        },
    )


def update_timer_total_seconds(timer_id: int, total_seconds: int) -> Result[None]:
    return PROGRAMM_PARTS.database.update(
        table_name=TABLE_TIMER_NAME, where={FIELD_ID: timer_id}, data={FIELD_TIMER_TOTAL_SECONDS: total_seconds}
    )


def delete_timer(timer_id: int) -> Result[None]:
    # the mentions are deleted by the foreign key cascade
    return PROGRAMM_PARTS.database.delete(table_name=TABLE_TIMER_NAME, where={FIELD_ID: timer_id})
