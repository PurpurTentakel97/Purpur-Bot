from pydantic import BaseModel

from bot.core.types.permission_level import PermissionLevel


class FeatureFlagsDB(BaseModel):
    id: int
    bot_id: int
    can_commands: bool
    can_alias: bool
    can_broadcast: bool
    can_twitch_live: bool
    can_quote: bool
    can_timer: bool
    command_access_level: PermissionLevel
    alias_access_level: PermissionLevel
    quote_access_level: PermissionLevel
    timer_access_level: PermissionLevel


class TwitchFeatureFlagsDB(FeatureFlagsDB):
    channel_name: str


class DiscordFeatureFlagsDB(FeatureFlagsDB):
    server_id: int
