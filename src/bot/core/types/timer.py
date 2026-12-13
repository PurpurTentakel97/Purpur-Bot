import asyncio
import math
import time
from collections.abc import Awaitable
from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field
from typing import Optional
from typing import final

from bot.chat.types.user_ref import UserRef


@final
@dataclass(frozen=True)
class TwitchTimerScope:
    bot_id: int
    channel_name: str


@final
@dataclass(frozen=True)
class DiscordTimerScope:
    bot_id: int
    server_id: int
    channel_id: int


type TimerScope = TwitchTimerScope | DiscordTimerScope


def format_duration(seconds: int) -> str:
    hours, rest = divmod(max(0, seconds), 3600)
    minutes, secs = divmod(rest, 60)

    parts: list[str] = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs:
        parts.append(f"{secs}s")

    return " ".join(parts) if parts else "0s"


@final
@dataclass
class Timer:
    id: int
    name: Optional[str]
    scope: TimerScope
    starter: UserRef
    mentions: list[UserRef]  # empty if none were given
    send: Callable[[str], Awaitable[None]]
    started_at: float  # time.monotonic() at start, never changes
    total_seconds: int  # overall duration, initially the user input, changed by add/sub
    task: Optional[asyncio.Task[None]] = field(default=None, repr=False)
    db_id: Optional[int] = None  # None if the timer could not be saved
    # only set for restored timers, because the chat may still be connecting after the startup
    wait_until_ready: Optional[Callable[[], Awaitable[None]]] = field(default=None, repr=False)

    @property
    def ends_at(self) -> float:
        return self.started_at + self.total_seconds

    @property
    def elapsed_seconds(self) -> int:
        return math.floor(time.monotonic() - self.started_at)

    @property
    def remaining_seconds(self) -> int:
        # rounded up, so a running timer never displays "0s"
        return max(0, math.ceil(self.ends_at - time.monotonic()))

    @property
    def label(self) -> str:
        if self.name is None:
            return f"#{self.id}"
        return f"#{self.id} {self.name}"

    def expired_message(self) -> str:
        # the starter is always tagged first, the mentions only once in addition
        targets = [self.starter, *(mention for mention in self.mentions if mention != self.starter)]
        tags = " ".join(target.render_mention() for target in targets)
        return f"{tags} Timer {self.label} ({format_duration(self.total_seconds)}) is over."
