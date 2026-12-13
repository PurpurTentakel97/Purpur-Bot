from typing import Optional

from pydantic import BaseModel


class TimerDB(BaseModel):
    id: int
    bot_id: int
    timer_number: int
    name: Optional[str]
    channel_name: Optional[str]
    server_id: Optional[int]
    channel_id: Optional[int]
    twitch_user_name: Optional[str]
    discord_user_id: Optional[int]
    started_at: float
    total_seconds: int


class TimerMentionDB(BaseModel):
    id: int
    timer_id: int
    twitch_user_name: Optional[str]
    discord_user_id: Optional[int]
