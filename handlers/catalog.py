from __future__ import annotations

import math

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from db import Database
from db.repositories.products import ProductsRepository
from keyboards.catalog import (
    CatalogPageCallback,
    ProductCallback,
    catalog_empty_kb,
    catalog_kb,
    format_price,
    product_card_kb,
)
from keyboards.common import MenuCallback

router = Router(name="catalog")

PAGE_SIZE = 5
_MAX_MESSAGE_LENGTH = 4000


async def _safe_edit(
    callback: CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup,
) -> None:
    if not isinstance(callback.message, Message):
        return
    if len(text) > _MAX_MESSAGE_LENGTH:
        text = text[: _MAX_MESSAGE_LENGTH - 3] + "..."
    try:
        await callback.message.edit_text(
            text,
            reply_markup=reply_markup,
            parse_mode=None,
        )
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


async def _render_catalog(
    callback: CallbackQuery,
    db: Database,
    lang: str,
    texts: dict[str, str],
    page: int,
) -> None:
    repo = ProductsRepository(db)
    total = await repo.count_active()

    if total == 0:
        await _safe_edit(callback, texts["catalog_empty"], catalog_empty_kb(texts))
        await callback.answer()
        return

    total_pages = math.ceil(total / PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    products = await repo.list_active(limit=PAGE_SIZE, offset=page * PAGE_SIZE)

    await _safe_edit(
        callback,
        texts["catalog_title"],
        catalog_kb(products, lang, page, total_pages, texts),
    )
    await callback.answer()


@router.callback_query(MenuCallback.filter(F.action == "catalog"))
async def open_catalog(
    callback: CallbackQuery,
    db: Database,
    lang: str,
    texts: dict[str, str],
) -> None:
    await _render_catalog(callback, db, lang, texts, page=0)


@router.callback_query(CatalogPageCallback.filter())
async def paginate_catalog(
    callback: CallbackQuery,
    callback_data: CatalogPageCallback,
    db: Database,
    lang: str,
    texts: dict[str, str],
) -> None:
    if callback_data.page < 0:
        await callback.answer()
        return
    await _render_catalog(callback, db, lang, texts, page=callback_data.page)


@router.callback_query(ProductCallback.filter())
async def show_product_card(
    callback: CallbackQuery,
    callback_data: ProductCallback,
    db: Database,
    lang: str,
    texts: dict[str, str],
) -> None:
    repo = ProductsRepository(db)
    product = await repo.get_active_by_id(callback_data.product_id)
    if product is None:
        await callback.answer(texts["product_not_found"], show_alert=True)
        return

    parts = [product.name_for(lang)]
    description = product.description_for(lang)
    if description:
        parts.append("")
        parts.append(description)
    parts.append("")
    parts.append(f"{texts['label_price']}: {format_price(product.price, product.currency)}")

    await _safe_edit(
        callback,
        "\n".join(parts),
        product_card_kb(callback_data.page, texts),
    )
    await callback.answer()
