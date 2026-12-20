from collections.abc import Callable
from typing import Final
from typing import Optional

from bot.chat.types.message import ChatMessage
from bot.chat.types.message_response import ChatMessageResponse
from bot.core.alias_dict import add_alias
from bot.core.alias_dict import delete_alias
from bot.core.alias_dict import disable_alias_by_bot_id
from bot.core.alias_dict import edit_dict_alias
from bot.core.alias_dict import edit_dict_explanation
from bot.core.alias_dict import enable_alias_by_bot_id
from bot.core.commands import delete_command
from bot.core.commands import disable_command_by_bot_id
from bot.core.commands import enable_command_by_bot_id
from bot.core.commands import save_command
from bot.core.commands import update_command_message
from bot.core.commands import update_command_name
from bot.core.counter import decrement_counter
from bot.core.counter import decrement_counter_by
from bot.core.counter import delete_counter
from bot.core.counter import edit_counter_name
from bot.core.counter import edit_counter_value
from bot.core.counter import get_counter
from bot.core.counter import increment_counter
from bot.core.counter import increment_counter_by
from bot.core.counter import reset_counter
from bot.core.counter import save_counter
from bot.core.quote import get_quote
from bot.core.quote import save_quote_by_message
from bot.core.timer import add_timer_duration
from bot.core.timer import format_timer_details
from bot.core.timer import format_timer_list
from bot.core.timer import get_timer
from bot.core.timer import get_timers
from bot.core.timer import max_message_length
from bot.core.timer import start_timer
from bot.core.timer import stop_timer
from bot.core.timer import sub_timer_duration
from bot.core.types.result import Result
from bot.core.types.result import ResultState
from bot.core.types.timer import format_duration

_INVALID_NUMBER: Final = "Invalid value. Must be a number."

# helper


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


def _respond[T](
    message: ChatMessage,
    result: Result[T],
    on_success: Callable[[T], str],
    failed_to: str,
) -> ChatMessageResponse:
    """Answers with `on_success(value)` if the result holds a value, otherwise with a failure message."""
    if result.state.fail or result.value is None:
        return message.to_response_message(f"Failed to {failed_to}: {_result_lookup(result.state)}")
    return message.to_response_message(on_success(result.value))


def _respond_without_value(
    message: ChatMessage,
    result: Result[None],
    success: str,
    failed_to: str,
) -> ChatMessageResponse:
    """Like `_respond`, but for results that carry no value on success (e.g. deletions)."""
    if result.state.fail or result.value is not None:
        return message.to_response_message(f"Failed to {failed_to}: {_result_lookup(result.state)}")
    return message.to_response_message(success)


# commands


def handle_com_add(name: str, text: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        save_command(message.bot_id, name, text),
        lambda command: f"Command '{command.command}' saved.",
        f"save command '{name}'",
    )


def handle_com_edit_message(name: str, text: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        update_command_message(message.bot_id, name, text),
        lambda command: f"Command '{command.command}' updated.",
        f"update command '{name}'",
    )


def handle_com_edit_name(old_name: str, new_name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        update_command_name(message.bot_id, old_name, new_name),
        lambda command: f"Command '{old_name}' renamed to '{command.command}'.",
        f"rename command '{old_name}'",
    )


def handle_com_enable(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        enable_command_by_bot_id(message.bot_id, name),
        lambda command: f"Command '{command.command}' enabled.",
        f"enable command '{name}'",
    )


def handle_com_disable(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        disable_command_by_bot_id(message.bot_id, name),
        lambda command: f"Command '{command.command}' disabled.",
        f"disable command '{name}'",
    )


def handle_com_remove(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond_without_value(
        message,
        delete_command(message.bot_id, name),
        f"Command '{name}' removed.",
        f"remove command '{name}'",
    )


# counter


def handle_counter_add(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        save_counter(message.bot_id, name),
        lambda counter: f"Counter '{counter.name}' saved.",
        f"save counter '{name}'",
    )


def handle_counter_reset(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        reset_counter(message.bot_id, name),
        lambda counter: f"Counter '{counter.name}' reset.",
        f"reset counter '{name}'",
    )


def handle_counter_remove(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond_without_value(
        message,
        delete_counter(message.bot_id, name),
        f"Counter '{name}' removed.",
        f"remove counter '{name}'",
    )


def handle_counter_show(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        get_counter(message.bot_id, name),
        lambda counter: f"Counter '{counter.name}': {counter.count}",
        f"show counter '{name}'",
    )


def handle_counter_increment(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        increment_counter(message.bot_id, name),
        lambda counter: f"Counter '{counter.name}' incremented to {counter.count}.",
        f"increment counter '{name}'",
    )


def handle_counter_increment_by(name: str, value: str, message: ChatMessage) -> ChatMessageResponse:
    offset: Final = _to_int(value)
    if offset is None:
        return message.to_response_message(_INVALID_NUMBER)

    return _respond(
        message,
        increment_counter_by(message.bot_id, name, offset),
        lambda counter: f"Counter '{counter.name}' incremented by {offset} to {counter.count}.",
        f"increment counter '{name}'",
    )


def handle_counter_decrement(name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        decrement_counter(message.bot_id, name),
        lambda counter: f"Counter '{counter.name}' decremented to {counter.count}.",
        f"decrement counter '{name}'",
    )


def handle_counter_decrement_by(name: str, value: str, message: ChatMessage) -> ChatMessageResponse:
    offset: Final = _to_int(value)
    if offset is None:
        return message.to_response_message(_INVALID_NUMBER)

    return _respond(
        message,
        decrement_counter_by(message.bot_id, name, offset),
        lambda counter: f"Counter '{counter.name}' decremented by {offset} to {counter.count}.",
        f"decrement counter '{name}'",
    )


def handle_counter_edit_count(name: str, value: str, message: ChatMessage) -> ChatMessageResponse:
    count: Final = _to_int(value)
    if count is None:
        return message.to_response_message(_INVALID_NUMBER)

    return _respond(
        message,
        edit_counter_value(message.bot_id, name, count),
        lambda counter: f"Counter '{counter.name}' set to {counter.count}.",
        f"set counter '{name}'",
    )


def handle_counter_edit_name(old_name: str, new_name: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        edit_counter_name(message.bot_id, old_name, new_name),
        lambda counter: f"Counter '{old_name}' renamed to '{counter.name}'.",
        f"rename counter '{old_name}'",
    )


# alias


def handle_alias_add(alias: str, explanation: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        add_alias(message.bot_id, alias, explanation),
        lambda entry: f"Alias '{entry.alias}' added with explanation '{entry.explanation}'.",
        f"add alias '{alias}'",
    )


def handle_alias_edit_name(old_alias: str, new_alias: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        edit_dict_alias(message.bot_id, old_alias, new_alias),
        lambda entry: f"Alias '{old_alias}' renamed to '{entry.alias}'.",
        f"rename alias '{old_alias}'",
    )


def handle_alias_edit_message(alias: str, explanation: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        edit_dict_explanation(message.bot_id, alias, explanation),
        lambda entry: f"Alias '{entry.alias}' updated to explanation '{entry.explanation}'.",
        f"update alias '{alias}'",
    )


def handle_alias_enable(alias: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        enable_alias_by_bot_id(message.bot_id, alias),
        lambda entry: f"Alias '{entry.alias}' enabled.",
        f"enable alias '{alias}'",
    )


def handle_alias_disable(alias: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        disable_alias_by_bot_id(message.bot_id, alias),
        lambda entry: f"Alias '{entry.alias}' disabled.",
        f"disable alias '{alias}'",
    )


def handle_alias_remove(alias: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond_without_value(
        message,
        delete_alias(message.bot_id, alias),
        f"Alias '{alias}' removed.",
        f"remove alias '{alias}'",
    )


# timer


def handle_clock_start(arguments: list[str], message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        start_timer(message, arguments),
        lambda timer: f"Timer {timer.label} started ({format_duration(timer.total_seconds)}).",
        "start timer",
    )


def handle_clock_stop(reference: Optional[str], message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        stop_timer(message, reference),
        lambda timer: f"Timer {timer.label} stopped.",
        "stop timer",
    )


def handle_clock_add(reference: Optional[str], duration: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        add_timer_duration(message, reference, duration),
        lambda timer: f"Timer {timer.label} extended. Remaining: {format_duration(timer.remaining_seconds)}.",
        "extend timer",
    )


def handle_clock_sub(reference: Optional[str], duration: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        sub_timer_duration(message, reference, duration),
        lambda timer: f"Timer {timer.label} shortened. Remaining: {format_duration(timer.remaining_seconds)}.",
        "shorten timer",
    )


def handle_clock_show_all(message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        get_timers(message),
        lambda timers: format_timer_list(timers, max_message_length(message)),
        "show timers",
    )


def handle_clock_show(reference: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        get_timer(message, reference),
        format_timer_details,
        f"show timer '{reference}'",
    )


# quote


async def handle_quote_add(text: str, message: ChatMessage) -> ChatMessageResponse:
    return _respond(
        message,
        await save_quote_by_message(text, message),
        lambda _: "New quote saved.",
        "save quote",
    )


async def handle_quote_get(name: str, message: ChatMessage) -> ChatMessageResponse:
    """`name` may be empty to get a random quote from any user."""
    return _respond(
        message,
        await get_quote(name, message),
        lambda quote: quote,
        "get quote",
    )
