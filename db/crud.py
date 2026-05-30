from datetime import datetime, timezone
from typing import Optional


def _utcnow() -> datetime:
    """Timezone-aware UTC instant stored as a naive datetime for SQLite compatibility."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .models import (
    Broadcast,
    Category,
    DiscountType,
    Order,
    OrderItem,
    OrderStatus,
    Product,
    PromoCode,
    Review,
    User,
)


# ─── User ─────────────────────────────────────────────────────────────────────

async def get_user_by_telegram_id(
    session: AsyncSession, telegram_id: int
) -> Optional[User]:
    result = await session.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    return result.scalar_one_or_none()


async def create_user(
    session: AsyncSession,
    telegram_id: int,
    username: Optional[str] = None,
) -> User:
    user = User(telegram_id=telegram_id, username=username)
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def get_or_create_user(
    session: AsyncSession,
    telegram_id: int,
    username: Optional[str] = None,
) -> tuple[User, bool]:
    user = await get_user_by_telegram_id(session, telegram_id)
    if user is not None:
        if username and user.username != username:
            user.username = username
            await session.commit()
            await session.refresh(user)
        return user, False
    user = await create_user(session, telegram_id, username)
    return user, True


async def update_user(
    session: AsyncSession,
    telegram_id: int,
    phone: Optional[str] = None,
    address: Optional[str] = None,
    username: Optional[str] = None,
) -> Optional[User]:
    user = await get_user_by_telegram_id(session, telegram_id)
    if not user:
        return None
    if phone is not None:
        user.phone = phone
    if address is not None:
        user.address = address
    if username is not None:
        user.username = username
    await session.commit()
    await session.refresh(user)
    return user


async def get_all_users(session: AsyncSession) -> list[User]:
    result = await session.execute(select(User).order_by(User.created_at.desc()))
    return list(result.scalars().all())


async def get_users_count(session: AsyncSession) -> int:
    result = await session.execute(select(func.count(User.id)))
    return result.scalar_one()


async def get_orders_count(session: AsyncSession) -> int:
    result = await session.execute(select(func.count(Order.id)))
    return result.scalar_one()


async def get_total_revenue(session: AsyncSession) -> float:
    result = await session.execute(
        select(func.sum(Order.total_price)).where(
            Order.status != OrderStatus.cancelled
        )
    )
    return result.scalar() or 0.0


# ─── Category ─────────────────────────────────────────────────────────────────

async def get_all_categories(
    session: AsyncSession, active_only: bool = True
) -> list[Category]:
    stmt = select(Category)
    if active_only:
        stmt = stmt.where(Category.is_active == True)  # noqa: E712
    result = await session.execute(stmt.order_by(Category.id))
    return list(result.scalars().all())


async def get_category_by_id(
    session: AsyncSession, category_id: int
) -> Optional[Category]:
    result = await session.execute(
        select(Category).where(Category.id == category_id)
    )
    return result.scalar_one_or_none()


async def create_category(
    session: AsyncSession,
    name: str,
    description: Optional[str] = None,
    image_url: Optional[str] = None,
    is_active: bool = True,
) -> Category:
    category = Category(
        name=name,
        description=description,
        image_url=image_url,
        is_active=is_active,
    )
    session.add(category)
    await session.commit()
    await session.refresh(category)
    return category


async def update_category(
    session: AsyncSession,
    category_id: int,
    **kwargs,
) -> Optional[Category]:
    category = await get_category_by_id(session, category_id)
    if not category:
        return None
    allowed = {"name", "description", "image_url", "is_active"}
    for key, value in kwargs.items():
        if key in allowed:
            setattr(category, key, value)
    await session.commit()
    await session.refresh(category)
    return category


async def toggle_category_active(
    session: AsyncSession, category_id: int
) -> Optional[Category]:
    category = await get_category_by_id(session, category_id)
    if not category:
        return None
    category.is_active = not category.is_active
    await session.commit()
    await session.refresh(category)
    return category


# ─── Product ──────────────────────────────────────────────────────────────────

async def get_product_by_id(
    session: AsyncSession, product_id: int
) -> Optional[Product]:
    result = await session.execute(
        select(Product).where(Product.id == product_id)
    )
    return result.scalar_one_or_none()


async def get_products_by_category(
    session: AsyncSession,
    category_id: int,
    available_only: bool = True,
) -> list[Product]:
    stmt = select(Product).where(Product.category_id == category_id)
    if available_only:
        stmt = stmt.where(Product.is_available == True)  # noqa: E712
    result = await session.execute(stmt.order_by(Product.name))
    return list(result.scalars().all())


async def get_all_products(
    session: AsyncSession, available_only: bool = False
) -> list[Product]:
    stmt = select(Product)
    if available_only:
        stmt = stmt.where(Product.is_available == True)  # noqa: E712
    result = await session.execute(stmt.order_by(Product.category_id, Product.name))
    return list(result.scalars().all())


async def create_product(
    session: AsyncSession,
    name: str,
    price: float,
    category_id: int,
    description: Optional[str] = None,
    images: Optional[list[str]] = None,
    sizes: Optional[list[str]] = None,
    is_available: bool = True,
) -> Product:
    product = Product(
        name=name,
        description=description,
        price=price,
        category_id=category_id,
        images=images or [],
        sizes=sizes or [],
        is_available=is_available,
    )
    session.add(product)
    await session.commit()
    await session.refresh(product)
    return product


async def update_product(
    session: AsyncSession,
    product_id: int,
    **kwargs,
) -> Optional[Product]:
    product = await get_product_by_id(session, product_id)
    if not product:
        return None
    allowed = {"name", "description", "price", "category_id", "images", "sizes", "is_available"}
    for key, value in kwargs.items():
        if key in allowed:
            setattr(product, key, value)
    await session.commit()
    await session.refresh(product)
    return product


async def toggle_product_availability(
    session: AsyncSession, product_id: int
) -> Optional[Product]:
    product = await get_product_by_id(session, product_id)
    if not product:
        return None
    product.is_available = not product.is_available
    await session.commit()
    await session.refresh(product)
    return product


async def search_products(
    session: AsyncSession,
    query: str,
    available_only: bool = True,
) -> list[Product]:
    pattern = f"%{query}%"
    stmt = select(Product).where(
        Product.name.ilike(pattern) | Product.description.ilike(pattern)
    )
    if available_only:
        stmt = stmt.where(Product.is_available == True)  # noqa: E712
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ─── Order ────────────────────────────────────────────────────────────────────

async def create_order(
    session: AsyncSession,
    user_id: int,
    delivery_address: Optional[str] = None,
    promo_code: Optional[str] = None,
) -> Order:
    order = Order(
        user_id=user_id,
        delivery_address=delivery_address,
        promo_code=promo_code,
        status=OrderStatus.pending,
        total_price=0.0,
    )
    session.add(order)
    await session.commit()
    await session.refresh(order)
    return order


async def get_order_by_id(
    session: AsyncSession, order_id: int
) -> Optional[Order]:
    result = await session.execute(
        select(Order)
        .where(Order.id == order_id)
        .options(
            selectinload(Order.items).selectinload(OrderItem.product),
            selectinload(Order.user),
        )
    )
    return result.scalar_one_or_none()


async def get_orders_by_user(
    session: AsyncSession, user_id: int
) -> list[Order]:
    result = await session.execute(
        select(Order)
        .where(Order.user_id == user_id)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
        .order_by(Order.created_at.desc())
    )
    return list(result.scalars().all())


async def get_all_orders(
    session: AsyncSession,
    status: Optional[OrderStatus] = None,
) -> list[Order]:
    stmt = select(Order).options(
        selectinload(Order.user),
        selectinload(Order.items).selectinload(OrderItem.product),
    )
    if status is not None:
        stmt = stmt.where(Order.status == status)
    result = await session.execute(stmt.order_by(Order.created_at.desc()))
    return list(result.scalars().all())


async def update_order_status(
    session: AsyncSession,
    order_id: int,
    status: OrderStatus,
) -> Optional[Order]:
    order = await get_order_by_id(session, order_id)
    if not order:
        return None
    order.status = status
    await session.commit()
    await session.refresh(order)
    return order


async def update_order_total(
    session: AsyncSession,
    order_id: int,
    total_price: float,
) -> Optional[Order]:
    result = await session.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        return None
    order.total_price = total_price
    await session.commit()
    await session.refresh(order)
    return order


async def recalculate_order_total(
    session: AsyncSession, order_id: int
) -> float:
    result = await session.execute(
        select(func.sum(OrderItem.price * OrderItem.quantity)).where(
            OrderItem.order_id == order_id
        )
    )
    total = result.scalar() or 0.0
    await update_order_total(session, order_id, total)
    return total


async def update_order_delivery_address(
    session: AsyncSession,
    order_id: int,
    delivery_address: str,
) -> Optional[Order]:
    result = await session.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        return None
    order.delivery_address = delivery_address
    await session.commit()
    await session.refresh(order)
    return order


# ─── OrderItem ────────────────────────────────────────────────────────────────

async def add_order_item(
    session: AsyncSession,
    order_id: int,
    product_id: int,
    quantity: int,
    price: float,
    size: Optional[str] = None,
) -> OrderItem:
    result = await session.execute(
        select(OrderItem).where(
            OrderItem.order_id == order_id,
            OrderItem.product_id == product_id,
            OrderItem.size == size,
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        existing.quantity += quantity
        await session.commit()
        await session.refresh(existing)
        await recalculate_order_total(session, order_id)
        return existing

    item = OrderItem(
        order_id=order_id,
        product_id=product_id,
        quantity=quantity,
        price=price,
        size=size,
    )
    session.add(item)
    await session.commit()
    await session.refresh(item)
    await recalculate_order_total(session, order_id)
    return item


async def get_order_items(
    session: AsyncSession, order_id: int
) -> list[OrderItem]:
    result = await session.execute(
        select(OrderItem)
        .where(OrderItem.order_id == order_id)
        .options(selectinload(OrderItem.product))
    )
    return list(result.scalars().all())


async def update_order_item_quantity(
    session: AsyncSession,
    item_id: int,
    quantity: int,
) -> Optional[OrderItem]:
    result = await session.execute(
        select(OrderItem).where(OrderItem.id == item_id)
    )
    item = result.scalar_one_or_none()
    if not item:
        return None
    order_id = item.order_id
    if quantity <= 0:
        await session.delete(item)
        await session.commit()
        await recalculate_order_total(session, order_id)
        return None
    item.quantity = quantity
    await session.commit()
    await session.refresh(item)
    await recalculate_order_total(session, order_id)
    return item


async def remove_order_item(
    session: AsyncSession, item_id: int
) -> bool:
    result = await session.execute(
        select(OrderItem).where(OrderItem.id == item_id)
    )
    item = result.scalar_one_or_none()
    if not item:
        return False
    order_id = item.order_id
    await session.delete(item)
    await session.commit()
    await recalculate_order_total(session, order_id)
    return True


async def clear_order_items(session: AsyncSession, order_id: int) -> None:
    items = await get_order_items(session, order_id)
    for item in items:
        await session.delete(item)
    await session.commit()
    await update_order_total(session, order_id, 0.0)


# ─── PromoCode ────────────────────────────────────────────────────────────────

async def get_promo_by_code(
    session: AsyncSession, code: str
) -> Optional[PromoCode]:
    result = await session.execute(
        select(PromoCode).where(PromoCode.code == code.strip().upper())
    )
    return result.scalar_one_or_none()


async def validate_promo_code(
    session: AsyncSession,
    code: str,
    order_total: float,
) -> tuple[bool, str, Optional[PromoCode]]:
    promo = await get_promo_by_code(session, code)
    if not promo:
        return False, "Промокод не найден", None
    if not promo.is_active:
        return False, "Промокод неактивен", None
    if promo.expires_at and promo.expires_at < _utcnow():
        return False, "Срок действия промокода истёк", None
    if promo.max_uses is not None and promo.used_count >= promo.max_uses:
        return False, "Промокод исчерпал лимит использований", None
    if order_total < promo.min_order:
        return (
            False,
            f"Минимальная сумма заказа для промокода: {promo.min_order:,.0f}₸",
            None,
        )
    return True, "OK", promo


def calculate_discount(promo: PromoCode, order_total: float) -> float:
    if promo.discount_type == DiscountType.percent:
        return round(order_total * promo.discount_value / 100, 2)
    return min(promo.discount_value, order_total)


async def use_promo_code(
    session: AsyncSession, code: str
) -> Optional[PromoCode]:
    promo = await get_promo_by_code(session, code)
    if not promo:
        return None
    promo.used_count += 1
    await session.commit()
    await session.refresh(promo)
    return promo


async def create_promo_code(
    session: AsyncSession,
    code: str,
    discount_type: DiscountType,
    discount_value: float,
    min_order: float = 0.0,
    max_uses: Optional[int] = None,
    expires_at: Optional[datetime] = None,
    is_active: bool = True,
) -> PromoCode:
    promo = PromoCode(
        code=code.strip().upper(),
        discount_type=discount_type,
        discount_value=discount_value,
        min_order=min_order,
        max_uses=max_uses,
        expires_at=expires_at,
        is_active=is_active,
    )
    session.add(promo)
    await session.commit()
    await session.refresh(promo)
    return promo


async def get_all_promo_codes(session: AsyncSession) -> list[PromoCode]:
    result = await session.execute(select(PromoCode).order_by(PromoCode.id))
    return list(result.scalars().all())


async def toggle_promo_active(
    session: AsyncSession, promo_id: int
) -> Optional[PromoCode]:
    result = await session.execute(
        select(PromoCode).where(PromoCode.id == promo_id)
    )
    promo = result.scalar_one_or_none()
    if not promo:
        return None
    promo.is_active = not promo.is_active
    await session.commit()
    await session.refresh(promo)
    return promo


async def deactivate_expired_promos(session: AsyncSession) -> int:
    result = await session.execute(
        select(PromoCode).where(
            PromoCode.is_active == True,  # noqa: E712
            PromoCode.expires_at < _utcnow(),
        )
    )
    expired = list(result.scalars().all())
    for promo in expired:
        promo.is_active = False
    await session.commit()
    return len(expired)


# ─── Review ───────────────────────────────────────────────────────────────────

async def create_review(
    session: AsyncSession,
    user_id: int,
    rating: int,
    text: Optional[str] = None,
) -> Review:
    review = Review(user_id=user_id, rating=rating, text=text)
    session.add(review)
    await session.commit()
    await session.refresh(review)
    return review


async def get_reviews_by_user(
    session: AsyncSession, user_id: int
) -> list[Review]:
    result = await session.execute(
        select(Review)
        .where(Review.user_id == user_id)
        .order_by(Review.created_at.desc())
    )
    return list(result.scalars().all())


# ─── Broadcast ────────────────────────────────────────────────────────────────

async def create_broadcast(
    session: AsyncSession,
    message: str,
    sent_by: int,
) -> Broadcast:
    broadcast = Broadcast(message=message, sent_by=sent_by)
    session.add(broadcast)
    await session.commit()
    await session.refresh(broadcast)
    return broadcast


async def get_all_broadcasts(session: AsyncSession) -> list[Broadcast]:
    result = await session.execute(
        select(Broadcast).order_by(Broadcast.sent_at.desc())
    )
    return list(result.scalars().all())


async def get_broadcast_by_id(
    session: AsyncSession, broadcast_id: int
) -> Optional[Broadcast]:
    result = await session.execute(
        select(Broadcast).where(Broadcast.id == broadcast_id)
    )
    return result.scalar_one_or_none()
