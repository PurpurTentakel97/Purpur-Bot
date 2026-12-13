import re
import time
from collections.abc import Awaitable
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Final
from typing import Optional
from typing import final

from discord.message import Message as DiscordMessage

from bot.chat.twitch_chat import TwitchChat
from bot.chat.types.message import ChatMessage
from bot.chat.types.user_ref import DiscordUserRef
from bot.chat.types.user_ref import TwitchUserRef
from bot.chat.types.user_ref import UserRef
from bot.core.app_context import APP_CONTEXT
from bot.core.discord_feature_flags import select_discord_feature_flags_by_server_id
from bot.core.helpers.string import identifier_for_db
from bot.core.twitch_feature_flags import select_twitch_feature_flags_by_channel_name
from bot.core.types.programm_parts import PROGRAMM_PARTS
from bot.core.types.result import Result
from bot.core.types.result import ResultState
from bot.core.types.timer import DiscordTimerScope
from bot.core.types.timer import Timer
from bot.core.types.timer import TimerScope
from bot.core.types.timer import TwitchTimerScope
from bot.core.types.timer import format_duration
from bot.core.types.timer_storage import TimerStorage
from bot.database.timer import delete_timer as delete_timer_db
from bot.database.timer import select_all_timer_mentions as select_all_timer_mentions_db
from bot.database.timer import select_all_timers as select_all_timers_db
from bot.database.types.timer import TimerDB
from bot.database.types.timer import TimerMentionDB
from bot.helpers.log import LogLevel
from bot.helpers.log import log_default

TWITCH_MAX_MESSAGE_LENGTH: Final = 500
DISCORD_MAX_MESSAGE_LENGTH: Final = 2000

_PLAIN_MINUTES_PATTERN: Final = re.compile(r"[0-9]+")
_UNITS_PATTERN: Final = re.compile(r"(?:([0-9]+)h)?(?:([0-9]+)m)?(?:([0-9]+)s)?")


@final
@dataclass(frozen=True)
class TimerArguments:
    name: Optional[str]
    seconds: int
    mentions: list[UserRef]


@final
@dataclass(frozen=True)
class _TimerContext:
    storage: TimerStorage
    scope: TimerScope


@final
@dataclass(frozen=True)
class _TimerConnection:
    send: Callable[[str], Awaitable[None]]
    wait_until_ready: Callable[[], Awaitable[None]]


def parse_duration(text: str) -> Result[int]:
    value = text.strip().lower()
    if not value:
        return Result(ResultState.INVALID_DURATION, None)

    if _PLAIN_MINUTES_PATTERN.fullmatch(value):
        seconds = int(value) * 60
    else:
        match = _UNITS_PATTERN.fullmatch(value)
        if match is None:
            return Result(ResultState.INVALID_DURATION, None)
        hours, minutes, secs = (int(group) if group else 0 for group in match.groups())
        seconds = hours * 3600 + minutes * 60 + secs

    if seconds < 1:
        return Result(ResultState.DURATION_TOO_SHORT, None)

    try:
        float(seconds)
    except OverflowError:
        return Result(ResultState.INVALID_DURATION, None)

    return Result(ResultState.SUCCESS, seconds)


def _parse_timer_id(reference: str) -> Optional[int]:
    # Used for the name check and for resolving a reference, so both always agree on what an ID is.
    try:
        return int(reference)
    except ValueError:
        return None


def check_timer_name(token: str) -> Result[str]:
    name = identifier_for_db(token)
    if not name:
        return Result(ResultState.EMPTY_NAME, None)

    if name.startswith(("@", "<")):
        return Result(ResultState.INVALID_TIMER_NAME, None)

    if _parse_timer_id(name) is not None:
        return Result(ResultState.INVALID_TIMER_NAME, None)

    if parse_duration(name).state.success:
        return Result(ResultState.INVALID_TIMER_NAME, None)

    return Result(ResultState.SUCCESS, name)


def parse_start_arguments(
    tokens: list[str], mentions: list[UserRef], bot: Optional[UserRef], max_mentions: int
) -> Result[TimerArguments]:
    unique_mentions: list[UserRef] = []
    for mention in mentions:
        if mention == bot or mention in unique_mentions:
            continue
        unique_mentions.append(mention)

    if len(unique_mentions) > max_mentions:
        return Result(ResultState.TOO_MANY_MENTIONS, None)

    # Mentions may stand anywhere. The remaining tokens are positional: `[name] <duration>`.
    mention_tokens = {mention.render_mention() for mention in mentions}
    positional = [token for token in tokens if token not in mention_tokens]

    if not positional:
        return Result(ResultState.INVALID_DURATION, None)

    if len(positional) > 2:
        return Result(ResultState.TOO_MANY_ARGUMENTS, None)

    name: Optional[str] = None
    if len(positional) == 2:
        checked_name = check_timer_name(positional[0])
        if checked_name.state.fail or checked_name.value is None:
            return checked_name.cast_to(TimerArguments)
        name = checked_name.value

    seconds = parse_duration(positional[-1])
    if seconds.state.fail or seconds.value is None:
        return seconds.cast_to(TimerArguments)

    return Result(ResultState.SUCCESS, TimerArguments(name, seconds.value, unique_mentions))


def is_active_timer(message: ChatMessage) -> bool:
    if message.has_twitch_message:
        if not isinstance(message.sender_chat, TwitchChat):
            return False
        flags = select_twitch_feature_flags_by_channel_name(message.bot_id, message.sender_chat.channel_name)
        if flags.state.success and flags.value:
            return flags.value.can_timer
    elif message.has_discord_message:
        server_id = message.try_get_discord_server_id()
        if server_id:
            flags = select_discord_feature_flags_by_server_id(message.bot_id, server_id)
            if flags.state.success and flags.value:
                return flags.value.can_timer
    return False


def _get_scope(message: ChatMessage) -> Optional[TimerScope]:
    if message.has_twitch_message and isinstance(message.sender_chat, TwitchChat):
        return TwitchTimerScope(message.bot_id, message.sender_chat.channel_name)

    if message.has_discord_message:
        server_id = message.try_get_discord_server_id()
        channel_id = message.try_get_discord_channel_id()
        if server_id is None or channel_id is None:
            return None
        return DiscordTimerScope(message.bot_id, server_id, channel_id)

    return None


def _get_send(message: ChatMessage) -> Optional[Callable[[str], Awaitable[None]]]:
    if message.has_twitch_message and isinstance(message.sender_chat, TwitchChat):
        return message.sender_chat.send_broadcast_message

    if isinstance(message.original_message, DiscordMessage):
        channel = message.original_message.channel

        async def _send(text: str) -> None:
            await channel.send(text)

        return _send

    return None


def _get_bot_ref(message: ChatMessage) -> Optional[UserRef]:
    # A reply to a message of the bot mentions the bot itself on Discord.
    if isinstance(message.original_message, DiscordMessage) and message.original_message.guild is not None:
        return DiscordUserRef(discord_id=message.original_message.guild.me.id)
    return None


def _get_context(message: ChatMessage) -> Result[_TimerContext]:
    if PROGRAMM_PARTS.timers is None:
        return Result(ResultState.ERROR, None)

    scope = _get_scope(message)
    if scope is None:
        return Result(ResultState.TYPE_MISSMATCH, None)

    return Result(ResultState.SUCCESS, _TimerContext(PROGRAMM_PARTS.timers, scope))


def _resolve_timer(context: _TimerContext, reference: Optional[str]) -> Result[Timer]:
    if reference is None:
        timers = context.storage.in_scope(context.scope)
        if not timers:
            return Result(ResultState.NO_TIMERS, None)
        if len(timers) > 1:
            return Result(ResultState.AMBIGUOUS_TIMER, None)
        return Result(ResultState.SUCCESS, timers[0])

    timer_id = _parse_timer_id(reference)
    if timer_id is not None:
        timer = context.storage.find_by_id(context.scope, timer_id)
    else:
        timer = context.storage.find_by_name(context.scope, identifier_for_db(reference))

    if timer is None:
        return Result(ResultState.NO_DATA, None)

    return Result(ResultState.SUCCESS, timer)


def start_timer(message: ChatMessage, arguments: list[str]) -> Result[Timer]:
    # The feature flag only blocks new timers. Running timers continue and can still be shown, changed and stopped.
    if not is_active_timer(message):
        return Result(ResultState.INACTIVE_FEATURE, None)

    context = _get_context(message)
    if context.state.fail or context.value is None:
        return context.cast_to(Timer)

    parsed = parse_start_arguments(
        arguments, message.mentions, _get_bot_ref(message), APP_CONTEXT.max_mentions_per_timer.value()
    )
    if parsed.state.fail or parsed.value is None:
        return parsed.cast_to(Timer)

    send = _get_send(message)
    if send is None:
        return Result(ResultState.TYPE_MISSMATCH, None)

    return context.value.storage.start(
        context.value.scope, parsed.value.name, message.sender, parsed.value.mentions, send, parsed.value.seconds
    )


def stop_timer(message: ChatMessage, reference: Optional[str]) -> Result[Timer]:
    context = _get_context(message)
    if context.state.fail or context.value is None:
        return context.cast_to(Timer)

    timer = _resolve_timer(context.value, reference)
    if timer.state.fail or timer.value is None:
        return timer

    return context.value.storage.stop(timer.value)


def _shift_timer(message: ChatMessage, reference: Optional[str], duration: str, extend: bool) -> Result[Timer]:
    context = _get_context(message)
    if context.state.fail or context.value is None:
        return context.cast_to(Timer)

    seconds = parse_duration(duration)
    if seconds.state.fail or seconds.value is None:
        return seconds.cast_to(Timer)

    timer = _resolve_timer(context.value, reference)
    if timer.state.fail or timer.value is None:
        return timer

    return context.value.storage.shift(timer.value, seconds.value if extend else -seconds.value)


def add_timer_duration(message: ChatMessage, reference: Optional[str], duration: str) -> Result[Timer]:
    return _shift_timer(message, reference, duration, extend=True)


def sub_timer_duration(message: ChatMessage, reference: Optional[str], duration: str) -> Result[Timer]:
    return _shift_timer(message, reference, duration, extend=False)


def get_timers(message: ChatMessage) -> Result[list[Timer]]:
    context = _get_context(message)
    if context.state.fail or context.value is None:
        return context.cast_to(list[Timer])

    timers = context.value.storage.in_scope(context.value.scope)
    if not timers:
        return Result(ResultState.NO_TIMERS, None)

    return Result(ResultState.SUCCESS, timers)


def get_timer(message: ChatMessage, reference: str) -> Result[Timer]:
    context = _get_context(message)
    if context.state.fail or context.value is None:
        return context.cast_to(Timer)

    return _resolve_timer(context.value, reference)


def _get_stored_scope(timer: TimerDB) -> Optional[TimerScope]:
    if timer.channel_name is not None:
        return TwitchTimerScope(timer.bot_id, timer.channel_name)
    if timer.server_id is not None and timer.channel_id is not None:
        return DiscordTimerScope(timer.bot_id, timer.server_id, timer.channel_id)
    return None


def _get_stored_user(user: TimerDB | TimerMentionDB) -> Optional[UserRef]:
    if user.twitch_user_name is not None:
        return TwitchUserRef(name=user.twitch_user_name)
    if user.discord_user_id is not None:
        return DiscordUserRef(discord_id=user.discord_user_id)
    return None


def _is_platform_running(scope: TimerScope) -> bool:
    if isinstance(scope, TwitchTimerScope):
        return PROGRAMM_PARTS.twitch is not None
    return PROGRAMM_PARTS.discord is not None


def _get_connection(scope: TimerScope) -> Optional[_TimerConnection]:
    if isinstance(scope, TwitchTimerScope):
        if PROGRAMM_PARTS.twitch is None:
            return None
        for chat in PROGRAMM_PARTS.twitch.chats:
            if chat.bot_id == scope.bot_id and chat.channel_name == scope.channel_name:
                return _TimerConnection(chat.send_broadcast_message, chat.wait_until_ready)
        return None

    client = PROGRAMM_PARTS.discord
    if client is None:
        return None
    for server in client.servers:
        if server.bot_id == scope.bot_id and server.server_id == scope.server_id:
            return _TimerConnection(partial(client.send_channel_message, scope.channel_id), client.wait_until_ready)
    return None


def _restore_timer(storage: TimerStorage, stored: TimerDB, mentions: list[UserRef]) -> None:
    scope = _get_stored_scope(stored)
    if scope is not None and not _is_platform_running(scope):
        log_default(LogLevel.WARNING, f"Timer {stored.id} not restored, its platform is not running. Keeping it...")
        return

    starter = _get_stored_user(stored)
    connection = _get_connection(scope) if scope is not None else None
    if scope is None or starter is None or connection is None:
        log_default(LogLevel.WARNING, f"Timer {stored.id} not restored, its chat is not connected. Deleting it...")
        result = delete_timer_db(stored.id)
        if result.state.fail:
            log_default(LogLevel.ERROR, f"Failed to delete timer {stored.id}: {result.state.name}")
        return

    # translate the stored wall clock time into the monotonic clock of this process
    elapsed = max(0.0, time.time() - stored.started_at)
    storage.restore(
        Timer(
            id=stored.timer_number,
            name=stored.name,
            scope=scope,
            starter=starter,
            mentions=mentions,
            send=connection.send,
            started_at=time.monotonic() - elapsed,
            total_seconds=stored.total_seconds,
            db_id=stored.id,
            wait_until_ready=connection.wait_until_ready,
        )
    )


def restore_timers() -> None:
    """Restarts all stored timers. Must be called after the chats are created and before messages are handled."""
    if PROGRAMM_PARTS.timers is None:
        return

    timers = select_all_timers_db()
    if timers.state == ResultState.NO_DATA:
        return
    if timers.state.fail or timers.value is None:
        log_default(LogLevel.ERROR, f"Could not load timers: {timers.state.name}")
        return

    stored_mentions = select_all_timer_mentions_db()
    if stored_mentions.value is None or (stored_mentions.state.fail and stored_mentions.state != ResultState.NO_DATA):
        log_default(LogLevel.ERROR, f"Could not load timer mentions: {stored_mentions.state.name}")
        return

    mentions: dict[int, list[UserRef]] = {}
    for mention in sorted(stored_mentions.value, key=lambda entry: entry.id):
        user = _get_stored_user(mention)
        if user is not None:
            mentions.setdefault(mention.timer_id, []).append(user)

    for timer in timers.value:
        _restore_timer(PROGRAMM_PARTS.timers, timer, mentions.get(timer.id, []))


def max_message_length(message: ChatMessage) -> int:
    return TWITCH_MAX_MESSAGE_LENGTH if message.has_twitch_message else DISCORD_MAX_MESSAGE_LENGTH


def format_timer_list(timers: list[Timer], max_length: int) -> str:
    entries = [f"{timer.label}: {format_duration(timer.remaining_seconds)}" for timer in timers]

    text = ""
    for index, entry in enumerate(entries):
        candidate = entry if not text else f"{text} | {entry}"
        hidden_after = len(entries) - index - 1
        suffix = f" | ... and {hidden_after} more" if hidden_after else ""
        if len(candidate + suffix) > max_length:
            hidden = len(entries) - index
            return f"{text} | ... and {hidden} more" if text else f"... and {hidden} more"
        text = candidate

    return text


def format_timer_details(timer: Timer) -> str:
    return (
        f"Timer {timer.label} | elapsed: {format_duration(timer.elapsed_seconds)}"
        + f" | remaining: {format_duration(timer.remaining_seconds)}"
    )
