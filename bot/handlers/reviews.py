import html

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from db import crud

router = Router(name="reviews")


class ReviewStates(StatesGroup):
    waiting_rating = State()
    waiting_text = State()


class RatingCB(CallbackData, prefix="rate"):
    value: int  # 1–5


# ─── Keyboards ────────────────────────────────────────────────────────────────

def _rating_kb() -> InlineKeyboardMarkup:
    stars = [
        InlineKeyboardButton(
            text="⭐" * i,
            callback_data=RatingCB(value=i).pack(),
        )
        for i in range(1, 6)
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [stars[0], stars[1]],
            [stars[2], stars[3]],
            [stars[4]],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="back_to_main")],
        ]
    )


def _skip_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="review_skip_text")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="back_to_main")],
        ]
    )


def _done_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🍽 В меню", callback_data="menu")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
        ]
    )


# ─── Step 1: Ask for rating ───────────────────────────────────────────────────

@router.callback_query(F.data == "leave_review")
async def cb_leave_review(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ReviewStates.waiting_rating)
    await callback.message.edit_text(
        "💬 <b>Оставить отзыв</b>\n\n"
        "Оцените качество нашего сервиса:",
        reply_markup=_rating_kb(),
    )
    await callback.answer()


# ─── Step 2: Receive rating, ask for text ─────────────────────────────────────

@router.callback_query(StateFilter(ReviewStates.waiting_rating), RatingCB.filter())
async def cb_rating_chosen(
    callback: CallbackQuery,
    callback_data: RatingCB,
    state: FSMContext,
) -> None:
    rating = callback_data.value
    await state.update_data(rating=rating)
    await state.set_state(ReviewStates.waiting_text)

    stars = "⭐" * rating
    await callback.message.edit_text(
        f"Ваша оценка: {stars}\n\n"
        "✏️ Напишите комментарий к вашей оценке\n"
        "или нажмите <b>Пропустить</b>:",
        reply_markup=_skip_kb(),
    )
    await callback.answer()


# ─── Step 3a: Receive text review ─────────────────────────────────────────────

@router.message(StateFilter(ReviewStates.waiting_text))
async def handle_review_text(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer(
            "Пожалуйста, отправьте текстовый комментарий или нажмите <b>Пропустить</b>.",
            reply_markup=_skip_kb(),
        )
        return

    data = await state.get_data()
    rating: int = data.get("rating", 5)
    await _save_and_notify(message, state, session, rating, text)


# ─── Step 3b: Skip text review ────────────────────────────────────────────────

@router.callback_query(StateFilter(ReviewStates.waiting_text), F.data == "review_skip_text")
async def cb_skip_review_text(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    data = await state.get_data()
    rating: int = data.get("rating", 5)
    await state.clear()

    tg_user = callback.from_user
    db_user, _ = await crud.get_or_create_user(
        session=session,
        telegram_id=tg_user.id,
        username=tg_user.username,
    )
    review = await crud.create_review(session, user_id=db_user.id, rating=rating, text=None)
    await _send_admin_notification(callback.bot, tg_user, review.rating, text=None)

    stars = "⭐" * rating
    await callback.message.edit_text(
        f"🙏 <b>Спасибо за отзыв!</b>\n\n"
        f"Ваша оценка: {stars}\n\n"
        "Мы ценим каждое мнение — это помогает нам становиться лучше! ❤️",
        reply_markup=_done_kb(),
    )
    await callback.answer()


# ─── Shared helpers ───────────────────────────────────────────────────────────

async def _save_and_notify(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    rating: int,
    text: str | None,
) -> None:
    await state.clear()

    tg_user = message.from_user
    db_user, _ = await crud.get_or_create_user(
        session=session,
        telegram_id=tg_user.id,
        username=tg_user.username,
    )
    review = await crud.create_review(session, user_id=db_user.id, rating=rating, text=text)
    await _send_admin_notification(message.bot, tg_user, review.rating, text)

    stars = "⭐" * rating
    body = f"\n\n💬 «{text}»" if text else ""
    await message.answer(
        f"🙏 <b>Спасибо за отзыв!</b>\n\n"
        f"Ваша оценка: {stars}{body}\n\n"
        "Мы ценим каждое мнение — это помогает нам становиться лучше! ❤️",
        reply_markup=_done_kb(),
    )


async def _send_admin_notification(bot, tg_user, rating: int, text: str | None) -> None:
    user_ref = f"@{tg_user.username}" if tg_user.username else html.escape(tg_user.first_name)
    stars = "⭐" * rating
    lines = [
        f"{stars} <b>Новый отзыв</b>",
        f"👤 {user_ref} · <code>{tg_user.id}</code>",
        f"Оценка: <b>{rating}/5</b>",
    ]
    if text:
        lines.append(f"\n💬 {html.escape(text)}")
    try:
        await bot.send_message(chat_id=settings.ADMIN_TELEGRAM_ID, text="\n".join(lines))
    except Exception:
        pass
