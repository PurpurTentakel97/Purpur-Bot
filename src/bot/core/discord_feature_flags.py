from bot.core.types.programm_parts import PROGRAMM_PARTS
from bot.core.types.result import Result
from bot.database.discord_feature_flags import (
    select_discord_feature_flags_by_id as select_discord_feature_flags_by_id_db,
)
from bot.database.discord_feature_flags import (
    select_discord_feature_flags_by_server_id as select_discord_feature_flags_by_server_id_db,
)
from bot.database.discord_feature_flags import (
    update_discord_feature_flags_by_id as update_discord_feature_flags_by_id_db,
)
from bot.database.types.feature_flags import DiscordFeatureFlagsDB
from bot.database.types.fields import FIELD_CAN_ALIAS
from bot.database.types.fields import FIELD_CAN_COMMANDS
from bot.database.types.fields import FIELD_CAN_QUOTE
from bot.database.types.fields import FIELD_CAN_TIMER
from bot.database.types.fields import FIELD_CAN_TWITCH_LIVE


def select_discord_feature_flags_by_id(feature_flag_id: int) -> Result[DiscordFeatureFlagsDB]:
    return select_discord_feature_flags_by_id_db(feature_flag_id)


def select_discord_feature_flags_by_server_id(bot_id: int, server_id: int) -> Result[DiscordFeatureFlagsDB]:
    return select_discord_feature_flags_by_server_id_db(bot_id, server_id)


def update_discord_feature_flags_by_id(
    feature_flag_id: int,
    can_commands: bool,
    can_alias: bool,
    can_twitch_live: bool,
    can_quote: bool,
    can_timer: bool,
) -> Result[None]:
    old = select_discord_feature_flags_by_id_db(feature_flag_id)

    result = update_discord_feature_flags_by_id_db(
        feature_flag_id,
        {
            FIELD_CAN_COMMANDS: can_commands,
            FIELD_CAN_ALIAS: can_alias,
            FIELD_CAN_TWITCH_LIVE: can_twitch_live,
            FIELD_CAN_QUOTE: can_quote,
            FIELD_CAN_TIMER: can_timer,
        },
    )
    if result.state.fail:
        return result

    # turning the feature off kills all running timers of this server
    if (
        old.state.success
        and old.value is not None
        and old.value.can_timer
        and not can_timer
        and PROGRAMM_PARTS.timers is not None
    ):
        PROGRAMM_PARTS.timers.stop_all_for_discord_server(old.value.bot_id, old.value.server_id)

    return result
