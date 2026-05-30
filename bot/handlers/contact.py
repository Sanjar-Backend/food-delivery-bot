import html

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from core.config import settings

router = Router(name="contact")

_PHONE = "+7 (700) 000-00-00"
_ADDRESS = "г. Алматы, ул. Абая 10, 1-й этаж"
_WORK_HOURS = "10:00 – 23:00, ежедневно"
_TELEGRAM = "@delivery_support"


class ContactStates(StatesGroup):
    waiting_message = State()


# ─── Keyboards ────────────────────────────────────────────────────────────────

def _contact_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📞 Позвонить", callback_data="contact_phone")],
            [InlineKeyboardButton(text="💬 Написать менеджеру", callback_data="contact_write")],
            [InlineKeyboardButton(text="🏠 Наш адрес", callback_data="contact_address")],
            [InlineKeyboardButton(text="◀️ Главное меню", callback_data="back_to_main")],
        ]
    )


def _back_to_contact_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="◀️ К контактам", callback_data="contact")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
        ]
    )


def _cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="contact")]
        ]
    )


# ─── Contact menu ─────────────────────────────────────────────────────────────

@router.callback_query(F.data == "contact")
async def cb_contact(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(None)
    await callback.message.edit_text(
        "📞 <b>Связаться с нами</b>\n\n"
        f"🕐 Режим работы: {_WORK_HOURS}\n\n"
        "Выберите способ связи:",
        reply_markup=_contact_menu_kb(),
    )
    await callback.answer()


# ─── Phone ────────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "contact_phone")
async def cb_contact_phone(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "📞 <b>Телефон</b>\n\n"
        f"<code>{_PHONE}</code>\n\n"
        f"🕐 Режим работы: {_WORK_HOURS}\n\n"
        f"Также пишите нам в Telegram: {_TELEGRAM}",
        reply_markup=_back_to_contact_kb(),
    )
    await callback.answer()


# ─── Address ──────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "contact_address")
async def cb_contact_address(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "🏠 <b>Наш адрес</b>\n\n"
        f"📍 {_ADDRESS}\n\n"
        f"🕐 Режим работы: {_WORK_HOURS}",
        reply_markup=_back_to_contact_kb(),
    )
    await callback.answer()


# ─── Write to manager ─────────────────────────────────────────────────────────

@router.callback_query(F.data == "contact_write")
async def cb_contact_write(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ContactStates.waiting_message)
    await callback.message.edit_text(
        "💬 <b>Написать менеджеру</b>\n\n"
        "Напишите ваш вопрос или сообщение следующим сообщением.\n"
        "Мы ответим вам в ближайшее время! 👋",
        reply_markup=_cancel_kb(),
    )
    await callback.answer()


@router.message(StateFilter(ContactStates.waiting_message))
async def handle_manager_message(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer(
            "Пожалуйста, отправьте текстовое сообщение.",
            reply_markup=_cancel_kb(),
        )
        return

    await state.set_state(None)

    tg_user = message.from_user
    user_ref = f"@{tg_user.username}" if tg_user.username else html.escape(tg_user.first_name)
    admin_text = (
        f"📩 <b>Сообщение от клиента</b>\n\n"
        f"👤 {user_ref} · <code>{tg_user.id}</code>\n\n"
        f"💬 {html.escape(text)}"
    )
    try:
        await message.bot.send_message(chat_id=settings.ADMIN_TELEGRAM_ID, text=admin_text)
    except Exception:
        pass

    await message.answer(
        "✅ <b>Сообщение отправлено!</b>\n\n"
        "Наш менеджер свяжется с вами в ближайшее время. 🙏",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="◀️ К контактам", callback_data="contact")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
            ]
        ),
    )
