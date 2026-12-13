"""Mirrors the running timers into the database.

The timers in memory stay the source of truth. If writing to the database fails, the error gets logged and the timer
keeps running, it just does not survive a restart.
"""

import time
from typing import Optional

from bot.chat.types.user_ref import DiscordUserRef
from bot.chat.types.user_ref import TwitchUserRef
from bot.chat.types.user_ref import UserRef
from bot.core.types.timer import DiscordTimerScope
from bot.core.types.timer import Timer
from bot.core.types.timer import TwitchTimerScope
from bot.database.timer import delete_timer as delete_timer_db
from bot.database.timer import insert_timer as insert_timer_db
from bot.database.timer import insert_timer_mention as insert_timer_mention_db
from bot.database.timer import update_timer_total_seconds as update_timer_total_seconds_db
from bot.helpers.log import LogLevel
from bot.helpers.log import log_default


def _twitch_user_name(user: UserRef) -> Optional[str]:
    return user.name if isinstance(user, TwitchUserRef) else None


def _discord_user_id(user: UserRef) -> Optional[int]:
    return user.discord_id if isinstance(user, DiscordUserRef) else None


def save_timer(timer: Timer) -> None:
    result = insert_timer_db(
        bot_id=timer.scope.bot_id,
        timer_number=timer.id,
        name=timer.name,
        channel_name=timer.scope.channel_name if isinstance(timer.scope, TwitchTimerScope) else None,
        server_id=timer.scope.server_id if isinstance(timer.scope, DiscordTimerScope) else None,
        channel_id=timer.scope.channel_id if isinstance(timer.scope, DiscordTimerScope) else None,
        twitch_user_name=_twitch_user_name(timer.starter),
        discord_user_id=_discord_user_id(timer.starter),
        # the monotonic clock is meaningless after a restart, so the wall clock gets stored
        started_at=time.time(),
        total_seconds=timer.total_seconds,
    )
    if result.state.fail or result.value is None:
        log_default(LogLevel.ERROR, f"Timer {timer.label}: failed to save: {result.state.name}")
        return

    timer.db_id = result.value
    for mention in timer.mentions:
        mention_result = insert_timer_mention_db(
            timer_id=timer.db_id,
            twitch_user_name=_twitch_user_name(mention),
            discord_user_id=_discord_user_id(mention),
        )
        if mention_result.state.fail or mention_result.value is None:
            log_default(LogLevel.ERROR, f"Timer {timer.label}: failed to save mention: {mention_result.state.name}")


def update_timer(timer: Timer) -> None:
    if timer.db_id is None:
        return

    result = update_timer_total_seconds_db(timer.db_id, timer.total_seconds)
    if result.state.fail:
        log_default(LogLevel.ERROR, f"Timer {timer.label}: failed to update: {result.state.name}")


def delete_timer(timer: Timer) -> None:
    if timer.db_id is None:
        return

    result = delete_timer_db(timer.db_id)
    if result.state.fail:
        log_default(LogLevel.ERROR, f"Timer {timer.label}: failed to delete: {result.state.name}")
