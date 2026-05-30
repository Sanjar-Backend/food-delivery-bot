from aiogram import F, Router
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from sqlalchemy.ext.asyncio import AsyncSession

from db import crud
from db.models import OrderStatus

router = Router(name="orders")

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

_MAX_ORDERS = 10


class OrderDetailCB(CallbackData, prefix="ord"):
    order_id: int


# ─── Order list ───────────────────────────────────────────────────────────────

@router.callback_query(F.data == "my_orders")
async def cb_my_orders(
    callback: CallbackQuery,
    session: AsyncSession,
) -> None:
    tg_user = callback.from_user
    db_user, _ = await crud.get_or_create_user(
        session=session,
        telegram_id=tg_user.id,
        username=tg_user.username,
    )

    orders = await crud.get_orders_by_user(session, db_user.id)

    if not orders:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🍽 В меню", callback_data="menu")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
            ]
        )
        await callback.message.edit_text(
            "📦 <b>Мои заказы</b>\n\nУ вас пока нет заказов. Давайте исправим это! 😊",
            reply_markup=kb,
        )
        await callback.answer()
        return

    rows: list[list[InlineKeyboardButton]] = []
    for order in orders[:_MAX_ORDERS]:
        emoji = _STATUS_EMOJI.get(order.status, "❓")
        date_str = order.created_at.strftime("%d.%m.%Y")
        rows.append([
            InlineKeyboardButton(
                text=f"#{order.id} · {order.total_price:,.0f} ₸ · {emoji} · {date_str}",
                callback_data=OrderDetailCB(order_id=order.id).pack(),
            )
        ])

    rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)

    total_count = len(orders)
    shown = min(total_count, _MAX_ORDERS)
    header = (
        f"📦 <b>Мои заказы</b> — последние {shown} из {total_count}\n"
        if total_count > _MAX_ORDERS
        else f"📦 <b>Мои заказы</b> · всего {total_count}\n"
    )
    await callback.message.edit_text(header, reply_markup=kb)
    await callback.answer()


# ─── Order detail ─────────────────────────────────────────────────────────────

@router.callback_query(OrderDetailCB.filter())
async def cb_order_detail(
    callback: CallbackQuery,
    callback_data: OrderDetailCB,
    session: AsyncSession,
) -> None:
    order = await crud.get_order_by_id(session, callback_data.order_id)
    if not order:
        await callback.answer("Заказ не найден", show_alert=True)
        return

    tg_user = callback.from_user
    db_user = await crud.get_user_by_telegram_id(session, tg_user.id)
    if not db_user or order.user_id != db_user.id:
        await callback.answer("Нет доступа к этому заказу", show_alert=True)
        return

    emoji = _STATUS_EMOJI.get(order.status, "❓")
    status_label = _STATUS_LABEL.get(order.status, str(order.status))
    date_str = order.created_at.strftime("%d.%m.%Y %H:%M")

    lines = [
        f"📦 <b>Заказ #{order.id}</b>",
        f"📅 {date_str}",
        f"Статус: {emoji} <b>{status_label}</b>\n",
    ]

    for item in order.items:
        name = item.product.name if item.product else f"Товар #{item.product_id}"
        size_label = f" ({item.size})" if item.size else ""
        subtotal = item.price * item.quantity
        lines.append(f"• {name}{size_label} × {item.quantity} — {subtotal:,.0f} ₸")

    lines.append(f"\n💵 Итого: <b>{order.total_price:,.0f} ₸</b>")
    if order.promo_code:
        lines.append(f"🎟 Промокод: {order.promo_code}")
    if order.delivery_address:
        lines.append(f"📍 Адрес: {order.delivery_address}")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="◀️ К списку заказов", callback_data="my_orders")],
            [InlineKeyboardButton(text="🍽 В меню", callback_data="menu")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
        ]
    )
    await callback.message.edit_text("\n".join(lines), reply_markup=kb)
    await callback.answer()
