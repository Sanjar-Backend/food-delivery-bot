import html
from typing import Optional

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.cart_service import CartItem, get_total
from core.config import settings
from db import crud
from db.models import Order


async def create_order_from_cart(
    *,
    session: AsyncSession,
    user_id: int,
    cart_items: list[CartItem],
    delivery_address: str,
    bot: Bot,
    telegram_id: int,
    username: Optional[str] = None,
    first_name: str = "",
    promo_code: Optional[str] = None,
) -> tuple[Order, float]:
    """Create order, apply promo discount, notify admin. Returns (order, discount_amount)."""
    raw_total = get_total(cart_items)
    discount = 0.0
    valid_promo: Optional[str] = None

    if promo_code:
        ok, _, promo = await crud.validate_promo_code(session, promo_code, raw_total)
        if ok and promo:
            discount = crud.calculate_discount(promo, raw_total)
            await crud.use_promo_code(session, promo_code)
            valid_promo = promo_code.strip().upper()

    final_total = max(0.0, raw_total - discount)

    order = await crud.create_order(
        session=session,
        user_id=user_id,
        delivery_address=delivery_address,
        promo_code=valid_promo,
    )

    for item in cart_items:
        await crud.add_order_item(
            session=session,
            order_id=order.id,
            product_id=item.product_id,
            quantity=item.quantity,
            price=item.price,
            size=item.size or None,
        )

    await crud.update_order_total(session, order.id, final_total)
    order.total_price = final_total

    await _notify_admin(
        bot=bot,
        order_id=order.id,
        items=cart_items,
        delivery_address=delivery_address,
        raw_total=raw_total,
        discount=discount,
        final_total=final_total,
        promo_code=valid_promo,
        telegram_id=telegram_id,
        username=username,
        first_name=first_name,
    )

    return order, discount


async def _notify_admin(
    *,
    bot: Bot,
    order_id: int,
    items: list[CartItem],
    delivery_address: str,
    raw_total: float,
    discount: float,
    final_total: float,
    promo_code: Optional[str],
    telegram_id: int,
    username: Optional[str],
    first_name: str,
) -> None:
    if username:
        user_ref = f"@{username}"
    else:
        user_ref = f'<a href="tg://user?id={telegram_id}">{html.escape(first_name)}</a>'

    lines = [
        f"🔔 <b>Новый заказ #{order_id}</b>",
        f"👤 {user_ref} · <code>{telegram_id}</code>\n",
    ]
    for item in items:
        size_label = f" ({item.size})" if item.size else ""
        subtotal = item.price * item.quantity
        lines.append(f"• {item.name}{size_label} × {item.quantity} — {subtotal:,.0f} ₸")

    lines.append(f"\n📍 {html.escape(delivery_address)}")
    if promo_code and discount > 0:
        lines.append(f"🎟 {promo_code}: −{discount:,.0f} ₸")
        lines.append(f"💰 Без скидки: {raw_total:,.0f} ₸")
    lines.append(f"💵 <b>К оплате: {final_total:,.0f} ₸</b>")

    try:
        await bot.send_message(chat_id=settings.ADMIN_TELEGRAM_ID, text="\n".join(lines))
    except Exception:
        pass
