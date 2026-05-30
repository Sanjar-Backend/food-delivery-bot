from dataclasses import asdict, dataclass
from typing import Optional

from aiogram.fsm.context import FSMContext

_CART_KEY = "cart_items"


@dataclass
class CartItem:
    product_id: int
    name: str
    price: float
    quantity: int
    size: Optional[str] = None


async def get_cart(state: FSMContext) -> list[CartItem]:
    data = await state.get_data()
    return [CartItem(**item) for item in data.get(_CART_KEY, [])]


async def _save(state: FSMContext, items: list[CartItem]) -> None:
    await state.update_data({_CART_KEY: [asdict(item) for item in items]})


async def add_to_cart(
    state: FSMContext,
    product_id: int,
    name: str,
    price: float,
    size: Optional[str] = None,
    quantity: int = 1,
) -> list[CartItem]:
    items = await get_cart(state)
    for item in items:
        if item.product_id == product_id and item.size == size:
            item.quantity += quantity
            await _save(state, items)
            return items
    items.append(CartItem(product_id=product_id, name=name, price=price, quantity=quantity, size=size))
    await _save(state, items)
    return items


async def update_quantity(
    state: FSMContext,
    product_id: int,
    size: Optional[str],
    delta: int,
) -> list[CartItem]:
    items = await get_cart(state)
    for item in items:
        if item.product_id == product_id and item.size == size:
            item.quantity = max(0, item.quantity + delta)
            break
    items = [i for i in items if i.quantity > 0]
    await _save(state, items)
    return items


async def remove_from_cart(
    state: FSMContext,
    product_id: int,
    size: Optional[str] = None,
) -> list[CartItem]:
    items = await get_cart(state)
    items = [i for i in items if not (i.product_id == product_id and i.size == size)]
    await _save(state, items)
    return items


async def clear_cart(state: FSMContext) -> None:
    await _save(state, [])


def get_total(items: list[CartItem]) -> float:
    return sum(item.price * item.quantity for item in items)
