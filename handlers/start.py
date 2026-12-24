from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from db.repositories.users import UsersRepository
from keyboards.common import LangCallback, MenuCallback, language_kb, main_menu_kb
from middlewares.i18n import get_texts

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    users_repo: UsersRepository,
    lang: str,
) -> None:
    if message.from_user is not None:
        user = await users_repo.upsert(
            user_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
            default_language=lang,
        )
        lang = user.language

    texts = get_texts(lang)
    await message.answer(
        texts["welcome"],
        reply_markup=main_menu_kb(texts),
        parse_mode=None,
    )


@router.callback_query(MenuCallback.filter(F.action == "language"))
async def open_language_menu(
    callback: CallbackQuery,
    texts: dict[str, str],
) -> None:
    if callback.message is not None:
        await callback.message.edit_text(
            texts["choose_language"],
            reply_markup=language_kb(texts),
            parse_mode=None,
        )
    await callback.answer()


@router.callback_query(LangCallback.filter(F.code.in_({"ru", "uz"})))
async def switch_language(
    callback: CallbackQuery,
    callback_data: LangCallback,
    users_repo: UsersRepository,
) -> None:
    new_lang = callback_data.code
    await users_repo.upsert(
        user_id=callback.from_user.id,
        username=callback.from_user.username,
        full_name=callback.from_user.full_name,
        default_language=new_lang,
    )
    await users_repo.set_language(callback.from_user.id, new_lang)

    texts = get_texts(new_lang)
    if callback.message is not None:
        await callback.message.edit_text(
            texts["welcome"],
            reply_markup=main_menu_kb(texts),
            parse_mode=None,
        )
    await callback.answer(texts["language_updated"])


@router.callback_query(MenuCallback.filter(F.action == "home"))
async def back_to_main_menu(
    callback: CallbackQuery,
    texts: dict[str, str],
) -> None:
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            texts["welcome"],
            reply_markup=main_menu_kb(texts),
            parse_mode=None,
        )
    await callback.answer()


@router.callback_query(MenuCallback.filter(F.action == "lead"))
async def menu_placeholder(
    callback: CallbackQuery,
    texts: dict[str, str],
) -> None:
    await callback.answer(texts["coming_soon"], show_alert=False)
