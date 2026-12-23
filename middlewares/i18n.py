from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User as TelegramUser

from db import Database
from db.repositories.users import UsersRepository
from locales import ru, uz

LOCALES: dict[str, dict[str, str]] = {
    "ru": ru.TEXTS,
    "uz": uz.TEXTS,
}


def get_texts(lang: str, default: str = "ru") -> dict[str, str]:
    if lang in LOCALES:
        return LOCALES[lang]
    return LOCALES.get(default, ru.TEXTS)


class I18nMiddleware(BaseMiddleware):
    def __init__(self, default_language: str = "ru") -> None:
        self._default_language = default_language if default_language in LOCALES else "ru"

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        db: Database = data["db"]
        users_repo = UsersRepository(db.connection)
        data["users_repo"] = users_repo

        lang = self._default_language
        tg_user: TelegramUser | None = data.get("event_from_user")
        if tg_user is not None:
            saved_lang = await users_repo.get_language(tg_user.id)
            if saved_lang in LOCALES:
                lang = saved_lang

        data["lang"] = lang
        data["texts"] = get_texts(lang, self._default_language)
        return await handler(event, data)
