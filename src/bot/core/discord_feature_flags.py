from bot.core.types.permission_level import PermissionLevel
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
from bot.database.types.fields import FIELD_ALIAS_ACCESS_LEVEL
from bot.database.types.fields import FIELD_CAN_ALIAS
from bot.database.types.fields import FIELD_CAN_COMMANDS
from bot.database.types.fields import FIELD_CAN_QUOTE
from bot.database.types.fields import FIELD_CAN_TIMER
from bot.database.types.fields import FIELD_CAN_TWITCH_LIVE
from bot.database.types.fields import FIELD_COMMAND_ACCESS_LEVEL
from bot.database.types.fields import FIELD_QUOTE_ACCESS_LEVEL
from bot.database.types.fields import FIELD_TIMER_ACCESS_LEVEL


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
    command_access_level: PermissionLevel,
    alias_access_level: PermissionLevel,
    quote_access_level: PermissionLevel,
    timer_access_level: PermissionLevel,
) -> Result[None]:
    return update_discord_feature_flags_by_id_db(
        feature_flag_id,
        {
            FIELD_CAN_COMMANDS: can_commands,
            FIELD_CAN_ALIAS: can_alias,
            FIELD_CAN_TWITCH_LIVE: can_twitch_live,
            FIELD_CAN_QUOTE: can_quote,
            FIELD_CAN_TIMER: can_timer,
            FIELD_COMMAND_ACCESS_LEVEL: command_access_level,
            FIELD_ALIAS_ACCESS_LEVEL: alias_access_level,
            FIELD_QUOTE_ACCESS_LEVEL: quote_access_level,
            FIELD_TIMER_ACCESS_LEVEL: timer_access_level,
        },
    )
