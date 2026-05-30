from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from bot.services.gemini_service import ask_gemini

router = Router(name="ai_assistant")


class AIStates(StatesGroup):
    waiting_question = State()


def _ai_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ]
    )


# ─── Open AI assistant ────────────────────────────────────────────────────────

@router.callback_query(F.data == "ai_helper")
async def cb_ai_helper(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AIStates.waiting_question)
    await callback.message.edit_text(
        "🤖 <b>AI Помощник</b>\n\n"
        "Я помогу вам с вопросами о меню, составе блюд, "
        "аллергенах и условиях доставки.\n\n"
        "✏️ <i>Напишите ваш вопрос:</i>",
        reply_markup=_ai_kb(),
    )
    await callback.answer()


# ─── Handle user question ─────────────────────────────────────────────────────

@router.message(StateFilter(AIStates.waiting_question))
async def handle_ai_question(message: Message, state: FSMContext) -> None:
    question = (message.text or "").strip()
    if not question:
        await message.answer(
            "Пожалуйста, отправьте текстовый вопрос.",
            reply_markup=_ai_kb(),
        )
        return

    await message.bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)
    answer = await ask_gemini(question)
    await message.answer(answer, reply_markup=_ai_kb())
