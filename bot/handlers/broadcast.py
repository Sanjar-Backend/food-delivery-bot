import asyncio
import logging
from typing import Optional

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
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

router = Router(name="broadcast")
logger = logging.getLogger(__name__)

_PROGRESS_EVERY = 20  # edit progress message every N sends


class BroadcastStates(StatesGroup):
    waiting_message = State()
    confirming = State()


def _is_admin(user_id: int) -> bool:
    return user_id == settings.ADMIN_TELEGRAM_ID


def _ask_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="admin_panel")]
        ]
    )


def _confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Отправить", callback_data="broadcast_confirm"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="admin_panel"),
            ]
        ]
    )


# ─── Entry points ─────────────────────────────────────────────────────────────

@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        return
    await state.set_state(BroadcastStates.waiting_message)
    await message.answer(
        "📢 <b>Новая рассылка</b>\n\n"
        "Отправьте текст сообщения.\n"
        "Или прикрепите фото с подписью.",
        reply_markup=_ask_kb(),
    )


@router.callback_query(F.data == "admin_broadcast")
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer()
        return
    await state.set_state(BroadcastStates.waiting_message)
    await callback.message.edit_text(
        "📢 <b>Новая рассылка</b>\n\n"
        "Отправьте текст сообщения.\n"
        "Или прикрепите фото с подписью.",
        reply_markup=_ask_kb(),
    )
    await callback.answer()


# ─── Receive broadcast content ────────────────────────────────────────────────

@router.message(StateFilter(BroadcastStates.waiting_message))
async def handle_broadcast_message(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    if not _is_admin(message.from_user.id):
        return

    text: Optional[str] = None
    photo_id: Optional[str] = None

    if message.photo:
        photo_id = message.photo[-1].file_id
        text = message.caption or ""
    elif message.text:
        text = message.text
    else:
        await message.answer(
            "⚠️ Поддерживается только текст или фото с подписью.",
            reply_markup=_ask_kb(),
        )
        return

    user_count = await crud.get_users_count(session)
    await state.update_data(text=text, photo_id=photo_id)
    await state.set_state(BroadcastStates.confirming)

    kind = "📷 Фото" + (f" + подпись" if text else "") if photo_id else "📝 Текст"
    preview = text if text else "<i>(без текста)</i>"
    await message.answer(
        f"📢 <b>Предпросмотр рассылки</b>\n"
        f"Тип: {kind}\n"
        f"Получателей: <b>{user_count}</b>\n\n"
        f"{'— ' * 12}\n{preview}\n{'— ' * 12}\n\n"
        "Подтвердить отправку?",
        reply_markup=_confirm_kb(),
    )


# ─── Confirm and execute ──────────────────────────────────────────────────────

@router.callback_query(StateFilter(BroadcastStates.confirming), F.data == "broadcast_confirm")
async def cb_broadcast_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer()
        return

    data = await state.get_data()
    text: str = data.get("text") or ""
    photo_id: Optional[str] = data.get("photo_id")
    await state.clear()

    users = await crud.get_all_users(session)
    total = len(users)

    progress_msg = await callback.message.edit_text(
        f"📤 <b>Рассылка запущена</b>\n\n"
        f"Отправлено: 0 из {total}"
    )
    await callback.answer("Рассылка запущена")

    sent = 0
    failed = 0

    for i, user in enumerate(users, 1):
        try:
            if photo_id:
                await callback.bot.send_photo(
                    chat_id=user.telegram_id,
                    photo=photo_id,
                    caption=text or None,
                )
            else:
                await callback.bot.send_message(
                    chat_id=user.telegram_id,
                    text=text,
                )
            sent += 1
        except Exception as exc:
            # User has blocked the bot or deactivated account — skip silently
            logger.debug("Broadcast skip user %d: %s", user.telegram_id, exc)
            failed += 1

        if i % _PROGRESS_EVERY == 0 or i == total:
            try:
                await progress_msg.edit_text(
                    f"📤 <b>Рассылка</b>\n\n"
                    f"Отправлено: {i} из {total}"
                )
            except Exception:
                pass

        await asyncio.sleep(0.05)  # ~20 msg/sec, safely under Telegram limit

    if text:
        try:
            await crud.create_broadcast(
                session, message=text, sent_by=callback.from_user.id
            )
        except Exception:
            pass

    await progress_msg.edit_text(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"📨 Отправлено: <b>{sent}</b> из <b>{total}</b>\n"
        f"❌ Не доставлено: <b>{failed}</b>",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Админ-панель", callback_data="admin_panel")]
            ]
        ),
    )
