"""Timers are mirrored into the database and restored on startup."""

import asyncio
import time
from typing import Optional
from unittest.mock import AsyncMock
from unittest.mock import MagicMock

import pytest

from bot.chat.twitch_chat import TwitchChat
from bot.chat.types.user_ref import DiscordUserRef
from bot.chat.types.user_ref import TwitchUserRef
from bot.chat.types.user_ref import UserRef
from bot.core.terminate import terminate_programm
from bot.core.timer import restore_timers
from bot.core.types.programm_parts import PROGRAMM_PARTS
from bot.core.types.result import ResultState
from bot.core.types.timer import DiscordTimerScope
from bot.core.types.timer import Timer
from bot.core.types.timer import TimerScope
from bot.core.types.timer import TwitchTimerScope
from bot.core.types.timer_storage import TimerStorage
from bot.database.bot import delete_bot
from bot.database.database import Database
from bot.database.timer import select_all_timer_mentions
from bot.database.timer import select_all_timers
from bot.database.types.fields import FIELD_TIMER_STARTED_AT
from bot.database.types.fields import TABLE_TIMER_NAME
from bot.database.types.timer import TimerDB
from bot.database.types.timer import TimerMentionDB

TWITCH_SCOPE = TwitchTimerScope(1, "channel")
DISCORD_SCOPE = DiscordTimerScope(1, 10, 100)
ALICE = TwitchUserRef("alice")
BOB = TwitchUserRef("bob")
# real Discord ids do not fit into 32 bits
DISCORD_ALICE = DiscordUserRef(1234567890123456789)
DISCORD_BOB = DiscordUserRef(1234567890123456790)


class _Platforms:
    """Fake Twitch and Discord clients. The chats connect when `ready` is set."""

    def __init__(self) -> None:
        self.ready = asyncio.Event()

        async def _wait_until_ready() -> None:
            await self.ready.wait()

        self.twitch_chat = MagicMock(spec=TwitchChat)
        self.twitch_chat.bot_id = 1
        self.twitch_chat.channel_name = "channel"
        self.twitch_chat.wait_until_ready = _wait_until_ready
        self.twitch_chat.send_broadcast_message = AsyncMock()
        self.twitch = MagicMock()
        self.twitch.chats = [self.twitch_chat]
        self.twitch.terminate = AsyncMock()

        server = MagicMock()
        server.bot_id = 1
        server.server_id = 10
        self.discord = MagicMock()
        self.discord.servers = [server]
        self.discord.wait_until_ready = _wait_until_ready
        self.discord.send_channel_message = AsyncMock()
        self.discord.terminate = AsyncMock()


@pytest.fixture
def platforms(monkeypatch: pytest.MonkeyPatch, database: Database) -> _Platforms:
    instance = _Platforms()
    monkeypatch.setattr(PROGRAMM_PARTS, "twitch", instance.twitch)
    monkeypatch.setattr(PROGRAMM_PARTS, "discord", instance.discord)
    return instance


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch, database: Database) -> TimerStorage:
    return _new_storage(monkeypatch)


def _new_storage(monkeypatch: pytest.MonkeyPatch) -> TimerStorage:
    instance = TimerStorage(100)
    monkeypatch.setattr(PROGRAMM_PARTS, "timers", instance)
    return instance


def _start(
    storage: TimerStorage,
    scope: TimerScope = TWITCH_SCOPE,
    name: Optional[str] = None,
    starter: UserRef = ALICE,
    mentions: Optional[list[UserRef]] = None,
    seconds: int = 600,
) -> Timer:
    result = storage.start(scope, name, starter, mentions or [], AsyncMock(), seconds)
    assert result.state == ResultState.SUCCESS
    assert result.value is not None
    return result.value


def _stored_timers() -> list[TimerDB]:
    result = select_all_timers()
    assert result.state in (ResultState.SUCCESS, ResultState.NO_DATA)
    assert result.value is not None
    return result.value


def _stored_mentions() -> list[TimerMentionDB]:
    result = select_all_timer_mentions()
    assert result.state in (ResultState.SUCCESS, ResultState.NO_DATA)
    assert result.value is not None
    return result.value


def _age_stored_timers(database: Database, seconds: float) -> None:
    result = database.update(TABLE_TIMER_NAME, {}, {FIELD_TIMER_STARTED_AT: time.time() - seconds})
    assert result.state == ResultState.SUCCESS


# mirroring


@pytest.mark.asyncio
async def test_start_saves_twitch_timer(storage: TimerStorage) -> None:
    timer = _start(storage, name="pizza", mentions=[BOB])

    (stored,) = _stored_timers()
    assert stored.id == timer.db_id
    assert (stored.bot_id, stored.channel_name) == (1, "channel")
    assert (stored.server_id, stored.channel_id, stored.discord_user_id) == (None, None, None)
    assert (stored.timer_number, stored.name, stored.twitch_user_name) == (1, "pizza", "alice")
    assert stored.total_seconds == 600
    assert stored.started_at == pytest.approx(time.time(), abs=5)  # pyright: ignore [reportUnknownMemberType]

    (mention,) = _stored_mentions()
    assert (mention.timer_id, mention.twitch_user_name, mention.discord_user_id) == (stored.id, "bob", None)
    storage.cleanup()


@pytest.mark.asyncio
async def test_start_saves_discord_timer(storage: TimerStorage) -> None:
    _start(storage, DISCORD_SCOPE, starter=DISCORD_ALICE, mentions=[DISCORD_BOB])

    (stored,) = _stored_timers()
    assert (stored.bot_id, stored.server_id, stored.channel_id) == (1, 10, 100)
    assert (stored.channel_name, stored.name, stored.twitch_user_name) == (None, None, None)
    assert stored.discord_user_id == DISCORD_ALICE.discord_id

    (mention,) = _stored_mentions()
    assert (mention.twitch_user_name, mention.discord_user_id) == (None, DISCORD_BOB.discord_id)
    storage.cleanup()


@pytest.mark.asyncio
async def test_shift_updates_stored_timer(storage: TimerStorage) -> None:
    timer = _start(storage)
    other = _start(storage)

    storage.shift(timer, 60)
    storage.shift(timer, -120)

    assert {stored.id: stored.total_seconds for stored in _stored_timers()} == {timer.db_id: 540, other.db_id: 600}
    storage.cleanup()


@pytest.mark.asyncio
async def test_stop_deletes_only_this_timer_and_its_mentions(storage: TimerStorage) -> None:
    timer = _start(storage, mentions=[BOB])
    other = _start(storage, mentions=[BOB])

    storage.stop(timer)

    assert [stored.id for stored in _stored_timers()] == [other.db_id]
    assert [mention.timer_id for mention in _stored_mentions()] == [other.db_id]
    storage.cleanup()


@pytest.mark.asyncio
async def test_expiry_deletes_stored_timer(storage: TimerStorage) -> None:
    timer = _start(storage, seconds=100, mentions=[BOB])
    timer.started_at -= 99.9
    storage.shift(timer, 0)
    assert timer.task is not None
    await timer.task

    assert _stored_timers() == []
    assert _stored_mentions() == []


@pytest.mark.asyncio
async def test_deleting_a_bot_deletes_its_timers(storage: TimerStorage) -> None:
    _start(storage, mentions=[BOB])
    other = _start(storage, TwitchTimerScope(2, "channel"))

    result = delete_bot(1)
    assert result.state == ResultState.SUCCESS
    assert [stored.id for stored in _stored_timers()] == [other.db_id]
    assert _stored_mentions() == []
    storage.cleanup()


@pytest.mark.asyncio
async def test_timer_keeps_running_if_saving_fails(storage: TimerStorage) -> None:
    # bot 99 does not exist, so the foreign key constraint fails
    timer = _start(storage, TwitchTimerScope(99, "channel"))
    assert timer.db_id is None
    assert storage.in_scope(timer.scope) == [timer]

    result = storage.shift(timer, 60)
    assert result.state == ResultState.SUCCESS
    assert result.value is timer
    result = storage.stop(timer)
    assert result.state == ResultState.SUCCESS
    assert result.value is timer


@pytest.mark.asyncio
async def test_terminating_the_program_keeps_stored_timers(
    storage: TimerStorage, platforms: _Platforms, monkeypatch: pytest.MonkeyPatch
) -> None:
    timer = _start(storage, mentions=[BOB])

    # a real chat stops the timers of its channel when it terminates
    client = MagicMock()
    client.send_message = AsyncMock()
    chat = TwitchChat(client, 1, "channel")

    async def _terminate_twitch() -> None:
        await chat.terminate(MagicMock())

    platforms.twitch.terminate = _terminate_twitch
    monkeypatch.setattr(PROGRAMM_PARTS, "event_hub", None)
    await terminate_programm()

    assert storage.in_scope(TWITCH_SCOPE) == []
    assert [stored.id for stored in _stored_timers()] == [timer.db_id]
    assert len(_stored_mentions()) == 1


# restoring


@pytest.mark.parametrize(
    ("scope", "starter", "mentions"),
    [(TWITCH_SCOPE, ALICE, [BOB, TwitchUserRef("carol")]), (DISCORD_SCOPE, DISCORD_ALICE, [DISCORD_BOB])],
)
@pytest.mark.asyncio
async def test_restore_running_timer(
    database: Database,
    storage: TimerStorage,
    platforms: _Platforms,
    monkeypatch: pytest.MonkeyPatch,
    scope: TimerScope,
    starter: UserRef,
    mentions: list[UserRef],
) -> None:
    original = _start(storage, scope, name="pizza", starter=starter, mentions=mentions)
    storage.cleanup()
    _age_stored_timers(database, 200)

    restarted = _new_storage(monkeypatch)
    restore_timers()

    (timer,) = restarted.in_scope(scope)
    assert timer is not original
    assert (timer.id, timer.name, timer.db_id) == (1, "pizza", original.db_id)
    assert (timer.starter, timer.mentions) == (starter, mentions)
    assert timer.total_seconds == 600
    # the time while the bot was offline counts
    assert 398 <= timer.remaining_seconds <= 400

    # it is a normal timer again, all changes are mirrored
    result = restarted.shift(timer, 60)
    assert result.state == ResultState.SUCCESS
    assert result.value is timer
    assert [stored.total_seconds for stored in _stored_timers()] == [660]
    restarted.stop(timer)
    assert _stored_timers() == []


@pytest.mark.parametrize("scope", [TWITCH_SCOPE, DISCORD_SCOPE])
@pytest.mark.asyncio
async def test_restore_overdue_timer_sends_message_once_chat_is_ready(
    database: Database,
    storage: TimerStorage,
    platforms: _Platforms,
    monkeypatch: pytest.MonkeyPatch,
    scope: TimerScope,
) -> None:
    _start(storage, scope, name="pizza", mentions=[BOB])
    storage.cleanup()
    _age_stored_timers(database, 10_000)

    restarted = _new_storage(monkeypatch)
    restore_timers()
    (timer,) = restarted.in_scope(scope)
    assert timer.task is not None
    await asyncio.sleep(0.01)

    # not connected yet: nothing is sent and nothing is lost if the bot gets stopped now
    platforms.twitch_chat.send_broadcast_message.assert_not_called()
    platforms.discord.send_channel_message.assert_not_called()
    assert len(_stored_timers()) == 1

    platforms.ready.set()
    await timer.task

    text = "@alice @bob Timer #1 pizza (10m) is over."
    if isinstance(scope, TwitchTimerScope):
        platforms.twitch_chat.send_broadcast_message.assert_awaited_once_with(text)
        platforms.discord.send_channel_message.assert_not_called()
    else:
        platforms.discord.send_channel_message.assert_awaited_once_with(100, text)
        platforms.twitch_chat.send_broadcast_message.assert_not_called()
    assert restarted.in_scope(scope) == []
    assert _stored_timers() == []
    assert _stored_mentions() == []


@pytest.mark.asyncio
async def test_restore_continues_ids(
    storage: TimerStorage, platforms: _Platforms, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _start(storage)
    _start(storage)
    _start(storage)
    storage.stop(first)
    storage.cleanup()

    restarted = _new_storage(monkeypatch)
    restore_timers()

    assert [timer.id for timer in restarted.in_scope(TWITCH_SCOPE)] == [2, 3]
    assert _start(restarted).id == 4
    restarted.cleanup()


@pytest.mark.parametrize("scope", [TwitchTimerScope(1, "removed"), TwitchTimerScope(2, "channel")])
@pytest.mark.asyncio
async def test_restore_deletes_timers_of_disconnected_chats(
    storage: TimerStorage, platforms: _Platforms, monkeypatch: pytest.MonkeyPatch, scope: TimerScope
) -> None:
    # the second case is the same channel, but another bot
    _start(storage, scope)
    storage.cleanup()

    restarted = _new_storage(monkeypatch)
    restore_timers()

    assert restarted.in_scope(scope) == []
    assert _stored_timers() == []


@pytest.mark.asyncio
async def test_restore_keeps_timers_if_platform_is_not_running(
    storage: TimerStorage, platforms: _Platforms, monkeypatch: pytest.MonkeyPatch
) -> None:
    _start(storage, TWITCH_SCOPE)
    _start(storage, DISCORD_SCOPE)
    storage.cleanup()
    monkeypatch.setattr(PROGRAMM_PARTS, "twitch", None)

    restarted = _new_storage(monkeypatch)
    restore_timers()

    assert restarted.in_scope(TWITCH_SCOPE) == []
    assert len(restarted.in_scope(DISCORD_SCOPE)) == 1
    assert len(_stored_timers()) == 2
    restarted.cleanup()


@pytest.mark.asyncio
async def test_twitch_chat_is_ready_after_joining(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("bot.chat.twitch_chat._READY_POLL_INTERVAL_IN_SECONDS", 0.001)
    client = MagicMock()
    client.send_message = AsyncMock()
    client.join_room = AsyncMock()
    chat = TwitchChat(client, 1, "channel")

    waiting = asyncio.create_task(chat.wait_until_ready())
    await asyncio.sleep(0.01)
    assert not waiting.done()

    event = MagicMock()
    event.chat = client
    await chat._on_ready(event)  # type: ignore[reportPrivateUsage]
    await asyncio.wait_for(waiting, timeout=1)
