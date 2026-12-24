from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from db.repositories.products import Product
from keyboards.common import MenuCallback


class CatalogPageCallback(CallbackData, prefix="catp"):
    page: int


class ProductCallback(CallbackData, prefix="prod"):
    product_id: int
    page: int


def format_price(price: int, currency: str) -> str:
    return f"{price:,} {currency}".replace(",", " ")


def catalog_kb(
    products: list[Product],
    lang: str,
    page: int,
    total_pages: int,
    texts: dict[str, str],
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    for product in products:
        label = f"{product.name_for(lang)} — {format_price(product.price, product.currency)}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=ProductCallback(product_id=product.id, page=page).pack(),
                )
            ]
        )

    if total_pages > 1:
        nav_row: list[InlineKeyboardButton] = []
        if page > 0:
            nav_row.append(
                InlineKeyboardButton(
                    text="◀",
                    callback_data=CatalogPageCallback(page=page - 1).pack(),
                )
            )
        nav_row.append(
            InlineKeyboardButton(
                text=f"{page + 1}/{total_pages}",
                callback_data=CatalogPageCallback(page=-1).pack(),
            )
        )
        if page < total_pages - 1:
            nav_row.append(
                InlineKeyboardButton(
                    text="▶",
                    callback_data=CatalogPageCallback(page=page + 1).pack(),
                )
            )
        rows.append(nav_row)

    rows.append(
        [
            InlineKeyboardButton(
                text=texts["btn_back"],
                callback_data=MenuCallback(action="home").pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def catalog_empty_kb(texts: dict[str, str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=texts["btn_back"],
                    callback_data=MenuCallback(action="home").pack(),
                )
            ]
        ]
    )


def product_card_kb(page: int, texts: dict[str, str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=texts["btn_back_to_catalog"],
                    callback_data=CatalogPageCallback(page=page).pack(),
                )
            ]
        ]
    )
