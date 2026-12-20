from typing import Final
from typing import Optional

from bot.chat.handle_commands_helper import handle_alias_add
from bot.chat.handle_commands_helper import handle_alias_disable
from bot.chat.handle_commands_helper import handle_alias_edit_message
from bot.chat.handle_commands_helper import handle_alias_edit_name
from bot.chat.handle_commands_helper import handle_alias_enable
from bot.chat.handle_commands_helper import handle_alias_remove
from bot.chat.handle_commands_helper import handle_clock_add
from bot.chat.handle_commands_helper import handle_clock_show
from bot.chat.handle_commands_helper import handle_clock_show_all
from bot.chat.handle_commands_helper import handle_clock_start
from bot.chat.handle_commands_helper import handle_clock_stop
from bot.chat.handle_commands_helper import handle_clock_sub
from bot.chat.handle_commands_helper import handle_com_add
from bot.chat.handle_commands_helper import handle_com_disable
from bot.chat.handle_commands_helper import handle_com_edit_message
from bot.chat.handle_commands_helper import handle_com_edit_name
from bot.chat.handle_commands_helper import handle_com_enable
from bot.chat.handle_commands_helper import handle_com_remove
from bot.chat.handle_commands_helper import handle_counter_add
from bot.chat.handle_commands_helper import handle_counter_decrement
from bot.chat.handle_commands_helper import handle_counter_decrement_by
from bot.chat.handle_commands_helper import handle_counter_edit_count
from bot.chat.handle_commands_helper import handle_counter_edit_name
from bot.chat.handle_commands_helper import handle_counter_increment
from bot.chat.handle_commands_helper import handle_counter_increment_by
from bot.chat.handle_commands_helper import handle_counter_remove
from bot.chat.handle_commands_helper import handle_counter_reset
from bot.chat.handle_commands_helper import handle_counter_show
from bot.chat.handle_commands_helper import handle_quote_add
from bot.chat.handle_commands_helper import handle_quote_get
from bot.chat.types.message import ChatMessage
from bot.chat.types.message_response import ChatMessageResponse
from bot.core.commands import get_command_with_counter as get_command_core
from bot.core.types.cooldown import CommandCooldownKey
from bot.core.types.permission_level import PermissionLevel
from bot.core.types.programm_parts import PROGRAMM_PARTS
from bot.core.types.result import ResultState
from bot.database.types.feature_flags import FeatureFlagsDB
from bot.helpers.log import LogLevel
from bot.helpers.log import log_default

_VIEW_BASE_URL: Final = "https://purpur-bot.coder2k.net/view"
_HELP_URL: Final = "https://github.com/PurpurTentakel97/Purpur-Bot"
_DEFAULT_ERROR_MESSAGE: Final = f"Invalid command format. Lookup valid command formats here: {_HELP_URL}"


def _command_label(route: list[str]) -> str:
    """Command and subcommand (if given) for messages, e.g. '!com add' or '!quote'."""
    return " ".join(route[:2])


async def _handle_twitch_specific_command(command: str, tokens: list[str], message: ChatMessage) -> ChatMessageResponse:
    # everything after the command, in original casing
    payload: Final = tokens[1:]
    if len(payload) == 0:
        return message.to_response_message(_DEFAULT_ERROR_MESSAGE)

    if not message.has_twitch_message:
        return message.to_response_message("this command is only available in Twitch Chats.")

    if PROGRAMM_PARTS.twitch is None:
        return message.to_response_message("Twitch bot is not running.")

    if not message.sender_permission_level.is_permitted(PermissionLevel.MODERATOR):
        return message.to_response_message(
            f"{command} not allowed for permission level {message.sender_permission_level.to_dto().display_name}"
        )

    broadcaster_id: Final = message.try_get_twitch_broadcaster_id()
    if not broadcaster_id:
        return message.to_response_message("Failed to get broadcaster ID.")

    match command:
        case "!title":
            title: Final = " ".join(payload)
            return await PROGRAMM_PARTS.twitch.send_change_title(message, broadcaster_id, title)

        case "!game":
            game: Final = " ".join(payload)
            return await PROGRAMM_PARTS.twitch.send_change_game(message, broadcaster_id, game)

        case "!tags":
            return await PROGRAMM_PARTS.twitch.send_change_tags(message, broadcaster_id, payload)

        case _:
            return message.to_response_message(_DEFAULT_ERROR_MESSAGE)


def _handle_bot_specific_command(command: str, message: ChatMessage) -> ChatMessageResponse:
    match command:
        case "!coms":
            url: Final = f"{_VIEW_BASE_URL}/{message.bot_id}"
            return message.to_response_message(f"You can view all commands, counters, aliases and quotes here: {url}")
        case "!help":
            return message.to_response_message(
                f"Help for Purpur Bot: {_HELP_URL} or enter !coms to view all commands from this bot."
            )
        case _:
            return message.to_response_message(_DEFAULT_ERROR_MESSAGE)


def _handle_com_command(route: list[str], message: ChatMessage, feature_flags: FeatureFlagsDB) -> ChatMessageResponse:
    if not feature_flags.can_commands:
        return message.to_response_message("commands are disabled in this chat.")

    if not message.sender_permission_level.is_permitted(feature_flags.command_access_level):
        return message.to_response_message(
            f"{_command_label(route)} not allowed for permission level "
            + f"{message.sender_permission_level.to_dto().display_name}"
        )

    match route:
        case [_, "add", name, *text]:
            return handle_com_add(name, " ".join(text), message)

        case [_, "edit_message", name, *text]:
            return handle_com_edit_message(name, " ".join(text), message)

        case [_, "edit_name", old_name, new_name, *_]:  # *rest
            return handle_com_edit_name(old_name, new_name, message)

        case [_, "enable", name, *_]:  # *rest
            return handle_com_enable(name, message)

        case [_, "disable", name, *_]:  # *rest
            return handle_com_disable(name, message)

        case [_, "remove", name, *_]:  # *rest
            return handle_com_remove(name, message)

        case _:  # !com, *rest
            return message.to_response_message(_DEFAULT_ERROR_MESSAGE)


def _handle_counter_command(
    route: list[str], message: ChatMessage, feature_flags: FeatureFlagsDB
) -> ChatMessageResponse:
    if not feature_flags.can_commands:
        return message.to_response_message("counters are disabled in this chat.")

    if not message.sender_permission_level.is_permitted(feature_flags.command_access_level):
        return message.to_response_message(
            f"{_command_label(route)} not allowed for permission level "
            + f"{message.sender_permission_level.to_dto().display_name}"
        )

    match route:
        case [_, "add", name, *_]:
            return handle_counter_add(name, message)

        case [_, "reset", name, *_]:
            return handle_counter_reset(name, message)

        case [_, "remove", name, *_]:
            return handle_counter_remove(name, message)

        case [_, "show", name, *_]:
            return handle_counter_show(name, message)

        case [_, "increment", name, *_]:
            return handle_counter_increment(name, message)

        case [_, "increment_by", name, value, *_]:
            return handle_counter_increment_by(name, value, message)

        case [_, "decrement", name, *_]:
            return handle_counter_decrement(name, message)

        case [_, "decrement_by", name, value, *_]:
            return handle_counter_decrement_by(name, value, message)

        case [_, "edit_count", name, value, *_]:
            return handle_counter_edit_count(name, value, message)

        case [_, "edit_name", old_name, new_name, *_]:
            return handle_counter_edit_name(old_name, new_name, message)

        case _:
            return message.to_response_message(_DEFAULT_ERROR_MESSAGE)


def _handle_alias_command(route: list[str], message: ChatMessage, feature_flags: FeatureFlagsDB) -> ChatMessageResponse:
    if not feature_flags.can_alias:
        return message.to_response_message("aliases are disabled in this chat.")

    if not message.sender_permission_level.is_permitted(feature_flags.alias_access_level):
        return message.to_response_message(
            f"{_command_label(route)} not allowed for permission level "
            + f"{message.sender_permission_level.to_dto().display_name}"
        )

    match route:
        case [_, "add", name, *explanation]:
            return handle_alias_add(name, " ".join(explanation), message)

        case [_, "edit_name", old_name, new_name, *_]:
            return handle_alias_edit_name(old_name, new_name, message)

        case [_, "edit_message", name, *explanation]:
            return handle_alias_edit_message(name, " ".join(explanation), message)

        case [_, "enable", name, *_]:
            return handle_alias_enable(name, message)

        case [_, "disable", name, *_]:
            return handle_alias_disable(name, message)

        case [_, "remove", name, *_]:
            return handle_alias_remove(name, message)

        case _:
            return message.to_response_message(_DEFAULT_ERROR_MESSAGE)


def _handle_timer_command(route: list[str], message: ChatMessage, feature_flags: FeatureFlagsDB) -> ChatMessageResponse:
    # show is available for everyone, even if timers are disabled
    match route:
        case [_, "show"]:
            return handle_clock_show_all(message)

        case [_, "show", reference, *_]:
            return handle_clock_show(reference, message)

        case _:
            pass

    if not message.sender_permission_level.is_permitted(feature_flags.timer_access_level):
        return message.to_response_message(
            f"{_command_label(route)} not allowed for permission level "
            + f"{message.sender_permission_level.to_dto().display_name}"
        )

    # can_timer only blocks new timers, running timers can still be changed and stopped
    match route:
        case [_, "start", first, *rest]:  # [name] <duration> [@mentions]
            if not feature_flags.can_timer:
                return message.to_response_message("timers are disabled in this chat.")
            # start_timer parses name, duration and mentions itself
            return handle_clock_start([first, *rest], message)

        case [_, "stop"]:
            return handle_clock_stop(None, message)

        case [_, "stop", reference, *_]:
            return handle_clock_stop(reference, message)

        case [_, "add", duration]:
            return handle_clock_add(None, duration, message)

        case [_, "add", reference, duration, *_]:
            return handle_clock_add(reference, duration, message)

        case [_, "sub", duration]:
            return handle_clock_sub(None, duration, message)

        case [_, "sub", reference, duration, *_]:
            return handle_clock_sub(reference, duration, message)

        case _:
            return message.to_response_message(_DEFAULT_ERROR_MESSAGE)


async def _handle_quote_command(
    route: list[str], tokens: list[str], message: ChatMessage, feature_flags: FeatureFlagsDB
) -> ChatMessageResponse:
    if not feature_flags.can_quote:
        return message.to_response_message("quotes are disabled in this chat.")

    match route:
        case [_, "add", *text]:  # @mention *quote
            # only adding quotes needs the access level, getting quotes is available for everyone
            if not message.sender_permission_level.is_permitted(feature_flags.quote_access_level):
                return message.to_response_message(
                    f"{_command_label(route)} not allowed for permission level "
                    + f"{message.sender_permission_level.to_dto().display_name}"
                )
            # save_quote_by_message parses the mention itself
            return await handle_quote_add(" ".join(text), message)

        case [_, _, *_]:  # name
            # route lower-cases this position, `tokens` keeps the original casing for the user lookup
            return await handle_quote_get(tokens[1], message)

        case [_]:  # random quote
            return await handle_quote_get("", message)

        case _:
            return message.to_response_message(_DEFAULT_ERROR_MESSAGE)


async def handle_build_in_command(message: ChatMessage, feature_flags: FeatureFlagsDB) -> Optional[ChatMessageResponse]:
    # `route` is used for the matches. Only the command and subcommand are lower-cased,
    # so keywords match regardless of how the user cased them (e.g. "!QUOTE", "!Com Add"),
    # while everything after them (identifiers, references, ...) keeps its original casing.
    # `tokens` keeps the original casing everywhere, including the command itself. It is only
    # needed where the second position is a value, not a keyword (!title, !game, !tags, !quote <name>).
    tokens: Final = message.text.split()
    if len(tokens) == 0:
        log_default(LogLevel.ERROR, f"the command is empty. Ignoring command. | message: '{message}'")
        return None

    route: Final = [token.lower() for token in tokens[:2]] + tokens[2:]

    match route:
        case [("!title" | "!game" | "!tags") as com, *_]:
            return await _handle_twitch_specific_command(com, tokens, message)

        case [("!coms" | "!help") as com, *_]:
            return _handle_bot_specific_command(com, message)

        case ["!com", *_]:
            return _handle_com_command(route, message, feature_flags)

        case ["!counter", *_]:
            return _handle_counter_command(route, message, feature_flags)

        case ["!alias", *_]:
            return _handle_alias_command(route, message, feature_flags)

        case ["!clock", *_]:
            return _handle_timer_command(route, message, feature_flags)

        case ["!quote", *_]:
            return await _handle_quote_command(route, tokens, message, feature_flags)

        case _:
            return None


#


async def handle_custom_command(message: ChatMessage, feature_flags: FeatureFlagsDB) -> Optional[ChatMessageResponse]:
    parts = message.text.split()
    if len(parts) == 0:
        log_default(LogLevel.ERROR, f"the command is empty. Ignoring command. | message: '{message}'")
        return None

    if feature_flags.can_commands:
        cooldown_key = CommandCooldownKey(
            message.bot_id,
            parts[0],
            message.try_get_twitch_broadcaster_id() or "",
            message.try_get_discord_server_id() or 0,
            message.try_get_discord_channel_id() or 0,
        )
        if PROGRAMM_PARTS.cooldowns.command_response_cooldown.is_in_cooldown(cooldown_key):
            log_default(LogLevel.DEBUG, f"command in Cooldown | message: '{message}'")
            return None

        result = get_command_core(message, parts[0].lstrip("!"))
        if result.value is not None:
            if result.state.success:
                PROGRAMM_PARTS.cooldowns.command_response_cooldown.add(cooldown_key)
                return message.to_response_message(result.value.message)
            elif result.state == ResultState.PERMISSION_DENIED:
                return message.to_response_message(
                    "You are not allowed to use this command. This command has "
                    + f"{result.value.permission_level.name} permission level."
                )

    return None
