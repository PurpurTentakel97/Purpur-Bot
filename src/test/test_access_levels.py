"""Tests for the access levels and feature switches of the build in commands.

The handler tests check that every command family is gated by its own access
level and feature switch, and only by those. The database tests check that the
access levels are stored, defaulted and read back as `PermissionLevel`.
"""

from typing import Any
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from bot.chat.handle_commands import handle_build_in_command
from bot.core.discord_feature_flags import update_discord_feature_flags_by_id
from bot.core.twitch_feature_flags import update_twitch_feature_flags_by_id
from bot.core.types.permission_level import PermissionLevel
from bot.database.database import Database
from bot.database.discord import insert_discord_server
from bot.database.discord_feature_flags import insert_discord_feature_flags
from bot.database.discord_feature_flags import select_discord_feature_flags_by_id
from bot.database.twitch import insert_twitch_channel
from bot.database.twitch_feature_flags import insert_twitch_feature_flags
from bot.database.twitch_feature_flags import select_twitch_feature_flags_by_id
from bot.database.types.feature_flags import FeatureFlagsDB

# handler

# command, patched helper, access level field that gates the command
_GATED_COMMANDS: list[tuple[str, str, str]] = [
    ("!com enable foo", "handle_com_enable", "command_access_level"),
    ("!counter show foo", "handle_counter_show", "command_access_level"),
    ("!alias enable foo", "handle_alias_enable", "alias_access_level"),
    ("!quote add @foo says hi", "handle_quote_add", "quote_access_level"),
    ("!clock stop", "handle_clock_stop", "timer_access_level"),
]

_ACCESS_LEVEL_FIELDS: list[str] = [
    "command_access_level",
    "alias_access_level",
    "quote_access_level",
    "timer_access_level",
]

_ASYNC_HELPERS: set[str] = {"handle_quote_add"}


def _flags(**overrides: Any) -> FeatureFlagsDB:
    """All features on and every command available for everyone, unless overridden."""
    flags = FeatureFlagsDB(
        id=1,
        bot_id=1,
        can_commands=True,
        can_alias=True,
        can_broadcast=True,
        can_twitch_live=True,
        can_quote=True,
        can_timer=True,
        command_access_level=PermissionLevel.USER,
        alias_access_level=PermissionLevel.USER,
        quote_access_level=PermissionLevel.USER,
        timer_access_level=PermissionLevel.USER,
    )
    return flags.model_copy(update=overrides)


def _message(text: str, permission_level: PermissionLevel) -> MagicMock:
    message = MagicMock()
    message.text = text
    message.bot_id = 1
    message.sender_permission_level = permission_level
    message.to_response_message = lambda text: text  # type: ignore[reportUnknownLambdaType, assignment]
    return message


def _helper_mock(helper: str) -> MagicMock:
    if helper in _ASYNC_HELPERS:
        return AsyncMock(return_value="ok")
    return MagicMock(return_value="ok")


@pytest.mark.parametrize(("text", "helper", "field"), _GATED_COMMANDS)
@pytest.mark.parametrize("sender", [PermissionLevel.USER, PermissionLevel.SPECIAL_USER, PermissionLevel.MODERATOR])
@pytest.mark.asyncio
async def test_command_is_denied_below_its_access_level(
    text: str, helper: str, field: str, sender: PermissionLevel
) -> None:
    message = _message(text, sender)
    helper_mock = _helper_mock(helper)

    with patch(f"bot.chat.handle_commands.{helper}", new=helper_mock):
        response = await handle_build_in_command(message, _flags(**{field: PermissionLevel.ADMIN}))

    helper_mock.assert_not_called()
    assert response is not None
    assert "not allowed" in str(response)


@pytest.mark.parametrize(("text", "helper", "field"), _GATED_COMMANDS)
@pytest.mark.parametrize("sender", [PermissionLevel.MODERATOR, PermissionLevel.ADMIN])
@pytest.mark.asyncio
async def test_command_is_allowed_at_and_above_its_access_level(
    text: str, helper: str, field: str, sender: PermissionLevel
) -> None:
    message = _message(text, sender)
    helper_mock = _helper_mock(helper)

    with patch(f"bot.chat.handle_commands.{helper}", new=helper_mock):
        response = await handle_build_in_command(message, _flags(**{field: PermissionLevel.MODERATOR}))

    helper_mock.assert_called_once()
    assert response == "ok"


@pytest.mark.parametrize(
    ("text", "helper", "other_field"),
    [
        (text, helper, other_field)
        for text, helper, field in _GATED_COMMANDS
        for other_field in _ACCESS_LEVEL_FIELDS
        if other_field != field
    ],
)
@pytest.mark.asyncio
async def test_command_ignores_the_access_levels_of_other_features(text: str, helper: str, other_field: str) -> None:
    message = _message(text, PermissionLevel.USER)
    helper_mock = _helper_mock(helper)

    with patch(f"bot.chat.handle_commands.{helper}", new=helper_mock):
        response = await handle_build_in_command(message, _flags(**{other_field: PermissionLevel.ADMIN}))

    helper_mock.assert_called_once()
    assert response == "ok"


@pytest.mark.parametrize(
    ("text", "helper", "switch", "answer"),
    [
        ("!com enable foo", "handle_com_enable", "can_commands", "commands are disabled in this chat."),
        ("!counter show foo", "handle_counter_show", "can_commands", "counters are disabled in this chat."),
        ("!alias enable foo", "handle_alias_enable", "can_alias", "aliases are disabled in this chat."),
    ],
)
@pytest.mark.asyncio
async def test_command_is_blocked_when_its_feature_is_disabled(
    text: str, helper: str, switch: str, answer: str
) -> None:
    message = _message(text, PermissionLevel.ADMIN)
    helper_mock = _helper_mock(helper)

    with patch(f"bot.chat.handle_commands.{helper}", new=helper_mock):
        response = await handle_build_in_command(message, _flags(**{switch: False}))

    helper_mock.assert_not_called()
    assert response == answer


@pytest.mark.parametrize(
    ("text", "helper", "other_switch"),
    [
        ("!com enable foo", "handle_com_enable", "can_alias"),
        ("!counter show foo", "handle_counter_show", "can_alias"),
        ("!alias enable foo", "handle_alias_enable", "can_commands"),
    ],
)
@pytest.mark.asyncio
async def test_command_ignores_the_switches_of_other_features(text: str, helper: str, other_switch: str) -> None:
    message = _message(text, PermissionLevel.ADMIN)
    helper_mock = _helper_mock(helper)

    with patch(f"bot.chat.handle_commands.{helper}", new=helper_mock):
        response = await handle_build_in_command(message, _flags(**{other_switch: False}))

    helper_mock.assert_called_once()
    assert response == "ok"


# database


def _add_twitch_feature_flags(channel_name: str) -> int:
    channel = insert_twitch_channel(1, channel_name)
    assert channel.state.success
    assert channel.value is not None

    flags = insert_twitch_feature_flags(1, channel_name)
    assert flags.state.success
    assert flags.value is not None
    return flags.value


def _add_discord_feature_flags(server_id: int) -> int:
    server = insert_discord_server(1, server_id, "server")
    assert server.state.success
    assert server.value is not None

    flags = insert_discord_feature_flags(1, server_id)
    assert flags.state.success
    assert flags.value is not None
    return flags.value


def test_twitch_feature_flags_have_default_access_levels(database: Database) -> None:
    feature_flag_id = _add_twitch_feature_flags("channel")

    result = select_twitch_feature_flags_by_id(feature_flag_id)

    assert result.state.success
    assert result.value is not None
    assert result.value.command_access_level is PermissionLevel.SPECIAL_USER
    assert result.value.alias_access_level is PermissionLevel.SPECIAL_USER
    assert result.value.quote_access_level is PermissionLevel.USER
    assert result.value.timer_access_level is PermissionLevel.SPECIAL_USER


def test_discord_feature_flags_have_default_access_levels(database: Database) -> None:
    feature_flag_id = _add_discord_feature_flags(123)

    result = select_discord_feature_flags_by_id(feature_flag_id)

    assert result.state.success
    assert result.value is not None
    assert result.value.command_access_level is PermissionLevel.SPECIAL_USER
    assert result.value.alias_access_level is PermissionLevel.SPECIAL_USER
    assert result.value.quote_access_level is PermissionLevel.USER
    assert result.value.timer_access_level is PermissionLevel.SPECIAL_USER


def test_twitch_feature_flags_update_stores_access_levels(database: Database) -> None:
    feature_flag_id = _add_twitch_feature_flags("channel")

    update = update_twitch_feature_flags_by_id(
        feature_flag_id,
        can_commands=True,
        can_alias=True,
        can_broadcast=True,
        can_quote=True,
        can_timer=True,
        command_access_level=PermissionLevel.ADMIN,
        alias_access_level=PermissionLevel.MODERATOR,
        quote_access_level=PermissionLevel.SPECIAL_USER,
        timer_access_level=PermissionLevel.USER,
    )
    assert update.state.success
    assert update.value is None

    result = select_twitch_feature_flags_by_id(feature_flag_id)

    assert result.state.success
    assert result.value is not None
    assert result.value.command_access_level is PermissionLevel.ADMIN
    assert result.value.alias_access_level is PermissionLevel.MODERATOR
    assert result.value.quote_access_level is PermissionLevel.SPECIAL_USER
    assert result.value.timer_access_level is PermissionLevel.USER


def test_discord_feature_flags_update_stores_access_levels(database: Database) -> None:
    feature_flag_id = _add_discord_feature_flags(123)

    update = update_discord_feature_flags_by_id(
        feature_flag_id,
        can_commands=True,
        can_alias=True,
        can_twitch_live=False,
        can_quote=True,
        can_timer=True,
        command_access_level=PermissionLevel.ADMIN,
        alias_access_level=PermissionLevel.MODERATOR,
        quote_access_level=PermissionLevel.SPECIAL_USER,
        timer_access_level=PermissionLevel.USER,
    )
    assert update.state.success
    assert update.value is None

    result = select_discord_feature_flags_by_id(feature_flag_id)

    assert result.state.success
    assert result.value is not None
    assert result.value.command_access_level is PermissionLevel.ADMIN
    assert result.value.alias_access_level is PermissionLevel.MODERATOR
    assert result.value.quote_access_level is PermissionLevel.SPECIAL_USER
    assert result.value.timer_access_level is PermissionLevel.USER


def test_feature_flags_update_only_changes_its_own_row(database: Database) -> None:
    first_id = _add_twitch_feature_flags("first")
    second_id = _add_twitch_feature_flags("second")

    update = update_twitch_feature_flags_by_id(
        first_id,
        can_commands=True,
        can_alias=True,
        can_broadcast=True,
        can_quote=True,
        can_timer=True,
        command_access_level=PermissionLevel.ADMIN,
        alias_access_level=PermissionLevel.ADMIN,
        quote_access_level=PermissionLevel.ADMIN,
        timer_access_level=PermissionLevel.ADMIN,
    )
    assert update.state.success
    assert update.value is None

    result = select_twitch_feature_flags_by_id(second_id)

    assert result.state.success
    assert result.value is not None
    assert result.value.command_access_level is PermissionLevel.SPECIAL_USER
    assert result.value.alias_access_level is PermissionLevel.SPECIAL_USER
    assert result.value.quote_access_level is PermissionLevel.USER
    assert result.value.timer_access_level is PermissionLevel.SPECIAL_USER
