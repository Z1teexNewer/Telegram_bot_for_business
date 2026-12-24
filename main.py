from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from pydantic import ValidationError

from config import load_settings
from db import Database
from handlers.catalog import router as catalog_router
from handlers.lead_fsm import router as lead_router
from handlers.start import router as start_router
from middlewares.i18n import I18nMiddleware
from middlewares.logging import MetaLoggingMiddleware
from middlewares.throttling import ThrottlingMiddleware


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
    )


async def main() -> None:
    setup_logging()
    logger = logging.getLogger("bot")

    try:
        settings = load_settings()
    except ValidationError as exc:
        logger.error("Configuration error:\n%s", exc)
        raise SystemExit(1) from exc

    db = Database(settings.db_path)
    journal_mode = await db.init()
    logger.info("Database initialized (path=%s, journal_mode=%s)", settings.db_path, journal_mode)

    bot = Bot(token=settings.bot_token.get_secret_value())
    try:
        dp = Dispatcher(storage=MemoryStorage())
        dp["db"] = db
        dp["admin_ids"] = settings.admin_ids
        dp.update.middleware(MetaLoggingMiddleware())
        dp.update.middleware(ThrottlingMiddleware(rate_limit_rps=settings.rate_limit_rps))
        dp.update.middleware(I18nMiddleware(default_language=settings.default_language))
        dp.include_router(start_router)
        dp.include_router(catalog_router)
        dp.include_router(lead_router)

        logger.info(
            "Starting bot (admins=%d, default_lang=%s)",
            len(settings.admin_ids),
            settings.default_language,
        )

        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        logger.info("Bot stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
