from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


class MenuCallback(CallbackData, prefix="menu"):
    action: str


class LangCallback(CallbackData, prefix="lang"):
    code: str


def main_menu_kb(texts: dict[str, str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=texts["menu_catalog"],
                    callback_data=MenuCallback(action="catalog").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=texts["menu_lead"],
                    callback_data=MenuCallback(action="lead").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=texts["menu_language"],
                    callback_data=MenuCallback(action="language").pack(),
                ),
            ],
        ]
    )


def language_kb(texts: dict[str, str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=texts["btn_lang_ru"],
                    callback_data=LangCallback(code="ru").pack(),
                ),
                InlineKeyboardButton(
                    text=texts["btn_lang_uz"],
                    callback_data=LangCallback(code="uz").pack(),
                ),
            ],
        ]
    )
