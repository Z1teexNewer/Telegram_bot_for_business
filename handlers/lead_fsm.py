from __future__ import annotations

import re

from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from db import Database
from db.repositories.leads import LeadsRepository
from db.repositories.users import UsersRepository
from keyboards.common import MenuCallback, main_menu_kb
from keyboards.lead import LeadActionCallback, lead_cancel_kb, lead_skip_cancel_kb
from services.leads import notify_admins
from states.lead import LeadForm

router = Router(name="lead")

_MAX_NAME_LEN = 120
_MAX_TASK_LEN = 1000
_MAX_BUDGET_LEN = 120
_MAX_COMMENT_LEN = 1000
_PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{6,24}$")

_STATE_TO_STEP = {
    LeadForm.name.state: "name",
    LeadForm.phone.state: "phone",
    LeadForm.task.state: "task",
    LeadForm.budget.state: "budget",
    LeadForm.attachment.state: "attachment",
    LeadForm.comment.state: "comment",
}


def _extract_attachment(message: Message) -> tuple[str, str] | None:
    if message.photo:
        return message.photo[-1].file_id, "photo"
    if message.document:
        return message.document.file_id, "document"
    if message.video:
        return message.video.file_id, "video"
    if message.voice:
        return message.voice.file_id, "voice"
    if message.audio:
        return message.audio.file_id, "audio"
    return None


def _is_valid_phone(raw: str) -> bool:
    if not _PHONE_RE.fullmatch(raw):
        return False
    digits = sum(1 for ch in raw if ch.isdigit())
    return 7 <= digits <= 15


async def _finalize_lead(
    *,
    bot: Bot,
    message: Message,
    state: FSMContext,
    db: Database,
    users_repo: UsersRepository,
    admin_ids: list[int],
    lang: str,
    texts: dict[str, str],
    user_id: int,
    username: str | None,
    full_name: str | None,
    comment: str,
) -> None:
    data = await state.get_data()

    await users_repo.upsert(
        user_id=user_id,
        username=username,
        full_name=full_name,
        default_language=lang,
    )

    repo = LeadsRepository(db)
    lead = await repo.create(
        user_id=user_id,
        name=str(data["name"]),
        phone=str(data["phone"]),
        task=str(data["task"]),
        budget=str(data["budget"]),
        attachment_file_id=data.get("attachment_file_id"),
        attachment_type=data.get("attachment_type"),
        comment=comment,
    )
    await state.clear()

    await notify_admins(bot, admin_ids, lead, username)
    await message.answer(
        texts["lead_saved"].format(lead_id=lead.id),
        reply_markup=main_menu_kb(texts),
        parse_mode=None,
    )


@router.callback_query(MenuCallback.filter(F.action == "lead"))
async def start_lead_from_menu(
    callback: CallbackQuery,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    await state.clear()
    await state.set_state(LeadForm.name)
    if isinstance(callback.message, Message):
        await callback.message.answer(
            texts["lead_ask_name"],
            reply_markup=lead_cancel_kb(texts, step="name"),
            parse_mode=None,
        )
    await callback.answer()


@router.message(Command("cancel"))
async def cancel_lead_cmd(
    message: Message,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    current = await state.get_state()
    if current is None:
        return
    await state.clear()
    await message.answer(
        texts["lead_cancelled"],
        reply_markup=main_menu_kb(texts),
        parse_mode=None,
    )


@router.callback_query(LeadActionCallback.filter(F.action == "cancel"))
async def cancel_lead_cb(
    callback: CallbackQuery,
    callback_data: LeadActionCallback,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    current_state = await state.get_state()
    current_step = _STATE_TO_STEP.get(current_state or "")
    if current_step != callback_data.step:
        await callback.answer()
        return

    await state.clear()
    if isinstance(callback.message, Message):
        await callback.message.answer(
            texts["lead_cancelled"],
            reply_markup=main_menu_kb(texts),
            parse_mode=None,
        )
    await callback.answer()


@router.message(LeadForm.name, F.text)
async def process_name(
    message: Message,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > _MAX_NAME_LEN:
        await message.answer(
            texts["lead_invalid_name"],
            reply_markup=lead_cancel_kb(texts, step="name"),
            parse_mode=None,
        )
        return
    await state.update_data(name=name)
    await state.set_state(LeadForm.phone)
    await message.answer(
        texts["lead_ask_phone"],
        reply_markup=lead_cancel_kb(texts, step="phone"),
        parse_mode=None,
    )


@router.message(LeadForm.phone, F.contact | F.text)
async def process_phone(
    message: Message,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    raw_phone = (
        message.contact.phone_number if message.contact is not None else (message.text or "")
    ).strip()
    if not _is_valid_phone(raw_phone):
        await message.answer(
            texts["lead_invalid_phone"],
            reply_markup=lead_cancel_kb(texts, step="phone"),
            parse_mode=None,
        )
        return
    await state.update_data(phone=raw_phone)
    await state.set_state(LeadForm.task)
    await message.answer(
        texts["lead_ask_task"],
        reply_markup=lead_cancel_kb(texts, step="task"),
        parse_mode=None,
    )


@router.message(LeadForm.task, F.text)
async def process_task(
    message: Message,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    task = (message.text or "").strip()
    if len(task) < 3 or len(task) > _MAX_TASK_LEN:
        await message.answer(
            texts["lead_invalid_task"],
            reply_markup=lead_cancel_kb(texts, step="task"),
            parse_mode=None,
        )
        return
    await state.update_data(task=task)
    await state.set_state(LeadForm.budget)
    await message.answer(
        texts["lead_ask_budget"],
        reply_markup=lead_cancel_kb(texts, step="budget"),
        parse_mode=None,
    )


@router.message(LeadForm.budget, F.text)
async def process_budget(
    message: Message,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    budget = (message.text or "").strip()
    if not budget or len(budget) > _MAX_BUDGET_LEN:
        await message.answer(
            texts["lead_invalid_budget"],
            reply_markup=lead_cancel_kb(texts, step="budget"),
            parse_mode=None,
        )
        return
    await state.update_data(budget=budget)
    await state.set_state(LeadForm.attachment)
    await message.answer(
        texts["lead_ask_attachment"],
        reply_markup=lead_skip_cancel_kb(texts, step="attachment"),
        parse_mode=None,
    )


@router.callback_query(
    LeadForm.attachment,
    LeadActionCallback.filter((F.action == "skip") & (F.step == "attachment")),
)
async def skip_attachment(
    callback: CallbackQuery,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    await state.update_data(attachment_file_id=None, attachment_type=None)
    await state.set_state(LeadForm.comment)
    if isinstance(callback.message, Message):
        await callback.message.answer(
            texts["lead_ask_comment"],
            reply_markup=lead_skip_cancel_kb(texts, step="comment"),
            parse_mode=None,
        )
    await callback.answer()


@router.message(LeadForm.attachment)
async def process_attachment(
    message: Message,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    attachment = _extract_attachment(message)
    if attachment is None:
        await message.answer(
            texts["lead_invalid_attachment"],
            reply_markup=lead_skip_cancel_kb(texts, step="attachment"),
            parse_mode=None,
        )
        return
    file_id, file_type = attachment
    await state.update_data(attachment_file_id=file_id, attachment_type=file_type)
    await state.set_state(LeadForm.comment)
    await message.answer(
        texts["lead_ask_comment"],
        reply_markup=lead_skip_cancel_kb(texts, step="comment"),
        parse_mode=None,
    )


@router.callback_query(
    LeadForm.comment,
    LeadActionCallback.filter((F.action == "skip") & (F.step == "comment")),
)
async def skip_comment(
    callback: CallbackQuery,
    bot: Bot,
    state: FSMContext,
    db: Database,
    users_repo: UsersRepository,
    admin_ids: list[int],
    lang: str,
    texts: dict[str, str],
) -> None:
    if isinstance(callback.message, Message):
        await _finalize_lead(
            bot=bot,
            message=callback.message,
            state=state,
            db=db,
            users_repo=users_repo,
            admin_ids=admin_ids,
            lang=lang,
            texts=texts,
            user_id=callback.from_user.id,
            username=callback.from_user.username,
            full_name=callback.from_user.full_name,
            comment="",
        )
    await callback.answer()


@router.message(LeadForm.comment, F.text)
async def process_comment(
    message: Message,
    bot: Bot,
    state: FSMContext,
    db: Database,
    users_repo: UsersRepository,
    admin_ids: list[int],
    lang: str,
    texts: dict[str, str],
) -> None:
    if message.from_user is None:
        return
    comment = (message.text or "").strip()
    if len(comment) > _MAX_COMMENT_LEN:
        await message.answer(
            texts["lead_invalid_comment"],
            reply_markup=lead_skip_cancel_kb(texts, step="comment"),
            parse_mode=None,
        )
        return
    await _finalize_lead(
        bot=bot,
        message=message,
        state=state,
        db=db,
        users_repo=users_repo,
        admin_ids=admin_ids,
        lang=lang,
        texts=texts,
        user_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
        comment=comment,
    )


@router.callback_query(LeadActionCallback.filter(F.action == "skip"))
async def ignore_stale_skip(callback: CallbackQuery) -> None:
    await callback.answer()


@router.message(
    StateFilter(
        LeadForm.name,
        LeadForm.phone,
        LeadForm.task,
        LeadForm.budget,
        LeadForm.comment,
    )
)
async def expect_text_fallback(
    message: Message,
    state: FSMContext,
    texts: dict[str, str],
) -> None:
    current_state = await state.get_state()
    step = _STATE_TO_STEP.get(current_state or "", "name")
    markup = (
        lead_skip_cancel_kb(texts, step=step)
        if step == "comment"
        else lead_cancel_kb(texts, step=step)
    )
    await message.answer(
        texts["lead_expect_text"],
        reply_markup=markup,
        parse_mode=None,
    )
