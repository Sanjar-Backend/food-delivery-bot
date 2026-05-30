from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from db import crud

router = Router(name="start")

RESTAURANT_NAME = "🍕 Вкусная Доставка"


# ─── Keyboards ────────────────────────────────────────────────────────────────

def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🍽 Меню", callback_data="menu"),
            ],
            [
                InlineKeyboardButton(text="🛒 Корзина", callback_data="cart"),
                InlineKeyboardButton(text="📦 Мои заказы", callback_data="my_orders"),
            ],
            [
                InlineKeyboardButton(text="🤖 AI Помощник", callback_data="ai_helper"),
            ],
            [
                InlineKeyboardButton(text="📞 Связаться", callback_data="contact"),
                InlineKeyboardButton(text="💬 Оставить отзыв", callback_data="leave_review"),
            ],
        ]
    )


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _welcome_text(first_name: str, is_new: bool) -> str:
    greeting = "Добро пожаловать" if is_new else "С возвращением"
    new_badge = "\n🎉 <i>Рады видеть вас в первый раз!</i>" if is_new else ""
    return (
        f"<b>{RESTAURANT_NAME}</b>{new_badge}\n\n"
        f"{greeting}, <b>{first_name}</b>! 👋\n\n"
        "Мы готовим и доставляем вкусную еду прямо к вашей двери — "
        "быстро, горячо и с любовью ❤️\n\n"
        "Выберите, что вас интересует:"
    )


# ─── Handlers ─────────────────────────────────────────────────────────────────

@router.message(CommandStart())
async def cmd_start(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    await state.set_state(None)  # exit any FSM flow without wiping cart data

    tg_user = message.from_user
    db_user, is_new = await crud.get_or_create_user(
        session=session,
        telegram_id=tg_user.id,
        username=tg_user.username,
    )

    await message.answer(
        text=_welcome_text(tg_user.first_name, is_new),
        reply_markup=main_menu_keyboard(),
    )


@router.callback_query(lambda c: c.data == "back_to_main")
async def cb_back_to_main(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    await state.set_state(None)  # exit any FSM flow without wiping cart data

    tg_user = callback.from_user
    await crud.get_or_create_user(
        session=session,
        telegram_id=tg_user.id,
        username=tg_user.username,
    )

    await callback.message.edit_text(
        text=_welcome_text(tg_user.first_name, is_new=False),
        reply_markup=main_menu_keyboard(),
    )
    await callback.answer()


