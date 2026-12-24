from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class LeadForm(StatesGroup):
    name = State()
    phone = State()
    task = State()
    budget = State()
    attachment = State()
    comment = State()
