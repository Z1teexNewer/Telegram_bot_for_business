from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, TelegramObject, Update, User as TelegramUser

logger = logging.getLogger("bot.throttle")

_MAX_TRACKED_USERS = 10_000
_STALE_AFTER_SECONDS = 60.0


class ThrottlingMiddleware(BaseMiddleware):
    """Simple per-user minimum-interval rate limiter stored in memory."""

    def __init__(self, rate_limit_rps: float = 2.0) -> None:
        if rate_limit_rps <= 0:
            raise ValueError("rate_limit_rps must be positive.")
        self._min_interval = 1.0 / rate_limit_rps
        self._last_seen: dict[int, float] = {}

    def _prune(self, now: float) -> None:
        if len(self._last_seen) <= _MAX_TRACKED_USERS:
            return
        cutoff = now - _STALE_AFTER_SECONDS
        self._last_seen = {
            uid: ts for uid, ts in self._last_seen.items() if ts >= cutoff
        }

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TelegramUser | None = data.get("event_from_user")
        if tg_user is None:
            return await handler(event, data)

        now = time.monotonic()
        self._prune(now)

        last = self._last_seen.get(tg_user.id)
        if last is not None and (now - last) < self._min_interval:
            logger.warning("user_id=%s status=throttled", tg_user.id)
            callback = event.callback_query if isinstance(event, Update) else event
            if isinstance(callback, CallbackQuery):
                await callback.answer("Too many requests. Please wait.", show_alert=False)
            return None

        self._last_seen[tg_user.id] = now
        return await handler(event, data)
