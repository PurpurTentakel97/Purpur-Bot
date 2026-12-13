import asyncio
import time
from collections.abc import Awaitable
from collections.abc import Callable
from typing import Optional
from typing import final

from bot.chat.types.user_ref import UserRef
from bot.core.timer_persistence import delete_timer
from bot.core.timer_persistence import save_timer
from bot.core.timer_persistence import update_timer
from bot.core.types.result import Result
from bot.core.types.result import ResultState
from bot.core.types.timer import DiscordTimerScope
from bot.core.types.timer import Timer
from bot.core.types.timer import TimerScope
from bot.helpers.log import LogLevel
from bot.helpers.log import log_default


@final
class TimerStorage:
    def __init__(self, max_timers_per_bot: int) -> None:
        self._max_timers_per_bot: int = max_timers_per_bot
        self._timers: dict[TimerScope, dict[int, Timer]] = {}
        self._next_id: dict[TimerScope, int] = {}

    def in_scope(self, scope: TimerScope) -> list[Timer]:
        return sorted(self._timers.get(scope, {}).values(), key=lambda timer: timer.id)

    def find_by_id(self, scope: TimerScope, timer_id: int) -> Optional[Timer]:
        return self._timers.get(scope, {}).get(timer_id)

    def find_by_name(self, scope: TimerScope, name: str) -> Optional[Timer]:
        for timer in self._timers.get(scope, {}).values():
            if timer.name == name:
                return timer
        return None

    def count_for_bot(self, bot_id: int) -> int:
        return sum(len(timers) for scope, timers in self._timers.items() if scope.bot_id == bot_id)

    def start(
        self,
        scope: TimerScope,
        name: Optional[str],
        starter: UserRef,
        mentions: list[UserRef],
        send: Callable[[str], Awaitable[None]],
        duration_seconds: int,
    ) -> Result[Timer]:
        # Everything up to create_task is synchronous, so the limit check and the insert cannot race.
        if self.count_for_bot(scope.bot_id) >= self._max_timers_per_bot:
            return Result(ResultState.TIMER_LIMIT_REACHED, None)

        if name is not None and self.find_by_name(scope, name) is not None:
            return Result(ResultState.ALREADY_EXISTS, None)

        timer_id = self._next_id.get(scope, 1)
        self._next_id[scope] = timer_id + 1

        timer = Timer(
            id=timer_id,
            name=name,
            scope=scope,
            starter=starter,
            mentions=mentions,
            send=send,
            started_at=time.monotonic(),
            total_seconds=duration_seconds,
        )
        self._timers.setdefault(scope, {})[timer.id] = timer
        save_timer(timer)
        self._restart_task(timer)

        return Result(ResultState.SUCCESS, timer)

    def restore(self, timer: Timer) -> None:
        # The timer is already in the database. If it is over, its task sends the message as soon as the chat is ready.
        self._timers.setdefault(timer.scope, {})[timer.id] = timer
        self._next_id[timer.scope] = max(self._next_id.get(timer.scope, 1), timer.id + 1)
        self._restart_task(timer)

    def shift(self, timer: Timer, seconds: int) -> Result[Timer]:
        if self.find_by_id(timer.scope, timer.id) is not timer:
            return Result(ResultState.NO_DATA, None)

        if timer.total_seconds + seconds <= timer.elapsed_seconds:
            return Result(ResultState.REDUCTION_TOO_LARGE, None)

        try:
            float(timer.total_seconds + seconds)
        except OverflowError:
            return Result(ResultState.INVALID_DURATION, None)

        timer.total_seconds += seconds
        update_timer(timer)
        # a sleeping task would not notice an earlier end, so it is always replaced
        self._restart_task(timer)

        return Result(ResultState.SUCCESS, timer)

    def stop(self, timer: Timer) -> Result[Timer]:
        if self.find_by_id(timer.scope, timer.id) is not timer:
            return Result(ResultState.NO_DATA, None)

        self._remove(timer)
        if timer.task is not None:
            timer.task.cancel()

        return Result(ResultState.SUCCESS, timer)

    def stop_all_for_scope(self, scope: TimerScope) -> None:
        for timer in self.in_scope(scope):
            self.stop(timer)

    def stop_all_for_discord_server(self, bot_id: int, server_id: int) -> None:
        for scope in list(self._timers.keys()):
            if isinstance(scope, DiscordTimerScope) and scope.bot_id == bot_id and scope.server_id == server_id:
                self.stop_all_for_scope(scope)

    def stop_all_for_bot(self, bot_id: int) -> None:
        for scope in list(self._timers.keys()):
            if scope.bot_id == bot_id:
                self.stop_all_for_scope(scope)

    def cleanup(self) -> None:
        # Only cancels the tasks. The timers stay in the database and get restored on the next startup.
        for timers in self._timers.values():
            for timer in timers.values():
                if timer.task is not None:
                    timer.task.cancel()
        self._timers = {}
        self._next_id = {}

    def _remove(self, timer: Timer) -> None:
        timers = self._timers.get(timer.scope)
        if timers is None:
            return

        timers.pop(timer.id, None)
        delete_timer(timer)
        if not timers:
            # the last timer of the scope is gone, so the IDs start at 1 again
            del self._timers[timer.scope]
            self._next_id.pop(timer.scope, None)

    def _restart_task(self, timer: Timer) -> None:
        if timer.task is not None:
            timer.task.cancel()
        timer.task = asyncio.create_task(self._run(timer))

    async def _run(self, timer: Timer) -> None:
        if timer.wait_until_ready is not None:
            await timer.wait_until_ready()

        while (remaining := timer.ends_at - time.monotonic()) > 0:
            await asyncio.sleep(remaining)

        # No await between the end of the loop and the removal: a timer that is still stored is always sleeping.
        self._remove(timer)
        try:
            await timer.send(timer.expired_message())
        except Exception as e:
            log_default(LogLevel.ERROR, f"Timer {timer.label}: failed to send expiry message: {e}")
