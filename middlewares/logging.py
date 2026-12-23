from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update, User as TelegramUser

logger = logging.getLogger("bot.events")


def _extract_action(event: TelegramObject) -> str:
    if isinstance(event, Update):
        if event.message is not None:
            return _extract_message_action(event.message)
        if event.callback_query is not None:
            return _extract_callback_action(event.callback_query)
        return f"update:{event.event_type}"
    if isinstance(event, Message):
        return _extract_message_action(event)
    if isinstance(event, CallbackQuery):
        return _extract_callback_action(event)
    return type(event).__name__.lower()


def _extract_message_action(message: Message) -> str:
    if message.text and message.text.startswith("/"):
        command = message.text.split(maxsplit=1)[0].split("@", maxsplit=1)[0]
        if len(command) <= 32:
            return f"cmd:{command}"
    return f"msg:{message.content_type}"


def _extract_callback_action(callback: CallbackQuery) -> str:
    if callback.data:
        prefix = callback.data.split(":", maxsplit=1)[0]
        if len(prefix) <= 32:
            return f"cb:{prefix}"
    return "cb:empty"


class MetaLoggingMiddleware(BaseMiddleware):
    """Logs strictly event metadata (user_id, action, timing, error type) without PII."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TelegramUser | None = data.get("event_from_user")
        user_id = tg_user.id if tg_user is not None else "unknown"
        action = _extract_action(event)
        started = time.perf_counter()

        try:
            result = await handler(event, data)
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000
            logger.error(
                "user_id=%s action=%s status=error error_type=%s elapsed_ms=%.1f",
                user_id,
                action,
                type(exc).__name__,
                elapsed_ms,
            )
            raise

        elapsed_ms = (time.perf_counter() - started) * 1000
        status = str(data.get("log_status", "ok"))
        log_fn = logger.warning if status == "throttled" else logger.info
        log_fn(
            "user_id=%s action=%s status=%s elapsed_ms=%.1f",
            user_id,
            action,
            status,
            elapsed_ms,
        )
        return result
