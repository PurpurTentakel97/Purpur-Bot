import asyncio
from typing import Optional
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from discord import Intents

from bot.chat.discord_client import DiscordClient
from bot.chat.discord_server import DiscordServer
from bot.chat.handle_commands import handle_build_in_command
from bot.chat.twitch_chat import TwitchChat
from bot.chat.types.user_ref import DiscordUserRef
from bot.chat.types.user_ref import TwitchUserRef
from bot.chat.types.user_ref import UserRef
from bot.core.discord_feature_flags import update_discord_feature_flags_by_id
from bot.core.timer import add_timer_duration as add_timer_duration_core
from bot.core.timer import check_timer_name
from bot.core.timer import format_timer_list
from bot.core.timer import get_timer as get_timer_core
from bot.core.timer import get_timers as get_timers_core
from bot.core.timer import parse_duration
from bot.core.timer import parse_start_arguments
from bot.core.timer import start_timer as start_timer_core
from bot.core.timer import stop_timer as stop_timer_core
from bot.core.timer import sub_timer_duration as sub_timer_duration_core
from bot.core.twitch_feature_flags import update_twitch_feature_flags_by_id
from bot.core.types.permission_level import PermissionLevel
from bot.core.types.programm_parts import PROGRAMM_PARTS
from bot.core.types.result import Result
from bot.core.types.result import ResultState
from bot.core.types.timer import DiscordTimerScope
from bot.core.types.timer import Timer
from bot.core.types.timer import TimerScope
from bot.core.types.timer import TwitchTimerScope
from bot.core.types.timer import format_duration
from bot.core.types.timer_storage import TimerStorage
from bot.database.types.feature_flags import FeatureFlagsDB
from bot.database.types.fields import FIELD_CAN_TIMER

# every timer gets mirrored into the database
pytestmark = pytest.mark.usefixtures("database")

TWITCH_SCOPE = TwitchTimerScope(1, "channel")
OTHER_TWITCH_SCOPE = TwitchTimerScope(1, "other")
DISCORD_SCOPE = DiscordTimerScope(1, 10, 100)
OTHER_BOT_SCOPE = TwitchTimerScope(2, "channel")
STARTER = TwitchUserRef("starter")


class _Sender:
    def __init__(self) -> None:
        self.messages: list[str] = []

    async def __call__(self, text: str) -> None:
        self.messages.append(text)


def _start(
    storage: TimerStorage,
    scope: TimerScope = TWITCH_SCOPE,
    name: Optional[str] = None,
    seconds: int = 600,
    sender: Optional[_Sender] = None,
    mentions: Optional[list[UserRef]] = None,
) -> Timer:
    result = storage.start(scope, name, STARTER, mentions or [], sender or _Sender(), seconds)
    assert result.state == ResultState.SUCCESS
    assert result.value is not None
    return result.value


# parse_duration


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10", 600),
        ("90s", 90),
        ("5m", 300),
        ("1h", 3600),
        ("1h30m", 5400),
        ("1h30m15s", 5415),
        ("2m5s", 125),
        ("1H30M", 5400),
        (" 5m ", 300),
    ],
)
def test_parse_duration_valid(text: str, expected: int) -> None:
    result = parse_duration(text)
    assert result.state == ResultState.SUCCESS
    assert result.value == expected


@pytest.mark.parametrize("text", ["", "abc", "5x", "m", "1.5", "-5", "5m1h", "1h 30m"])
def test_parse_duration_invalid(text: str) -> None:
    result = parse_duration(text)
    assert result.state == ResultState.INVALID_DURATION
    assert result.value is None


@pytest.mark.parametrize("text", ["0", "0s", "0h0m0s"])
def test_parse_duration_too_short(text: str) -> None:
    result = parse_duration(text)
    assert result.state == ResultState.DURATION_TOO_SHORT
    assert result.value is None


def test_parse_duration_overflow() -> None:
    result = parse_duration("9" * 400)
    assert result.state == ResultState.INVALID_DURATION
    assert result.value is None


# format_duration


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "0s"), (-5, "0s"), (59, "59s"), (60, "1m"), (3600, "1h"), (5350, "1h 29m 10s"), (3605, "1h 5s")],
)
def test_format_duration(seconds: int, expected: str) -> None:
    assert format_duration(seconds) == expected


# check_timer_name


def test_check_timer_name_valid() -> None:
    result = check_timer_name("Pizza")
    assert result.state == ResultState.SUCCESS
    assert result.value == "pizza"


@pytest.mark.parametrize("token", ["12", "@user", "<@123>", "10m", "1h30m"])
def test_check_timer_name_invalid(token: str) -> None:
    result = check_timer_name(token)
    assert result.state == ResultState.INVALID_TIMER_NAME
    assert result.value is None


# parse_start_arguments


def test_parse_start_arguments_duration_only() -> None:
    result = parse_start_arguments(["10m"], [], None, 20)
    assert result.state == ResultState.SUCCESS
    assert result.value is not None
    assert result.value.name is None
    assert result.value.seconds == 600
    assert result.value.mentions == []


def test_parse_start_arguments_name_and_duration() -> None:
    result = parse_start_arguments(["Pizza", "10"], [], None, 20)
    assert result.state == ResultState.SUCCESS
    assert result.value is not None
    assert result.value.name == "pizza"
    assert result.value.seconds == 600


@pytest.mark.parametrize(
    "tokens",
    [
        ["pizza", "5m", "@alice", "@bob"],
        ["@alice", "pizza", "@bob", "5m"],
        ["@alice", "@bob", "pizza", "5m"],
        ["pizza", "@alice", "5m", "@bob"],
    ],
)
def test_parse_start_arguments_mentions_at_any_position(tokens: list[str]) -> None:
    mentions: list[UserRef] = [TwitchUserRef("alice"), TwitchUserRef("bob")]
    result = parse_start_arguments(tokens, mentions, None, 20)
    assert result.state == ResultState.SUCCESS
    assert result.value is not None
    assert result.value.name == "pizza"
    assert result.value.seconds == 300
    assert result.value.mentions == mentions


def test_parse_start_arguments_removes_duplicates_and_bot() -> None:
    bot = DiscordUserRef(1)
    alice = DiscordUserRef(2)
    result = parse_start_arguments(["5m", "<@2>", "<@2>", "<@1>"], [alice, alice, bot], bot, 20)
    assert result.state == ResultState.SUCCESS
    assert result.value is not None
    assert result.value.name is None
    assert result.value.mentions == [alice]


@pytest.mark.parametrize("tokens", [[], ["@alice"]])
def test_parse_start_arguments_missing_duration(tokens: list[str]) -> None:
    result = parse_start_arguments(tokens, [TwitchUserRef("alice")], None, 20)
    assert result.state == ResultState.INVALID_DURATION
    assert result.value is None


def test_parse_start_arguments_too_many_arguments() -> None:
    result = parse_start_arguments(["pizza", "pasta", "5m"], [], None, 20)
    assert result.state == ResultState.TOO_MANY_ARGUMENTS
    assert result.value is None


def test_parse_start_arguments_too_many_mentions() -> None:
    mentions: list[UserRef] = [TwitchUserRef("alice"), TwitchUserRef("bob")]
    result = parse_start_arguments(["5m", "@alice", "@bob"], mentions, None, 1)
    assert result.state == ResultState.TOO_MANY_MENTIONS
    assert result.value is None


@pytest.mark.parametrize("tokens", [["10m", "pizza"], ["1h", "30m"], ["5", "10m"]])
def test_parse_start_arguments_invalid_name(tokens: list[str]) -> None:
    # the old order `<duration> [name]` and split durations end up here
    result = parse_start_arguments(tokens, [], None, 20)
    assert result.state == ResultState.INVALID_TIMER_NAME
    assert result.value is None


def test_parse_start_arguments_invalid_duration() -> None:
    result = parse_start_arguments(["pizza", "soon"], [], None, 20)
    assert result.state == ResultState.INVALID_DURATION
    assert result.value is None


# TimerStorage


@pytest.mark.asyncio
async def test_storage_start_assigns_ids_per_scope() -> None:
    storage = TimerStorage(100)
    first = _start(storage)
    second = _start(storage)
    other = _start(storage, OTHER_TWITCH_SCOPE)

    assert (first.id, second.id, other.id) == (1, 2, 1)
    assert storage.in_scope(TWITCH_SCOPE) == [first, second]
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_ids_are_not_reused_while_timers_run() -> None:
    storage = TimerStorage(100)
    first = _start(storage)
    _start(storage)
    storage.stop(first)
    third = _start(storage)

    assert third.id == 3
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_ids_reset_when_scope_is_empty() -> None:
    storage = TimerStorage(100)
    first = _start(storage)
    second = _start(storage)
    other = _start(storage, OTHER_TWITCH_SCOPE)
    storage.stop(first)
    storage.stop(second)

    assert _start(storage).id == 1
    # other scopes keep counting
    assert _start(storage, OTHER_TWITCH_SCOPE).id == other.id + 1
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_limit_per_bot() -> None:
    storage = TimerStorage(2)
    _start(storage)
    _start(storage, OTHER_TWITCH_SCOPE)

    result = storage.start(TWITCH_SCOPE, None, STARTER, [], _Sender(), 60)
    assert result.state == ResultState.TIMER_LIMIT_REACHED
    assert result.value is None

    # another bot has its own limit
    _start(storage, OTHER_BOT_SCOPE)
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_name_already_exists() -> None:
    storage = TimerStorage(100)
    _start(storage, name="pizza")

    result = storage.start(TWITCH_SCOPE, "pizza", STARTER, [], _Sender(), 60)
    assert result.state == ResultState.ALREADY_EXISTS
    assert result.value is None

    # the same name is fine in another scope
    _start(storage, OTHER_TWITCH_SCOPE, name="pizza")
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_find() -> None:
    storage = TimerStorage(100)
    timer = _start(storage, name="pizza")

    assert storage.find_by_id(TWITCH_SCOPE, timer.id) is timer
    assert storage.find_by_name(TWITCH_SCOPE, "pizza") is timer
    assert storage.find_by_id(OTHER_TWITCH_SCOPE, timer.id) is None
    assert storage.find_by_name(TWITCH_SCOPE, "pasta") is None
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_shift() -> None:
    storage = TimerStorage(100)
    timer = _start(storage, seconds=600)
    old_task = timer.task

    result = storage.shift(timer, 60)
    assert result.state == ResultState.SUCCESS
    assert result.value is timer
    assert timer.total_seconds == 660
    assert timer.task is not old_task

    result = storage.shift(timer, -120)
    assert result.state == ResultState.SUCCESS
    assert result.value is timer
    assert timer.total_seconds == 540
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_shift_reduction_too_large() -> None:
    storage = TimerStorage(100)
    timer = _start(storage, seconds=600)

    result = storage.shift(timer, -600)
    assert result.state == ResultState.REDUCTION_TOO_LARGE
    assert result.value is None
    assert timer.total_seconds == 600
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_stop() -> None:
    storage = TimerStorage(100)
    timer = _start(storage)
    task = timer.task
    assert task is not None

    result = storage.stop(timer)
    assert result.state == ResultState.SUCCESS
    assert result.value is timer
    assert storage.in_scope(TWITCH_SCOPE) == []

    with pytest.raises(asyncio.CancelledError):
        await task

    result = storage.stop(timer)
    assert result.state == ResultState.NO_DATA
    assert result.value is None


@pytest.mark.asyncio
async def test_storage_stop_all() -> None:
    storage = TimerStorage(100)
    _start(storage, TWITCH_SCOPE)
    _start(storage, OTHER_TWITCH_SCOPE)
    _start(storage, DISCORD_SCOPE)
    _start(storage, DiscordTimerScope(1, 10, 200))
    _start(storage, DiscordTimerScope(1, 11, 100))
    _start(storage, OTHER_BOT_SCOPE)

    storage.stop_all_for_scope(TWITCH_SCOPE)
    assert storage.in_scope(TWITCH_SCOPE) == []
    assert storage.count_for_bot(1) == 4

    storage.stop_all_for_discord_server(1, 10)
    assert storage.count_for_bot(1) == 2

    storage.stop_all_for_bot(1)
    assert storage.count_for_bot(1) == 0
    assert storage.count_for_bot(2) == 1

    storage.cleanup()
    assert storage.count_for_bot(2) == 0


@pytest.mark.asyncio
async def test_storage_expiry_sends_message_and_removes_timer() -> None:
    storage = TimerStorage(100)
    sender = _Sender()
    timer = _start(storage, name="pizza", seconds=100, sender=sender, mentions=[TwitchUserRef("alice")])

    # pretend the timer is almost over and let shift pick up the new end
    timer.started_at -= 99
    result = storage.shift(timer, 0)
    assert result.state == ResultState.SUCCESS
    assert result.value is timer
    assert timer.task is not None
    await timer.task

    assert sender.messages == ["@alice Timer #1 pizza (1m 40s) is over."]
    assert storage.in_scope(TWITCH_SCOPE) == []

    # the expired timer was the last one, so the IDs start at 1 again
    assert _start(storage).id == 1
    storage.cleanup()


@pytest.mark.asyncio
async def test_expired_message_without_mentions_tags_starter() -> None:
    storage = TimerStorage(100)
    timer = _start(storage, seconds=90)
    assert timer.expired_message() == "@starter Timer #1 (1m 30s) is over."
    storage.cleanup()


@pytest.mark.asyncio
async def test_expired_message_with_mentions_tags_only_mentions() -> None:
    storage = TimerStorage(100)
    timer = _start(storage, seconds=90, mentions=[TwitchUserRef("alice"), STARTER, TwitchUserRef("bob")])
    assert timer.expired_message() == "@alice @starter @bob Timer #1 (1m 30s) is over."
    storage.cleanup()


# bot isolation: a bot must never reach the timers of another bot, even in the same channel


@pytest.mark.parametrize(
    ("bot_1_scope", "bot_2_scope"),
    [
        (TwitchTimerScope(1, "channel"), TwitchTimerScope(2, "channel")),
        (DiscordTimerScope(1, 10, 100), DiscordTimerScope(2, 10, 100)),
    ],
)
@pytest.mark.asyncio
async def test_storage_bots_are_isolated_in_same_channel(bot_1_scope: TimerScope, bot_2_scope: TimerScope) -> None:
    storage = TimerStorage(100)
    timer_bot_2 = _start(storage, bot_2_scope, name="pizza")

    # nothing of bot 2 is visible for bot 1
    assert storage.in_scope(bot_1_scope) == []
    assert storage.find_by_id(bot_1_scope, timer_bot_2.id) is None
    assert storage.find_by_name(bot_1_scope, "pizza") is None

    # bot 1 gets its own ids and may use the same name
    timer_bot_1 = _start(storage, bot_1_scope, name="pizza")
    assert timer_bot_1.id == timer_bot_2.id == 1
    assert storage.find_by_id(bot_1_scope, 1) is timer_bot_1
    assert storage.find_by_name(bot_1_scope, "pizza") is timer_bot_1
    assert storage.find_by_id(bot_2_scope, 1) is timer_bot_2
    assert storage.find_by_name(bot_2_scope, "pizza") is timer_bot_2

    # stopping everything of bot 1 leaves bot 2 untouched
    storage.stop_all_for_scope(bot_1_scope)
    storage.stop_all_for_bot(1)
    assert storage.in_scope(bot_2_scope) == [timer_bot_2]
    assert timer_bot_2.task is not None
    assert not timer_bot_2.task.done()
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_discord_server_stop_is_isolated_per_bot() -> None:
    storage = TimerStorage(100)
    _start(storage, DiscordTimerScope(1, 10, 100))
    timer_bot_2 = _start(storage, DiscordTimerScope(2, 10, 100))

    storage.stop_all_for_discord_server(1, 10)

    assert storage.count_for_bot(1) == 0
    assert storage.in_scope(DiscordTimerScope(2, 10, 100)) == [timer_bot_2]
    storage.cleanup()


@pytest.mark.asyncio
async def test_storage_id_reset_is_isolated_per_bot() -> None:
    storage = TimerStorage(100)
    timer_bot_1 = _start(storage, TwitchTimerScope(1, "channel"))
    _start(storage, TwitchTimerScope(2, "channel"))
    _start(storage, TwitchTimerScope(2, "channel"))

    # bot 1 runs empty and resets, bot 2 keeps counting
    storage.stop(timer_bot_1)
    assert _start(storage, TwitchTimerScope(1, "channel")).id == 1
    assert _start(storage, TwitchTimerScope(2, "channel")).id == 3
    storage.cleanup()


def _core_message(bot_id: int, platform: str) -> MagicMock:
    message = MagicMock()
    message.bot_id = bot_id
    if platform == "twitch":
        chat = MagicMock(spec=TwitchChat)
        chat.channel_name = "channel"
        message.sender_chat = chat
        message.has_twitch_message = True
        message.has_discord_message = False
    else:
        message.has_twitch_message = False
        message.has_discord_message = True
        message.try_get_discord_server_id = MagicMock(return_value=10)
        message.try_get_discord_channel_id = MagicMock(return_value=100)
    return message


@pytest.mark.parametrize(
    ("platform", "bot_2_scope"),
    [("twitch", TwitchTimerScope(2, "channel")), ("discord", DiscordTimerScope(2, 10, 100))],
)
@pytest.mark.asyncio
async def test_core_bot_cannot_access_timers_of_other_bot(
    monkeypatch: pytest.MonkeyPatch, platform: str, bot_2_scope: TimerScope
) -> None:
    storage = TimerStorage(100)
    monkeypatch.setattr(PROGRAMM_PARTS, "timers", storage)
    timer_bot_2 = _start(storage, bot_2_scope, name="pizza", seconds=600)
    message_bot_1 = _core_message(1, platform)

    with patch("bot.core.timer.is_active_timer", return_value=True):
        timers = get_timers_core(message_bot_1)
        assert timers.state == ResultState.NO_TIMERS
        assert timers.value is None

        for reference in ("1", "pizza"):
            timer = get_timer_core(message_bot_1, reference)
            assert timer.state == ResultState.NO_DATA
            assert timer.value is None

            stopped = stop_timer_core(message_bot_1, reference)
            assert stopped.state == ResultState.NO_DATA
            assert stopped.value is None

            added = add_timer_duration_core(message_bot_1, reference, "5m")
            assert added.state == ResultState.NO_DATA
            assert added.value is None

            subbed = sub_timer_duration_core(message_bot_1, reference, "1m")
            assert subbed.state == ResultState.NO_DATA
            assert subbed.value is None

        # without a reference the single timer of the scope would be used, but bot 1 has none
        stopped = stop_timer_core(message_bot_1, None)
        assert stopped.state == ResultState.NO_TIMERS
        assert stopped.value is None

        added = add_timer_duration_core(message_bot_1, None, "5m")
        assert added.state == ResultState.NO_TIMERS
        assert added.value is None

        subbed = sub_timer_duration_core(message_bot_1, None, "1m")
        assert subbed.state == ResultState.NO_TIMERS
        assert subbed.value is None

        # the timer of bot 2 is still running and unchanged, and bot 2 itself can still reach it
        assert storage.in_scope(bot_2_scope) == [timer_bot_2]
        assert timer_bot_2.total_seconds == 600
        timer = get_timer_core(_core_message(2, platform), "pizza")
        assert timer.state == ResultState.SUCCESS
        assert timer.value is timer_bot_2

    storage.cleanup()


# format_timer_list


@pytest.mark.asyncio
async def test_format_timer_list() -> None:
    storage = TimerStorage(100)
    _start(storage, name="pizza", seconds=300)
    _start(storage, seconds=60)

    text = format_timer_list(storage.in_scope(TWITCH_SCOPE), 500)
    assert text == "#1 pizza: 5m | #2: 1m"
    storage.cleanup()


@pytest.mark.asyncio
async def test_format_timer_list_truncates() -> None:
    storage = TimerStorage(100)
    for _ in range(10):
        _start(storage, seconds=60)

    text = format_timer_list(storage.in_scope(TWITCH_SCOPE), 40)
    assert len(text) <= 40
    assert text.endswith("more")
    assert text.startswith("#1: 1m")
    storage.cleanup()


# feature flags


@pytest.mark.asyncio
async def test_turning_feature_flag_off_keeps_timers_running(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = TimerStorage(100)
    monkeypatch.setattr(PROGRAMM_PARTS, "timers", storage)
    twitch_timer = _start(storage, TWITCH_SCOPE)
    discord_timer = _start(storage, DISCORD_SCOPE)

    with (
        patch("bot.core.twitch_feature_flags.update_twitch_feature_flags_by_id_db") as mock_twitch,
        patch("bot.core.discord_feature_flags.update_discord_feature_flags_by_id_db") as mock_discord,
    ):
        mock_twitch.return_value = Result(ResultState.SUCCESS, None)
        mock_discord.return_value = Result(ResultState.SUCCESS, None)
        update_twitch_feature_flags_by_id(
            5,
            True,
            True,
            True,
            True,
            can_timer=False,
            command_access_level=PermissionLevel.SPECIAL_USER,
            alias_access_level=PermissionLevel.SPECIAL_USER,
            quote_access_level=PermissionLevel.USER,
            timer_access_level=PermissionLevel.SPECIAL_USER,
        )
        update_discord_feature_flags_by_id(
            5,
            True,
            True,
            True,
            True,
            can_timer=False,
            command_access_level=PermissionLevel.SPECIAL_USER,
            alias_access_level=PermissionLevel.SPECIAL_USER,
            quote_access_level=PermissionLevel.USER,
            timer_access_level=PermissionLevel.SPECIAL_USER,
        )

    assert mock_twitch.call_args.args[1][FIELD_CAN_TIMER] is False
    assert mock_discord.call_args.args[1][FIELD_CAN_TIMER] is False
    assert storage.in_scope(TWITCH_SCOPE) == [twitch_timer]
    assert storage.in_scope(DISCORD_SCOPE) == [discord_timer]
    storage.cleanup()


@pytest.mark.parametrize(("platform", "scope"), [("twitch", TWITCH_SCOPE), ("discord", DISCORD_SCOPE)])
@pytest.mark.asyncio
async def test_inactive_feature_only_blocks_start(
    monkeypatch: pytest.MonkeyPatch, platform: str, scope: TimerScope
) -> None:
    storage = TimerStorage(100)
    monkeypatch.setattr(PROGRAMM_PARTS, "timers", storage)
    timer = _start(storage, scope, name="pizza", seconds=600)
    message = _core_message(1, platform)

    with patch("bot.core.timer.is_active_timer", return_value=False):
        started = start_timer_core(message, ["5m"])
        assert started.state == ResultState.INACTIVE_FEATURE
        assert started.value is None
        assert storage.in_scope(scope) == [timer]

        timers = get_timers_core(message)
        assert timers.state == ResultState.SUCCESS
        assert timers.value == [timer]

        shown = get_timer_core(message, "pizza")
        assert shown.state == ResultState.SUCCESS
        assert shown.value is timer

        added = add_timer_duration_core(message, "pizza", "5m")
        assert added.state == ResultState.SUCCESS
        assert added.value is timer
        assert timer.total_seconds == 900

        subbed = sub_timer_duration_core(message, "pizza", "1m")
        assert subbed.state == ResultState.SUCCESS
        assert subbed.value is timer
        assert timer.total_seconds == 840

        stopped = stop_timer_core(message, "pizza")
        assert stopped.state == ResultState.SUCCESS
        assert stopped.value is timer
        assert storage.in_scope(scope) == []


# removing a Twitch channel or a Discord server


@pytest.mark.asyncio
async def test_twitch_chat_terminate_stops_timers(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = TimerStorage(100)
    monkeypatch.setattr(PROGRAMM_PARTS, "timers", storage)
    _start(storage, TWITCH_SCOPE)
    other_channel = _start(storage, OTHER_TWITCH_SCOPE)
    other_bot = _start(storage, OTHER_BOT_SCOPE)

    client = MagicMock()
    client.send_message = AsyncMock()
    await TwitchChat(client, 1, "channel").terminate(MagicMock())

    assert storage.in_scope(TWITCH_SCOPE) == []
    assert storage.in_scope(OTHER_TWITCH_SCOPE) == [other_channel]
    assert storage.in_scope(OTHER_BOT_SCOPE) == [other_bot]
    storage.cleanup()


@pytest.mark.asyncio
async def test_discord_remove_server_stops_timers(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = TimerStorage(100)
    monkeypatch.setattr(PROGRAMM_PARTS, "timers", storage)
    _start(storage, DISCORD_SCOPE)
    _start(storage, DiscordTimerScope(1, 10, 200))
    other_server = _start(storage, DiscordTimerScope(1, 11, 100))

    client = DiscordClient(intents=Intents.none(), token="token")
    server = DiscordServer(1, 10)
    client.connect_server(server)
    client.remove_server(server)

    assert storage.count_for_bot(1) == 1
    assert storage.in_scope(DiscordTimerScope(1, 11, 100)) == [other_server]
    storage.cleanup()


# handler routing and permissions


@pytest.fixture
def feature_flags() -> FeatureFlagsDB:
    return FeatureFlagsDB(
        id=1,
        bot_id=1,
        can_commands=True,
        can_alias=True,
        can_broadcast=True,
        can_twitch_live=True,
        can_quote=True,
        can_timer=True,
        command_access_level=PermissionLevel.SPECIAL_USER,
        alias_access_level=PermissionLevel.SPECIAL_USER,
        quote_access_level=PermissionLevel.USER,
        timer_access_level=PermissionLevel.SPECIAL_USER,
    )


def _message(text: str, permission_level: PermissionLevel) -> MagicMock:
    message = MagicMock()
    message.text = text
    message.bot_id = 1
    message.sender_permission_level = permission_level
    message.has_twitch_message = True
    message.has_discord_message = False
    message.to_response_message = lambda text: text  # type: ignore[reportUnknownLambdaType, assignment]
    return message


@pytest.mark.asyncio
async def test_handler_start_forwards_original_tokens(feature_flags: FeatureFlagsDB) -> None:
    message = _message("!CLOCK Start Pizza 1H30m @Alice", PermissionLevel.SPECIAL_USER)

    with patch("bot.chat.handle_commands_helper.start_timer") as mock_core:
        mock_core.return_value = Result(ResultState.NO_TIMERS, None)
        await handle_build_in_command(message, feature_flags)

    mock_core.assert_called_once_with(message, ["Pizza", "1H30m", "@Alice"])


@pytest.mark.parametrize(
    ("text", "core", "args"),
    [
        ("!clock stop", "stop_timer", (None,)),
        ("!clock stop Pizza", "stop_timer", ("Pizza",)),
        ("!clock add 5m", "add_timer_duration", (None, "5m")),
        ("!clock add 5", "add_timer_duration", (None, "5")),
        ("!clock add 2 5m", "add_timer_duration", ("2", "5m")),
        ("!clock add 2 5", "add_timer_duration", ("2", "5")),
        ("!clock sub 5m", "sub_timer_duration", (None, "5m")),
        ("!clock sub Pizza 5m", "sub_timer_duration", ("Pizza", "5m")),
    ],
)
@pytest.mark.asyncio
async def test_handler_vip_commands(
    feature_flags: FeatureFlagsDB, text: str, core: str, args: tuple[Optional[str], ...]
) -> None:
    message = _message(text, PermissionLevel.SPECIAL_USER)

    with patch(f"bot.chat.handle_commands_helper.{core}") as mock_core:
        mock_core.return_value = Result(ResultState.NO_TIMERS, None)
        await handle_build_in_command(message, feature_flags)

    mock_core.assert_called_once_with(message, *args)


@pytest.mark.parametrize("text", ["!clock start 5m", "!clock stop", "!clock add 5m", "!clock sub 5m"])
@pytest.mark.asyncio
async def test_handler_user_is_not_allowed(feature_flags: FeatureFlagsDB, text: str) -> None:
    message = _message(text, PermissionLevel.USER)

    with (
        patch("bot.chat.handle_commands_helper.start_timer") as mock_start,
        patch("bot.chat.handle_commands_helper.stop_timer") as mock_stop,
        patch("bot.chat.handle_commands_helper.add_timer_duration") as mock_add,
        patch("bot.chat.handle_commands_helper.sub_timer_duration") as mock_sub,
    ):
        response = await handle_build_in_command(message, feature_flags)

    assert response is not None
    assert "not allowed" in str(response)
    for mock in (mock_start, mock_stop, mock_add, mock_sub):
        mock.assert_not_called()


@pytest.mark.parametrize("text", ["!clock start", "!clock add", "!clock sub"])
@pytest.mark.asyncio
async def test_handler_vip_incomplete_shows_help(feature_flags: FeatureFlagsDB, text: str) -> None:
    message = _message(text, PermissionLevel.SPECIAL_USER)

    response = await handle_build_in_command(message, feature_flags)

    assert response is not None
    assert "Invalid command format" in str(response)


@pytest.mark.asyncio
async def test_handler_show_list_for_user(feature_flags: FeatureFlagsDB) -> None:
    message = _message("!clock show", PermissionLevel.USER)

    with patch("bot.chat.handle_commands_helper.get_timers") as mock_core:
        mock_core.return_value = Result(ResultState.NO_TIMERS, None)
        response = await handle_build_in_command(message, feature_flags)

    mock_core.assert_called_once_with(message)
    assert response == "Failed to show timers: there are no running timers."


@pytest.mark.asyncio
async def test_handler_show_single_for_user(feature_flags: FeatureFlagsDB) -> None:
    message = _message("!clock show Pizza", PermissionLevel.USER)

    with patch("bot.chat.handle_commands_helper.get_timer") as mock_core:
        mock_core.return_value = Result(ResultState.NO_DATA, None)
        await handle_build_in_command(message, feature_flags)

    mock_core.assert_called_once_with(message, "Pizza")


@pytest.mark.asyncio
async def test_handler_start_is_blocked_when_timers_are_disabled(feature_flags: FeatureFlagsDB) -> None:
    disabled_flags = feature_flags.model_copy(update={"can_timer": False})
    message = _message("!clock start 5m", PermissionLevel.SPECIAL_USER)

    with patch("bot.chat.handle_commands_helper.start_timer") as mock_core:
        response = await handle_build_in_command(message, disabled_flags)

    mock_core.assert_not_called()
    assert response == "timers are disabled in this chat."


@pytest.mark.parametrize(
    ("text", "core", "args"),
    [
        ("!clock stop", "stop_timer", (None,)),
        ("!clock add 5m", "add_timer_duration", (None, "5m")),
        ("!clock sub 5m", "sub_timer_duration", (None, "5m")),
        ("!clock show", "get_timers", ()),
        ("!clock show Pizza", "get_timer", ("Pizza",)),
    ],
)
@pytest.mark.asyncio
async def test_handler_running_timers_stay_usable_when_timers_are_disabled(
    feature_flags: FeatureFlagsDB, text: str, core: str, args: tuple[Optional[str], ...]
) -> None:
    disabled_flags = feature_flags.model_copy(update={"can_timer": False})
    message = _message(text, PermissionLevel.SPECIAL_USER)

    with patch(f"bot.chat.handle_commands_helper.{core}") as mock_core:
        mock_core.return_value = Result(ResultState.NO_TIMERS, None)
        await handle_build_in_command(message, disabled_flags)

    mock_core.assert_called_once_with(message, *args)


@pytest.mark.asyncio
async def test_handler_unknown_subcommand_shows_help(feature_flags: FeatureFlagsDB) -> None:
    message = _message("!clock foo", PermissionLevel.SPECIAL_USER)

    response = await handle_build_in_command(message, feature_flags)

    assert response is not None
    assert "Invalid command format" in str(response)
