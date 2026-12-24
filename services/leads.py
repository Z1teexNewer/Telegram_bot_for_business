from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from db.repositories.leads import Lead

logger = logging.getLogger("bot.leads")

_MAX_MESSAGE_LENGTH = 4000


def format_admin_lead_message(lead: Lead, username: str | None) -> str:
    user_line = f"@{username} (id={lead.user_id})" if username else f"id={lead.user_id}"
    lines = [
        f"Новая заявка #{lead.id}",
        f"Пользователь: {user_line}",
        f"Имя: {lead.name}",
        f"Телефон: {lead.phone}",
        f"Задача: {lead.task}",
        f"Бюджет: {lead.budget}",
    ]
    if lead.comment:
        lines.append(f"Комментарий: {lead.comment}")
    if lead.attachment_type:
        lines.append(f"Вложение: {lead.attachment_type}")

    text = "\n".join(lines)
    if len(text) > _MAX_MESSAGE_LENGTH:
        text = text[: _MAX_MESSAGE_LENGTH - 3] + "..."
    return text


async def _send_attachment(bot: Bot, admin_id: int, lead: Lead) -> None:
    file_id = lead.attachment_file_id
    kind = lead.attachment_type
    if not file_id or not kind:
        return

    caption = f"Вложение к заявке #{lead.id}"
    if kind == "photo":
        await bot.send_photo(admin_id, photo=file_id, caption=caption, parse_mode=None)
    elif kind == "document":
        await bot.send_document(admin_id, document=file_id, caption=caption, parse_mode=None)
    elif kind == "video":
        await bot.send_video(admin_id, video=file_id, caption=caption, parse_mode=None)
    elif kind == "voice":
        await bot.send_voice(admin_id, voice=file_id, caption=caption, parse_mode=None)
    elif kind == "audio":
        await bot.send_audio(admin_id, audio=file_id, caption=caption, parse_mode=None)


async def notify_admins(
    bot: Bot,
    admin_ids: list[int],
    lead: Lead,
    username: str | None,
) -> None:
    text = format_admin_lead_message(lead, username)
    for admin_id in admin_ids:
        try:
            await bot.send_message(admin_id, text, parse_mode=None)
            await _send_attachment(bot, admin_id, lead)
        except TelegramAPIError as exc:
            logger.error(
                "Failed to notify admin_id=%s lead_id=%s error_type=%s",
                admin_id,
                lead.id,
                type(exc).__name__,
            )
