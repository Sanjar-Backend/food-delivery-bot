import logging

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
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
from db.models import OrderStatus

router = Router(name="admin")
logger = logging.getLogger(__name__)

_STATUS_EMOJI: dict[OrderStatus, str] = {
    OrderStatus.pending: "⏳",
    OrderStatus.confirmed: "✅",
    OrderStatus.preparing: "👨‍🍳",
    OrderStatus.delivering: "🚗",
    OrderStatus.delivered: "📦",
    OrderStatus.cancelled: "❌",
}

_STATUS_LABEL: dict[OrderStatus, str] = {
    OrderStatus.pending: "Ожидает подтверждения",
    OrderStatus.confirmed: "Подтверждён",
    OrderStatus.preparing: "Готовится",
    OrderStatus.delivering: "В пути",
    OrderStatus.delivered: "Доставлен",
    OrderStatus.cancelled: "Отменён",
}

_NOTIFY_LABEL: dict[OrderStatus, str] = {
    OrderStatus.pending: "ожидает подтверждения",
    OrderStatus.confirmed: "подтверждён — готовимся к приготовлению",
    OrderStatus.preparing: "готовится",
    OrderStatus.delivering: "передан курьеру и едет к вам",
    OrderStatus.delivered: "доставлен. Приятного аппетита! 🍽",
    OrderStatus.cancelled: "отменён",
}


class AdminStates(StatesGroup):
    waiting_order_id = State()


class OrderStatusCB(CallbackData, prefix="adm_st"):
    order_id: int
    status: str


def _is_admin(user_id: int) -> bool:
    return user_id == settings.ADMIN_TELEGRAM_ID


def _admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast")],
            [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
            [InlineKeyboardButton(text="🔄 Изменить статус заказа", callback_data="admin_order_status")],
        ]
    )


def _back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
        ]
    )


def _order_id_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="admin_panel")]
        ]
    )


# ─── /admin command ───────────────────────────────────────────────────────────

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        return
    await state.set_state(None)
    await message.answer(
        "🛠 <b>Админ-панель</b>\n\nВыберите действие:",
        reply_markup=_admin_kb(),
    )


@router.callback_query(F.data == "admin_panel")
async def cb_admin_panel(callback: CallbackQuery, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer()
        return
    await state.set_state(None)
    await callback.message.edit_text(
        "🛠 <b>Админ-панель</b>\n\nВыберите действие:",
        reply_markup=_admin_kb(),
    )
    await callback.answer()


# ─── Statistics ───────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin_stats")
async def cb_admin_stats(callback: CallbackQuery, session: AsyncSession) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer()
        return

    users = await crud.get_users_count(session)
    orders = await crud.get_orders_count(session)
    revenue = await crud.get_total_revenue(session)

    await callback.message.edit_text(
        "📊 <b>Статистика</b>\n\n"
        f"👤 Пользователей: <b>{users}</b>\n"
        f"📦 Заказов: <b>{orders}</b>\n"
        f"💰 Выручка (без отменённых): <b>{revenue:,.0f} ₸</b>",
        reply_markup=_back_kb(),
    )
    await callback.answer()


# ─── Order status: ask for order ID ──────────────────────────────────────────

@router.callback_query(F.data == "admin_order_status")
async def cb_admin_order_status(callback: CallbackQuery, state: FSMContext) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer()
        return

    await state.set_state(AdminStates.waiting_order_id)
    # Remember this message so we can edit it after the admin types the ID
    await state.update_data(panel_msg_id=callback.message.message_id)

    await callback.message.edit_text(
        "🔄 <b>Изменить статус заказа</b>\n\n"
        "Введите номер заказа:",
        reply_markup=_order_id_kb(),
    )
    await callback.answer()


# ─── Order status: receive order ID ──────────────────────────────────────────

@router.message(StateFilter(AdminStates.waiting_order_id))
async def handle_order_id(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    if not _is_admin(message.from_user.id):
        return

    # Clean up the admin's typed message from the chat
    try:
        await message.delete()
    except Exception:
        pass

    data = await state.get_data()
    panel_msg_id: int = data.get("panel_msg_id", 0)
    raw = (message.text or "").strip()

    async def _edit(text: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await message.bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=panel_msg_id,
                text=text,
                reply_markup=kb,
            )
        except Exception as exc:
            logger.debug("edit_message_text failed: %s", exc)

    if not raw.isdigit():
        await _edit(
            "🔄 <b>Изменить статус заказа</b>\n\n"
            "⚠️ Номер заказа должен быть числом.\n"
            "Попробуйте ещё раз:",
            _order_id_kb(),
        )
        return

    order = await crud.get_order_by_id(session, int(raw))
    if not order:
        await _edit(
            f"🔄 <b>Изменить статус заказа</b>\n\n"
            f"❌ Заказ <b>#{raw}</b> не найден.\n"
            "Введите другой номер:",
            _order_id_kb(),
        )
        return

    # Order found — exit FSM, show status picker
    await state.set_state(None)

    cur_emoji = _STATUS_EMOJI.get(order.status, "❓")
    cur_label = _STATUS_LABEL.get(order.status, str(order.status))
    user_ref = (
        f"@{order.user.username}" if order.user and order.user.username
        else f"id:{order.user.telegram_id}" if order.user
        else "—"
    )

    lines = [
        f"📦 <b>Заказ #{order.id}</b>",
        f"👤 Клиент: {user_ref}",
        f"💵 Сумма: {order.total_price:,.0f} ₸",
        f"Статус: {cur_emoji} <b>{cur_label}</b>\n",
        "Выберите новый статус:",
    ]

    rows: list[list[InlineKeyboardButton]] = []
    for status in OrderStatus:
        if status == order.status:
            continue  # skip current status
        rows.append([
            InlineKeyboardButton(
                text=f"{_STATUS_EMOJI[status]} {_STATUS_LABEL[status]}",
                callback_data=OrderStatusCB(
                    order_id=order.id, status=status.value
                ).pack(),
            )
        ])
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")])

    await _edit("\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


# ─── Order status: apply new status ──────────────────────────────────────────

@router.callback_query(OrderStatusCB.filter())
async def cb_change_order_status(
    callback: CallbackQuery,
    callback_data: OrderStatusCB,
    session: AsyncSession,
) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer()
        return

    try:
        new_status = OrderStatus(callback_data.status)
    except ValueError:
        await callback.answer("Неверный статус заказа", show_alert=True)
        return

    order = await crud.update_order_status(session, callback_data.order_id, new_status)
    if not order:
        await callback.answer("Заказ не найден", show_alert=True)
        return

    emoji = _STATUS_EMOJI[new_status]
    label = _STATUS_LABEL[new_status]

    await callback.message.edit_text(
        f"✅ Статус заказа <b>#{order.id}</b> обновлён\n\n"
        f"{emoji} <b>{label}</b>",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(
                    text="🔄 Другой заказ",
                    callback_data="admin_order_status",
                )],
                [InlineKeyboardButton(
                    text="◀️ Админ-панель",
                    callback_data="admin_panel",
                )],
            ]
        ),
    )
    await callback.answer(f"Статус: {label}")

    # Notify the customer
    if order.user:
        notify_label = _NOTIFY_LABEL.get(new_status, label.lower())
        try:
            await callback.bot.send_message(
                chat_id=order.user.telegram_id,
                text=(
                    f"📦 <b>Обновление по заказу #{order.id}</b>\n\n"
                    f"{emoji} Ваш заказ <b>{notify_label}</b>."
                ),
            )
        except Exception as exc:
            logger.debug(
                "Could not notify user %d: %s", order.user.telegram_id, exc
            )
