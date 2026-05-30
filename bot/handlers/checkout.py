from typing import Optional

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardRemove,
)
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.cart_service import CartItem, clear_cart, get_cart, get_total
from bot.services.order_service import create_order_from_cart
from core.config import settings
from db import crud

router = Router(name="checkout")


class CheckoutStates(StatesGroup):
    waiting_address = State()
    waiting_promo = State()
    confirming = State()


# ─── Keyboard helpers ─────────────────────────────────────────────────────────

def _cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_checkout")]]
    )


def _promo_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_promo")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_checkout")],
        ]
    )


# ─── Cart re-render (used on cancel) ─────────────────────────────────────────

def _cart_summary_text(items: list[CartItem]) -> str:
    if not items:
        return "🛒 <b>Корзина пуста</b>\n\nПерейдите в меню и выберите блюда!"
    lines = ["🛒 <b>Ваша корзина</b>\n"]
    for i, item in enumerate(items, 1):
        size_label = f" <i>({item.size})</i>" if item.size else ""
        subtotal = item.price * item.quantity
        lines.append(f"{i}. <b>{item.name}</b>{size_label}")
        lines.append(f"   {item.quantity} × {item.price:,.0f} ₸ = <b>{subtotal:,.0f} ₸</b>")
    total = get_total(items)
    lines.append(f"\n💰 Итого: <b>{total:,.0f} ₸</b>")
    return "\n".join(lines)


def _cart_nav_kb(items: list[CartItem]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if items and get_total(items) >= settings.MIN_ORDER_AMOUNT:
        rows.append([InlineKeyboardButton(text="✅ Оформить заказ", callback_data="checkout")])
    rows.append([InlineKeyboardButton(text="🗑 Очистить корзину", callback_data="cart_clear")])
    rows.append([
        InlineKeyboardButton(text="🍽 Меню", callback_data="menu"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ─── Summary builder ──────────────────────────────────────────────────────────

async def _build_summary(state: FSMContext) -> tuple[str, InlineKeyboardMarkup]:
    items = await get_cart(state)
    data = await state.get_data()
    raw_total = get_total(items)
    discount = float(data.get("discount", 0.0))
    promo_code: Optional[str] = data.get("promo_code")
    final_total = max(0.0, raw_total - discount)
    address: str = data.get("delivery_address") or "—"

    lines = ["🧾 <b>Итоговый заказ</b>\n"]
    for item in items:
        size_label = f" <i>({item.size})</i>" if item.size else ""
        subtotal = item.price * item.quantity
        lines.append(f"• <b>{item.name}</b>{size_label} × {item.quantity} — {subtotal:,.0f} ₸")

    lines.append(f"\n💰 Сумма: {raw_total:,.0f} ₸")
    if promo_code and discount > 0:
        lines.append(f"🎟 Промокод <b>{promo_code}</b>: −{discount:,.0f} ₸")
        lines.append(f"✅ Итого со скидкой: <b>{final_total:,.0f} ₸</b>")
    else:
        lines.append(f"💵 К оплате: <b>{final_total:,.0f} ₸</b>")
    lines.append(f"\n📍 Адрес доставки: {address}")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить заказ", callback_data="confirm_order")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_checkout")],
        ]
    )
    return "\n".join(lines), kb


# ─── Step 1: Initiate checkout ────────────────────────────────────────────────

@router.callback_query(F.data == "checkout")
async def cb_checkout_start(callback: CallbackQuery, state: FSMContext) -> None:
    items = await get_cart(state)
    total = get_total(items)

    if not items:
        await callback.answer("Корзина пуста", show_alert=True)
        return

    if total < settings.MIN_ORDER_AMOUNT:
        await callback.answer(
            f"⚠️ Минимальная сумма заказа — {settings.MIN_ORDER_AMOUNT:,.0f} ₸\n"
            f"Сейчас в корзине: {total:,.0f} ₸",
            show_alert=True,
        )
        return

    lines = ["🧾 <b>Ваш заказ</b>\n"]
    for item in items:
        size_label = f" <i>({item.size})</i>" if item.size else ""
        subtotal = item.price * item.quantity
        lines.append(f"• <b>{item.name}</b>{size_label} × {item.quantity} — {subtotal:,.0f} ₸")
    lines.append(f"\n💰 Сумма: <b>{total:,.0f} ₸</b>")

    await state.update_data(delivery_address=None, promo_code=None, discount=0.0)
    await state.set_state(CheckoutStates.waiting_address)

    # Show order summary with inline cancel button
    if callback.message.photo:
        await callback.message.answer("\n".join(lines), reply_markup=_cancel_kb())
        await callback.message.delete()
    else:
        await callback.message.edit_text("\n".join(lines), reply_markup=_cancel_kb())

    # Separate message: removes any active reply keyboard so the user can type freely
    await callback.message.answer(
        "📍 <b>Введите адрес доставки:</b>",
        reply_markup=ReplyKeyboardRemove(),
    )
    await callback.answer()


# ─── Step 2: Receive delivery address ─────────────────────────────────────────

@router.message(StateFilter(CheckoutStates.waiting_address))
async def handle_address(message: Message, state: FSMContext) -> None:
    address = (message.text or "").strip()
    if len(address) < 5:
        await message.answer(
            "⚠️ Пожалуйста, введите более подробный адрес (минимум 5 символов).",
            reply_markup=_cancel_kb(),
        )
        return

    await state.update_data(delivery_address=address)
    await state.set_state(CheckoutStates.waiting_promo)

    await message.answer(
        "🎟 <b>Есть промокод?</b>\n\n"
        "Введите промокод для получения скидки\n"
        "или нажмите <b>Пропустить</b>.",
        reply_markup=_promo_kb(),
    )


# ─── Step 3a: Receive promo code via text ─────────────────────────────────────

@router.message(StateFilter(CheckoutStates.waiting_promo))
async def handle_promo_input(message: Message, state: FSMContext, session: AsyncSession) -> None:
    code = (message.text or "").strip()
    items = await get_cart(state)
    raw_total = get_total(items)

    ok, reason, promo = await crud.validate_promo_code(session, code, raw_total)

    if not ok:
        await message.answer(
            f"❌ <b>Промокод не принят:</b> {reason}\n\n"
            "Введите другой промокод или нажмите <b>Пропустить</b>.",
            reply_markup=_promo_kb(),
        )
        return

    discount = crud.calculate_discount(promo, raw_total)
    await state.update_data(promo_code=code.strip().upper(), discount=discount)
    await state.set_state(CheckoutStates.confirming)

    text, kb = await _build_summary(state)
    await message.answer(text, reply_markup=kb)


# ─── Step 3b: Skip promo code ─────────────────────────────────────────────────

@router.callback_query(StateFilter(CheckoutStates.waiting_promo), F.data == "skip_promo")
async def cb_skip_promo(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(promo_code=None, discount=0.0)
    await state.set_state(CheckoutStates.confirming)

    text, kb = await _build_summary(state)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


# ─── Step 4: Confirm and place order ─────────────────────────────────────────

@router.callback_query(StateFilter(CheckoutStates.confirming), F.data == "confirm_order")
async def cb_confirm_order(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    items = await get_cart(state)
    if not items:
        await callback.answer("Корзина пуста — начните заново.", show_alert=True)
        await state.clear()
        return

    data = await state.get_data()
    address: str = data.get("delivery_address") or ""
    promo_code: Optional[str] = data.get("promo_code")

    tg_user = callback.from_user
    db_user, _ = await crud.get_or_create_user(
        session=session,
        telegram_id=tg_user.id,
        username=tg_user.username,
    )

    order, _ = await create_order_from_cart(
        session=session,
        user_id=db_user.id,
        cart_items=items,
        delivery_address=address,
        bot=callback.bot,
        telegram_id=tg_user.id,
        username=tg_user.username,
        first_name=tg_user.first_name or "",
        promo_code=promo_code,
    )

    await clear_cart(state)
    await state.clear()

    text = (
        f"✅ <b>Заказ #{order.id} оформлен!</b>\n\n"
        f"📍 Адрес: {address}\n"
        f"💵 К оплате: <b>{order.total_price:,.0f} ₸</b>\n\n"
        "⏳ Статус: <i>Ожидает подтверждения</i>\n\n"
        "Мы свяжемся с вами в ближайшее время. Спасибо за заказ! 🙏"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📦 Мои заказы", callback_data="my_orders")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
        ]
    )
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer("🎉 Заказ оформлен!")


# ─── Cancel checkout (any step) ───────────────────────────────────────────────

@router.callback_query(F.data == "cancel_checkout")
async def cb_cancel_checkout(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(None)  # exit FSM state, preserve cart items in FSM data
    items = await get_cart(state)
    text = _cart_summary_text(items)
    kb = _cart_nav_kb(items)
    if callback.message.photo:
        await callback.message.answer(text=text, reply_markup=kb)
        await callback.message.delete()
    else:
        await callback.message.edit_text(text=text, reply_markup=kb)
    await callback.answer("Оформление отменено")
