"""Tests for the counter result handling when saving or updating a command.

If creating the counters of a command message fails, the command must not be
saved or updated, and the failure state of the counter must be returned.
"""

from collections.abc import Callable

import pytest

from bot.core import commands
from bot.core.commands import get_command
from bot.core.commands import save_command
from bot.core.commands import update_command_by_id
from bot.core.commands import update_command_message
from bot.core.counter import get_counter
from bot.core.counter import save_counter
from bot.core.types.result import Result
from bot.core.types.result import ResultState
from bot.database.database import Database
from bot.database.types.counter import CounterDB

_BOT_ID = 1
_OLD_MESSAGE = "old message"
_NEW_MESSAGE = "count: {first} {second}"


def _failing_save_counter(state: ResultState) -> Callable[[int, str], Result[CounterDB]]:
    """Creates the counter `first` for real and fails for every other counter."""

    def fake(bot_id: int, name: str) -> Result[CounterDB]:
        if name == "first":
            return save_counter(bot_id, name)
        return Result(state, None)

    return fake


def _assert_no_counters() -> None:
    for name in ("first", "second"):
        result = get_counter(_BOT_ID, name)
        assert result.state == ResultState.NO_DATA
        assert result.value is None


def _assert_command_message(message: str) -> None:
    result = get_command(_BOT_ID, "foo")
    assert result.state == ResultState.SUCCESS
    assert result.value is not None
    assert result.value.message == message


# (counter state, expected command state)
_FAILURES: list[tuple[ResultState, ResultState]] = [
    (ResultState.ERROR, ResultState.ERROR),
    (ResultState.RESERVED_NAME, ResultState.RESERVED_NAME),
    (ResultState.SUCCESS, ResultState.COUNTER_ERROR),  # success without a value is a failure
]


@pytest.mark.parametrize(("counter_state", "expected_state"), _FAILURES)
def test_save_command_is_not_saved_on_counter_failure(
    database: Database, monkeypatch: pytest.MonkeyPatch, counter_state: ResultState, expected_state: ResultState
) -> None:
    monkeypatch.setattr(commands, "save_counter", _failing_save_counter(counter_state))

    result = save_command(_BOT_ID, "foo", _NEW_MESSAGE)

    assert result.state == expected_state
    assert result.value is None
    command = get_command(_BOT_ID, "foo")
    assert command.state == ResultState.NO_DATA
    assert command.value is None
    _assert_no_counters()


@pytest.mark.parametrize(("counter_state", "expected_state"), _FAILURES)
def test_update_command_message_is_not_updated_on_counter_failure(
    database: Database, monkeypatch: pytest.MonkeyPatch, counter_state: ResultState, expected_state: ResultState
) -> None:
    saved = save_command(_BOT_ID, "foo", _OLD_MESSAGE)
    assert saved.state == ResultState.SUCCESS
    assert saved.value is not None
    monkeypatch.setattr(commands, "save_counter", _failing_save_counter(counter_state))

    result = update_command_message(_BOT_ID, "foo", _NEW_MESSAGE)

    assert result.state == expected_state
    assert result.value is None
    _assert_command_message(_OLD_MESSAGE)
    _assert_no_counters()


@pytest.mark.parametrize(("counter_state", "expected_state"), _FAILURES)
def test_update_command_by_id_is_not_updated_on_counter_failure(
    database: Database, monkeypatch: pytest.MonkeyPatch, counter_state: ResultState, expected_state: ResultState
) -> None:
    saved = save_command(_BOT_ID, "foo", _OLD_MESSAGE)
    assert saved.state == ResultState.SUCCESS
    assert saved.value is not None
    monkeypatch.setattr(commands, "save_counter", _failing_save_counter(counter_state))

    result = update_command_by_id(_BOT_ID, saved.value.id, "foo", _NEW_MESSAGE, True)

    assert result.state == expected_state
    assert result.value is None
    _assert_command_message(_OLD_MESSAGE)
    _assert_no_counters()


def test_update_command_message_creates_counters_on_success(database: Database) -> None:
    saved = save_command(_BOT_ID, "foo", _OLD_MESSAGE)
    assert saved.state == ResultState.SUCCESS
    assert saved.value is not None

    result = update_command_message(_BOT_ID, "foo", _NEW_MESSAGE)

    assert result.state == ResultState.SUCCESS
    assert result.value is not None
    assert result.value.message == _NEW_MESSAGE
    for name in ("first", "second"):
        counter = get_counter(_BOT_ID, name)
        assert counter.state == ResultState.SUCCESS
        assert counter.value is not None
