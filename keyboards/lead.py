from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


class LeadActionCallback(CallbackData, prefix="lead"):
    action: str
    step: str


def lead_cancel_kb(texts: dict[str, str], step: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=texts["btn_cancel"],
                    callback_data=LeadActionCallback(action="cancel", step=step).pack(),
                )
            ]
        ]
    )


def lead_skip_cancel_kb(texts: dict[str, str], step: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=texts["btn_skip"],
                    callback_data=LeadActionCallback(action="skip", step=step).pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=texts["btn_cancel"],
                    callback_data=LeadActionCallback(action="cancel", step=step).pack(),
                )
            ],
        ]
    )
