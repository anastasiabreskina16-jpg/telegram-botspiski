import time
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User


class ThrottlingMiddleware(BaseMiddleware):
    """Ограничивает частоту запросов: не чаще 1 раза в N секунд на пользователя."""

    def __init__(self, rate_limit: float = 0.7):
        self.rate_limit = rate_limit
        self._last_seen: Dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")

        if user is not None:
            now = time.monotonic()
            last = self._last_seen.get(user.id, 0.0)

            if now - last < self.rate_limit:
                return

            self._last_seen[user.id] = now

        return await handler(event, data)
