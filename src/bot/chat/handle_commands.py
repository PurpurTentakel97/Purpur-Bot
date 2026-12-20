from typing import Optional

from bot.chat.types.message import ChatMessage
from bot.chat.types.message_response import ChatMessageResponse
from bot.core.alias_dict import add_alias as add_alias_core
from bot.core.alias_dict import delete_alias as delete_alias_core
from bot.core.alias_dict import disable_alias_by_bot_id as disable_alias_by_bot_id_core
from bot.core.alias_dict import edit_dict_alias as edit_dict_alias_core
from bot.core.alias_dict import edit_dict_explanation as edit_dict_explanation_core
from bot.core.alias_dict import enable_alias_by_bot_id as enable_alias_by_bot_id_core
from bot.core.commands import delete_command as delete_command_core
from bot.core.commands import disable_command_by_bot_id as disable_command_by_bot_id_core
from bot.core.commands import enable_command_by_bot_id as enable_command_by_bot_id_core
from bot.core.commands import get_command_with_counter as get_command_core
from bot.core.commands import save_command as save_command_core
from bot.core.commands import update_command_message as update_command_message_core
from bot.core.commands import update_command_name as update_command_name_core
from bot.core.counter import decrement_counter as decrement_counter_core
from bot.core.counter import decrement_counter_by as decrement_counter_by_core
from bot.core.counter import delete_counter as delete_counter_core
from bot.core.counter import edit_counter_name as edit_counter_name_core
from bot.core.counter import edit_counter_value as edit_counter_value_core
from bot.core.counter import get_counter as get_counter_core
from bot.core.counter import increment_counter as increment_counter_core
from bot.core.counter import increment_counter_by as increment_counter_by_core
from bot.core.counter import reset_counter as reset_counter_core
from bot.core.counter import save_counter as save_counter_core
from bot.core.quote import get_quote
from bot.core.quote import save_quote_by_message
from bot.core.timer import add_timer_duration as add_timer_duration_core
from bot.core.timer import format_timer_details
from bot.core.timer import format_timer_list
from bot.core.timer import get_timer as get_timer_core
from bot.core.timer import get_timers as get_timers_core
from bot.core.timer import max_message_length
from bot.core.timer import start_timer as start_timer_core
from bot.core.timer import stop_timer as stop_timer_core
from bot.core.timer import sub_timer_duration as sub_timer_duration_core
from bot.core.types.cooldown import CommandCooldownKey
from bot.core.types.permission_level import PermissionLevel
from bot.core.types.programm_parts import PROGRAMM_PARTS
from bot.core.types.result import ResultState
from bot.core.types.timer import format_duration
from bot.database.types.feature_flags import FeatureFlagsDB
from bot.helpers.log import LogLevel
from bot.helpers.log import log_default


def _to_int(value: str) -> Optional[int]:
    try:
        return int(value)
    except ValueError:
        return None


def _result_lookup(state: ResultState) -> str:
    match state:
        case ResultState.WHITESPACE_ERROR:
            return "the identifier contains whitespace."
        case ResultState.ALREADY_EXISTS:
            return "the identifier already exists."
        case ResultState.EMPTY_NAME:
            return "the identifier is empty."
        case ResultState.EMPTY_MESSAGE:
            return "the message is empty."
        case ResultState.STILL_IN_USE:
            return "the identifier is still in use."
        case ResultState.NO_DATA:
            return "unknown identifier."
        case ResultState.RESERVED_NAME:
            return "the identifier is reserved."
        case ResultState.USER_NOT_FOUND:
            return "user not found."
        case ResultState.NO_QUOTES_FOUND:
            return "this user does not have any Quotes."
        case ResultState.NO_QUOTES:
            return "there are no quotes yet."
        case ResultState.INACTIVE_FEATURE:
            return "this feature is not enabled."
        case ResultState.SPLITTABLE_ALIAS:
            return (
                "The alias itself can be split into several parts."
                + "Use only aliases that consist of letters or numbers."
            )
        case ResultState.INVALID_DURATION:
            return "invalid duration. Use e.g. '10' (minutes), '90s', '5m' or '1h30m'."
        case ResultState.DURATION_TOO_SHORT:
            return "the duration must be at least 1 second."
        case ResultState.INVALID_TIMER_NAME:
            return "invalid name. A name must not be a number, a duration or a mention."
        case ResultState.TOO_MANY_ARGUMENTS:
            return "too many arguments. Use '[name] <duration>' plus optional mentions."
        case ResultState.TOO_MANY_MENTIONS:
            return "too many mentions."
        case ResultState.TIMER_LIMIT_REACHED:
            return "the maximum number of running timers is reached."
        case ResultState.NO_TIMERS:
            return "there are no running timers."
        case ResultState.AMBIGUOUS_TIMER:
            return "multiple timers, specify an id or name."
        case ResultState.REDUCTION_TOO_LARGE:
            return "the timer would end immediately. Use '!clock stop' instead."

        case _:
            return "internal error"


async def handle_build_in_command(message: ChatMessage, feature_flags: FeatureFlagsDB) -> Optional[ChatMessageResponse]:
    # `tokens` keeps the original casing for identifiers and free-text payloads.
    # `route` is only used for the match below, so command and subcommand keywords
    # match regardless of how the user cased them (e.g. "!QUOTE", "!Com Add").
    tokens = message.text.split()
    if len(tokens) == 0:
        log_default(LogLevel.ERROR, f"the command is empty. Ignoring command. | message: '{message}'")
        return None

    route = [token.lower() for token in tokens]

    # permission level admin
    # currently there are no admin level commands

    # permission level moderator
    if message.sender_permission_level.is_permitted(PermissionLevel.MODERATOR):
        match route:
            # twitch-specific commands
            case ["!title", *title]:
                title = tokens[1:]
                if not message.has_twitch_message:
                    return message.to_response_message("This command is only available in Twitch Chats.")
                if PROGRAMM_PARTS.twitch is None:
                    return message.to_response_message("Twitch bot is not running.")

                broadcaster_id = message.try_get_twitch_broadcaster_id()
                if broadcaster_id is None:
                    return message.to_response_message("Failed to get broadcaster ID.")

                new_title = " ".join(title)
                if not new_title:
                    return message.to_response_message("Invalid title. Use '!title <new_title>'")

                return await PROGRAMM_PARTS.twitch.send_change_title(message, broadcaster_id, new_title)

            case ["!game", *game]:
                game = tokens[1:]
                if not message.has_twitch_message:
                    return message.to_response_message("This command is only available in Twitch chat.")
                if PROGRAMM_PARTS.twitch is None:
                    return message.to_response_message("Twitch bot is not running.")

                broadcaster_id = message.try_get_twitch_broadcaster_id()
                if not broadcaster_id:
                    return message.to_response_message("Failed to get broadcaster ID.")

                new_game = " ".join(game)
                if not new_game:
                    return message.to_response_message("Invalid game. Use '!game <new_game>'")

                return await PROGRAMM_PARTS.twitch.send_change_game(message, broadcaster_id, new_game)

            case ["!tags", *tags]:
                tags = tokens[1:]
                if not message.has_twitch_message:
                    return message.to_response_message("This command is only available in Twitch chat.")

                if PROGRAMM_PARTS.twitch is None:
                    return message.to_response_message("Twitch bot is not running.")

                broadcaster_id = message.try_get_twitch_broadcaster_id()
                if not broadcaster_id:
                    return message.to_response_message("Failed to get broadcaster ID.")

                if not tags:
                    return message.to_response_message("Invalid tags. Use '!tags <tag1> <tag2> ...'")

                return await PROGRAMM_PARTS.twitch.send_change_tags(message, broadcaster_id, tags)

            case _:
                pass

    # permission level special user
    if message.sender_permission_level.is_permitted(PermissionLevel.SPECIAL_USER):
        match route:
            # command
            case ["!com", "add", command_name, *msg]:
                command_name = tokens[2]
                msg = tokens[3:]
                command_message = " ".join(msg)
                result = save_command_core(message.bot_id, command_name, command_message)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Command '{result.value.command}' saved successfully.")
                return message.to_response_message(f"Failed to save command: {_result_lookup(result.state)}")

            case ["!com", "edit_message", command_name, *msg]:
                command_name = tokens[2]
                msg = tokens[3:]
                command_message = " ".join(msg)
                result = update_command_message_core(message.bot_id, command_name, command_message)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Command '{result.value.command}' edited successfully.")
                return message.to_response_message(f"Failed to edit command message: {_result_lookup(result.state)}")

            case ["!com", "edit_name", old_command_name, new_command_name, *_]:
                old_command_name = tokens[2]
                new_command_name = tokens[3]
                result = update_command_name_core(message.bot_id, old_command_name, new_command_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Command '{old_command_name.strip().lower()}'"
                        + f" renamed successfully to '{result.value.command}'."
                    )
                return message.to_response_message(f"Failed to rename command: {_result_lookup(result.state)}")

            case ["!com", "enable", command_name, *_]:
                command_name = tokens[2]
                result = enable_command_by_bot_id_core(message.bot_id, command_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Command '{result.value.command}' enabled successfully.")
                return message.to_response_message(f"Failed to enable command: {_result_lookup(result.state)}")

            case ["!com", "disable", command_name, *_]:
                command_name = tokens[2]
                result = disable_command_by_bot_id_core(message.bot_id, command_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Command '{result.value.command}' disabled successfully.")
                return message.to_response_message(f"Failed to disable command: {_result_lookup(result.state)}")

            case ["!com", "remove", command_name, *_]:
                command_name = tokens[2]
                result = delete_command_core(message.bot_id, command_name)
                if result.state.success:
                    return message.to_response_message(
                        f"Command '{command_name.strip().lower()}' deleted successfully."
                    )
                return message.to_response_message(f"Failed to delete command: {_result_lookup(result.state)}")

            case ["!com", *_]:
                return message.to_response_message(
                    "Invalid command format. Use '!com add|edit|remove <command_name> <command_message>'"
                )

            # counter
            case ["!counter", "add", counter_name, *_]:
                counter_name = tokens[2]
                result = save_counter_core(message.bot_id, counter_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Counter '{result.value.name}' created successfully.")
                return message.to_response_message(f"Failed to create counter: {_result_lookup(result.state)}")

            case ["!counter", "reset", counter_name, *_]:
                counter_name = tokens[2]
                result = reset_counter_core(message.bot_id, counter_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Counter '{result.value.name}' reset successfully.")
                return message.to_response_message(f"Failed to reset counter: {_result_lookup(result.state)}")

            case ["!counter", "remove", counter_name, *_]:
                counter_name = tokens[2]
                result = delete_counter_core(message.bot_id, counter_name)
                if result.state.success:
                    return message.to_response_message(
                        f"Counter '{counter_name.strip().lower()}' deleted successfully."
                    )
                return message.to_response_message(f"Failed to delete counter: {_result_lookup(result.state)}")

            case ["!counter", "show", counter_name, *_]:
                counter_name = tokens[2]
                result = get_counter_core(message.bot_id, counter_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Counter '{result.value.name}': {result.value.count}")
                return message.to_response_message(f"Failed to show counter: {_result_lookup(result.state)}")

            case ["!counter", "increment", counter_name, *_]:
                counter_name = tokens[2]
                result = increment_counter_core(message.bot_id, counter_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Counter '{result.value.name}' incremented successfully to '{result.value.count}'."
                    )
                return message.to_response_message(f"Failed to increment counter: {_result_lookup(result.state)}")

            case ["!counter", "increment_by", counter_name, value, *_]:
                counter_name = tokens[2]
                value = tokens[3]
                v = _to_int(value)
                if v is None:
                    return message.to_response_message("Invalid value. Must be a number.")

                result = increment_counter_by_core(message.bot_id, counter_name, v)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Counter '{result.value.name}' incremented by '{v}' successfully to '{result.value.count}'."
                    )
                return message.to_response_message(f"Failed to increment counter: {_result_lookup(result.state)}")

            case ["!counter", "decrement", counter_name, *_]:
                counter_name = tokens[2]
                result = decrement_counter_core(message.bot_id, counter_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Counter '{result.value.name}' decremented successfully to '{result.value.count}'."
                    )
                return message.to_response_message(f"Failed to decrement counter: {_result_lookup(result.state)}")

            case ["!counter", "decrement_by", counter_name, value, *_]:
                counter_name = tokens[2]
                value = tokens[3]
                v = _to_int(value)
                if v is None:
                    return message.to_response_message("Invalid value. Must be a number.")

                result = decrement_counter_by_core(message.bot_id, counter_name, v)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Counter '{result.value.name}' decremented by '{v}' successfully to '{result.value.count}'."
                    )
                return message.to_response_message(f"Failed to decrement counter: {_result_lookup(result.state)}")

            case ["!counter", "edit_count", counter_name, value, *_]:
                counter_name = tokens[2]
                value = tokens[3]
                v = _to_int(value)
                if v is None:
                    return message.to_response_message("Invalid value. Must be a number.")

                result = edit_counter_value_core(message.bot_id, counter_name, v)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Counter '{result.value.name}' set to '{result.value.count}'.")
                return message.to_response_message(f"Failed to set counter value: {_result_lookup(result.state)}")

            case ["!counter", "edit_name", counter_name, new_name, *_]:
                counter_name = tokens[2]
                new_name = tokens[3]
                result = edit_counter_name_core(message.bot_id, counter_name, new_name)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Counter '{result.value.name}' renamed to '{result.value.name}'."
                    )
                return message.to_response_message(f"Failed to rename counter: {_result_lookup(result.state)}")

            case ["!counter", *_]:
                return message.to_response_message(
                    "Invalid command format. Use '!counter"
                    + " add|reset|remove|show|increment|decrement|edit_name|edit_count <counter_name> <new_value>'"
                )

            # dict
            case ["!alias", "add", alias, *msg]:
                alias = tokens[2]
                msg = tokens[3:]
                command_message = " ".join(msg)
                result = add_alias_core(message.bot_id, alias, command_message)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Alias '{result.value.alias}' added with explanation '{result.value.explanation}'."
                    )
                return message.to_response_message(f"Failed to add alias: {_result_lookup(result.state)}")

            case ["!alias", "edit_name", old_alias, new_alias, *_]:
                old_alias = tokens[2]
                new_alias = tokens[3]
                result = edit_dict_alias_core(message.bot_id, old_alias, new_alias)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Alias '{old_alias}' updated to '{new_alias}'.")
                return message.to_response_message(f"Failed to edit alias: {_result_lookup(result.state)}")

            case ["!alias", "edit_message", alias, *msg]:
                alias = tokens[2]
                msg = tokens[3:]
                command_message = " ".join(msg)
                result = edit_dict_explanation_core(message.bot_id, alias, command_message)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Alias '{alias}' updated to explanation '{command_message}'.")
                return message.to_response_message(f"Failed to edit alias explanation: {_result_lookup(result.state)}")

            case ["!alias", "enable", alias, *_]:
                alias = tokens[2]
                result = enable_alias_by_bot_id_core(message.bot_id, alias)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Alias '{alias}' enabled successfully.")
                return message.to_response_message(f"Failed to enable alias: {_result_lookup(result.state)}")

            case ["!alias", "disable", alias, *_]:
                alias = tokens[2]
                result = disable_alias_by_bot_id_core(message.bot_id, alias)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Alias '{alias}' disabled successfully.")
                return message.to_response_message(f"Failed to disable alias: {_result_lookup(result.state)}")

            case ["!alias", "remove", alias, *_]:
                alias = tokens[2]
                result = delete_alias_core(message.bot_id, alias)
                if result.state.success:
                    return message.to_response_message(f"Alias '{alias}' deleted successfully.")
                return message.to_response_message(f"Failed to delete alias: {_result_lookup(result.state)}")

            case ["!alias", *_]:
                return message.to_response_message(
                    "Invalid command format. Use '!alias add|edit_name|edit_message|remove <alias> <new_value>'"
                )

            # timer
            # all timer commands follow `!clock <action> [id|name] <duration>`
            case ["!clock", "start", _, *_]:
                arguments = tokens[2:]
                result = start_timer_core(message, arguments)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Timer {result.value.label} started ({format_duration(result.value.total_seconds)})."
                    )
                return message.to_response_message(f"Failed to start timer: {_result_lookup(result.state)}")

            case ["!clock", "stop", *_]:
                reference = tokens[2] if len(tokens) > 2 else None
                result = stop_timer_core(message, reference)
                if result.state.success and result.value is not None:
                    return message.to_response_message(f"Timer {result.value.label} stopped.")
                return message.to_response_message(f"Failed to stop timer: {_result_lookup(result.state)}")

            case ["!clock", "add", _, *_]:
                # with two arguments the first one is the id|name, with one argument it is the duration
                reference = tokens[2] if len(tokens) > 3 else None
                duration = tokens[3] if len(tokens) > 3 else tokens[2]
                result = add_timer_duration_core(message, reference, duration)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Timer {result.value.label} extended."
                        + f" Remaining: {format_duration(result.value.remaining_seconds)}."
                    )
                return message.to_response_message(f"Failed to extend timer: {_result_lookup(result.state)}")

            case ["!clock", "sub", _, *_]:
                # with two arguments the first one is the id|name, with one argument it is the duration
                reference = tokens[2] if len(tokens) > 3 else None
                duration = tokens[3] if len(tokens) > 3 else tokens[2]
                result = sub_timer_duration_core(message, reference, duration)
                if result.state.success and result.value is not None:
                    return message.to_response_message(
                        f"Timer {result.value.label} shortened."
                        + f" Remaining: {format_duration(result.value.remaining_seconds)}."
                    )
                return message.to_response_message(f"Failed to shorten timer: {_result_lookup(result.state)}")

            case ["!clock", "start" | "add" | "sub", *_]:
                return message.to_response_message(
                    "Invalid command format. Use '!clock start [name] <duration> [@mentions]'"
                    + " or '!clock add|sub [id|name] <duration>'"
                )

            case _:
                pass

    # permission level user
    match route:
        # quote
        case ["!quote", "add", *quote]:
            quote = tokens[2:]
            quote_text = " ".join(quote)
            result = await save_quote_by_message(quote_text, message)
            if result.state.success:
                return message.to_response_message("New Quote saved successfully.")
            return message.to_response_message(f"Failed to save quote: {_result_lookup(result.state)}")

        case ["!quote", name, *_]:
            name = tokens[1]
            result = await get_quote(name, message)
            if result.state.success and result.value is not None:
                return message.to_response_message(result.value)
            return message.to_response_message(f"Failed to get quote: {_result_lookup(result.state)}")

        case ["!quote", *_]:
            result = await get_quote("", message)
            if result.state.success and result.value is not None:
                return message.to_response_message(result.value)
            return message.to_response_message(f"Failed to get quote: {_result_lookup(result.state)}")

        # timer
        case ["!clock", "show"]:
            result = get_timers_core(message)
            if result.state.success and result.value is not None:
                return message.to_response_message(format_timer_list(result.value, max_message_length(message)))
            return message.to_response_message(f"Failed to show timers: {_result_lookup(result.state)}")

        case ["!clock", "show", reference, *_]:
            reference = tokens[2]
            result = get_timer_core(message, reference)
            if result.state.success and result.value is not None:
                return message.to_response_message(format_timer_details(result.value))
            return message.to_response_message(f"Failed to show timer: {_result_lookup(result.state)}")

        case ["!clock", "start" | "stop" | "add" | "sub", *_]:
            return message.to_response_message(
                "You are not allowed to use this command. This command has "
                + f"{PermissionLevel.SPECIAL_USER.name} permission level."
            )

        case ["!clock", *_]:
            return message.to_response_message(
                "Invalid command format. Use '!clock show [id|name]'"
                + " or '!clock start|stop|add|sub ...' (special users only)"
            )

        case ["!coms", *_]:
            url = f"https://purpur-bot.coder2k.net/view/{message.bot_id}"
            return message.to_response_message(f"You can view all commands, counters, aliases and quotes here: {url}")

        case ["!help", *_]:
            url = "https://github.com/PurpurTentakel97/Purpur-Bot"
            return message.to_response_message(
                f"Help for Purpur Bot: {url} or enter !coms to view all commands from this bot."
            )
        case _:
            pass

    return None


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
