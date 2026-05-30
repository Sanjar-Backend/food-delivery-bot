from typing import Optional

from aiogram import Router
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)

from bot.services.cart_service import (
    CartItem,
    clear_cart,
    get_cart,
    get_total,
    remove_from_cart,
    update_quantity,
)
from core.config import settings

router = Router(name="cart")


# ─── Callback data ────────────────────────────────────────────────────────────

class CartQtyCB(CallbackData, prefix="cqty"):
    product_id: int
    size: str   # actual size string or "none"
    delta: int  # +1 or -1


class CartRemoveCB(CallbackData, prefix="crm"):
    product_id: int
    size: str   # actual size string or "none"


# ─── Helpers ──────────────────────────────────────────────────────────────────

_NONE_SIZE = "none"


def _pack_size(size: Optional[str]) -> str:
    return size if size is not None else _NONE_SIZE


def _unpack_size(value: str) -> Optional[str]:
    return None if value == _NONE_SIZE else value


def _cart_text(items: list[CartItem]) -> str:
    if not items:
        return (
            "🛒 <b>Корзина пуста</b>\n\n"
            "Перейдите в меню и выберите блюда!"
        )

    lines = ["🛒 <b>Ваша корзина</b>\n"]
    for i, item in enumerate(items, 1):
        size_label = f" <i>({item.size})</i>" if item.size else ""
        subtotal = item.price * item.quantity
        lines.append(f"{i}. <b>{item.name}</b>{size_label}")
        lines.append(f"   {item.quantity} × {item.price:,.0f} ₸ = <b>{subtotal:,.0f} ₸</b>")

    total = get_total(items)
    lines.append(f"\n💰 Итого: <b>{total:,.0f} ₸</b>")

    min_order = settings.MIN_ORDER_AMOUNT
    if total < min_order:
        shortage = min_order - total
        lines.append(
            f"\n⚠️ Минимальная сумма заказа — <b>{min_order:,.0f} ₸</b>\n"
            f"Добавьте ещё на <b>{shortage:,.0f} ₸</b> для оформления"
        )

    return "\n".join(lines)


def _cart_kb(items: list[CartItem]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    for item in items:
        size_k = _pack_size(item.size)
        size_label = f" ({item.size})" if item.size else ""

        rows.append([InlineKeyboardButton(
            text=f"🗑 {item.name}{size_label}",
            callback_data=CartRemoveCB(product_id=item.product_id, size=size_k).pack(),
        )])
        rows.append([
            InlineKeyboardButton(
                text="➖",
                callback_data=CartQtyCB(product_id=item.product_id, size=size_k, delta=-1).pack(),
            ),
            InlineKeyboardButton(text=str(item.quantity), callback_data="noop"),
            InlineKeyboardButton(
                text="➕",
                callback_data=CartQtyCB(product_id=item.product_id, size=size_k, delta=1).pack(),
            ),
        ])

    if items:
        total = get_total(items)
        rows.append([InlineKeyboardButton(text="🗑 Очистить корзину", callback_data="cart_clear")])
        if total >= settings.MIN_ORDER_AMOUNT:
            rows.append([InlineKeyboardButton(text="✅ Оформить заказ", callback_data="checkout")])

    rows.append([
        InlineKeyboardButton(text="🍽 Меню", callback_data="menu"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ─── Handlers ─────────────────────────────────────────────────────────────────

@router.callback_query(lambda c: c.data == "cart")
async def cb_show_cart(callback: CallbackQuery, state: FSMContext) -> None:
    items = await get_cart(state)
    if callback.message.photo:
        await callback.message.answer(text=_cart_text(items), reply_markup=_cart_kb(items))
        await callback.message.delete()
    else:
        await callback.message.edit_text(text=_cart_text(items), reply_markup=_cart_kb(items))
    await callback.answer()


@router.callback_query(CartQtyCB.filter())
async def cb_cart_qty(
    callback: CallbackQuery,
    callback_data: CartQtyCB,
    state: FSMContext,
) -> None:
    size = _unpack_size(callback_data.size)
    items = await update_quantity(state, callback_data.product_id, size, callback_data.delta)
    await callback.message.edit_text(text=_cart_text(items), reply_markup=_cart_kb(items))
    await callback.answer()


@router.callback_query(CartRemoveCB.filter())
async def cb_cart_remove(
    callback: CallbackQuery,
    callback_data: CartRemoveCB,
    state: FSMContext,
) -> None:
    size = _unpack_size(callback_data.size)
    items = await remove_from_cart(state, callback_data.product_id, size)
    await callback.message.edit_text(text=_cart_text(items), reply_markup=_cart_kb(items))
    await callback.answer("Позиция удалена из корзины")


@router.callback_query(lambda c: c.data == "cart_clear")
async def cb_cart_clear(callback: CallbackQuery, state: FSMContext) -> None:
    await clear_cart(state)
    empty: list[CartItem] = []
    await callback.message.edit_text(text=_cart_text(empty), reply_markup=_cart_kb(empty))
    await callback.answer("🗑 Корзина очищена")


