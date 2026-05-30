from typing import Optional

from aiogram import Router
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.cart_service import add_to_cart
from db import crud
from db.models import Category, Product

router = Router(name="menu")

PRODUCTS_PER_PAGE = 5

_EMOJI_MAP: dict[str, str] = {
    "пицца": "🍕",
    "бургер": "🍔",
    "бургеры": "🍔",
    "напиток": "🥤",
    "напитки": "🥤",
    "суши": "🍱",
    "роллы": "🍱",
    "салат": "🥗",
    "салаты": "🥗",
    "десерт": "🍰",
    "десерты": "🍰",
    "суп": "🍲",
    "супы": "🍲",
    "закуска": "🍟",
    "закуски": "🍟",
    "паста": "🍝",
    "шаурма": "🌯",
    "pizza": "🍕",
    "burger": "🍔",
    "burgers": "🍔",
    "sushi": "🍱",
    "drinks": "🥤",
    "salads": "🥗",
    "desserts": "🍰",
    "soup": "🍲",
    "soups": "🍲",
    "snacks": "🍟",
}


def _cat_emoji(name: str) -> str:
    return _EMOJI_MAP.get(name.strip().lower(), "🍽")


# ─── Callback data ────────────────────────────────────────────────────────────

class CategoryCB(CallbackData, prefix="cat"):
    id: int
    page: int = 0


class ProductCB(CallbackData, prefix="prod"):
    id: int
    cat_id: int
    page: int = 0


class SizeSelectCB(CallbackData, prefix="sizesel"):
    product_id: int
    cat_id: int
    page: int = 0


class SizeChosenCB(CallbackData, prefix="sizechsn"):
    product_id: int
    size_idx: int
    cat_id: int
    page: int = 0


class AddToCartCB(CallbackData, prefix="addcart"):
    product_id: int
    cat_id: int
    page: int = 0


# ─── Keyboards ────────────────────────────────────────────────────────────────

def _categories_kb(categories: list[Category]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for i, cat in enumerate(categories):
        emoji = _cat_emoji(cat.name)
        pair.append(InlineKeyboardButton(
            text=f"{emoji} {cat.name}",
            callback_data=CategoryCB(id=cat.id, page=0).pack(),
        ))
        if len(pair) == 2 or i == len(categories) - 1:
            rows.append(pair)
            pair = []
    rows.append([InlineKeyboardButton(text="◀️ Главное меню", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _products_kb(
    products_page: list[Product],
    cat_id: int,
    page: int,
    total_pages: int,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for product in products_page:
        rows.append([InlineKeyboardButton(
            text=f"{product.name}  —  {product.price:,.0f} ₸",
            callback_data=ProductCB(id=product.id, cat_id=cat_id, page=page).pack(),
        )])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            text="◀️ Назад",
            callback_data=CategoryCB(id=cat_id, page=page - 1).pack(),
        ))
    if total_pages > 1:
        nav.append(InlineKeyboardButton(
            text=f"{page + 1}/{total_pages}",
            callback_data="noop",
        ))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(
            text="Вперёд ▶️",
            callback_data=CategoryCB(id=cat_id, page=page + 1).pack(),
        ))
    if nav:
        rows.append(nav)

    rows.append([
        InlineKeyboardButton(text="◀️ К категориям", callback_data="menu"),
        InlineKeyboardButton(text="🛒 Корзина", callback_data="cart"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _product_card_kb(product: Product, cat_id: int, page: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if product.sizes:
        rows.append([InlineKeyboardButton(
            text="📏 Выбрать размер",
            callback_data=SizeSelectCB(product_id=product.id, cat_id=cat_id, page=page).pack(),
        )])
    else:
        rows.append([InlineKeyboardButton(
            text="➕ В корзину",
            callback_data=AddToCartCB(product_id=product.id, cat_id=cat_id, page=page).pack(),
        )])
    rows.append([
        InlineKeyboardButton(text="◀️ К списку", callback_data=CategoryCB(id=cat_id, page=page).pack()),
        InlineKeyboardButton(text="🛒 Корзина", callback_data="cart"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _size_selection_kb(product: Product, cat_id: int, page: int) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=size,
            callback_data=SizeChosenCB(
                product_id=product.id, size_idx=idx, cat_id=cat_id, page=page,
            ).pack(),
        )]
        for idx, size in enumerate(product.sizes)
    ]
    rows.append([InlineKeyboardButton(
        text="◀️ Назад",
        callback_data=ProductCB(id=product.id, cat_id=cat_id, page=page).pack(),
    )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _product_text(product: Product, chosen_size: Optional[str] = None) -> str:
    parts = [f"<b>{product.name}</b>"]
    if product.description:
        parts.append(f"\n{product.description}")
    price_line = f"\n💰 <b>{product.price:,.0f} ₸</b>"
    if chosen_size:
        price_line += f"  ·  📏 {chosen_size}"
    parts.append(price_line)
    if product.sizes and not chosen_size:
        parts.append(f"📏 Размеры: {' / '.join(product.sizes)}")
    return "\n".join(parts)


async def _safe_edit(msg: Message, text: str, keyboard: InlineKeyboardMarkup) -> None:
    """Edit message text, handling the photo→text transition."""
    if msg.photo:
        await msg.answer(text=text, reply_markup=keyboard)
        await msg.delete()
    else:
        await msg.edit_text(text=text, reply_markup=keyboard)


# ─── Handlers ─────────────────────────────────────────────────────────────────

@router.callback_query(lambda c: c.data == "menu")
async def cb_show_categories(callback: CallbackQuery, session: AsyncSession) -> None:
    categories = await crud.get_all_categories(session)
    if not categories:
        await callback.answer("Категории пока не добавлены", show_alert=True)
        return
    await _safe_edit(
        callback.message,
        text="🍽 <b>Наше меню</b>\n\nВыберите категорию:",
        keyboard=_categories_kb(categories),
    )
    await callback.answer()


@router.callback_query(CategoryCB.filter())
async def cb_show_category(
    callback: CallbackQuery,
    callback_data: CategoryCB,
    session: AsyncSession,
) -> None:
    cat_id = callback_data.id
    page = callback_data.page

    category = await crud.get_category_by_id(session, cat_id)
    if not category:
        await callback.answer("Категория не найдена", show_alert=True)
        return

    products = await crud.get_products_by_category(session, cat_id)
    if not products:
        await callback.answer("В этой категории пока нет товаров", show_alert=True)
        return

    total_pages = max(1, (len(products) + PRODUCTS_PER_PAGE - 1) // PRODUCTS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    products_page = products[page * PRODUCTS_PER_PAGE : (page + 1) * PRODUCTS_PER_PAGE]

    emoji = _cat_emoji(category.name)
    text = (
        f"{emoji} <b>{category.name}</b>\n"
        f"<i>{len(products)} позиций · стр. {page + 1} из {total_pages}</i>\n\n"
        "Выберите блюдо:"
    )
    await _safe_edit(
        callback.message,
        text=text,
        keyboard=_products_kb(products_page, cat_id, page, total_pages),
    )
    await callback.answer()


@router.callback_query(ProductCB.filter())
async def cb_show_product(
    callback: CallbackQuery,
    callback_data: ProductCB,
    session: AsyncSession,
) -> None:
    product = await crud.get_product_by_id(session, callback_data.id)
    if not product:
        await callback.answer("Товар не найден", show_alert=True)
        return

    text = _product_text(product)
    keyboard = _product_card_kb(product, callback_data.cat_id, callback_data.page)

    if product.images:
        photo = product.images[0]
        try:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=keyboard)
            else:
                await callback.message.answer_photo(photo=photo, caption=text, reply_markup=keyboard)
                await callback.message.delete()
        except Exception:
            await _safe_edit(callback.message, text=text, keyboard=keyboard)
    else:
        await _safe_edit(callback.message, text=text, keyboard=keyboard)

    await callback.answer()


@router.callback_query(SizeSelectCB.filter())
async def cb_select_size(
    callback: CallbackQuery,
    callback_data: SizeSelectCB,
    session: AsyncSession,
) -> None:
    product = await crud.get_product_by_id(session, callback_data.product_id)
    if not product or not product.sizes:
        await callback.answer("Размеры для этого товара недоступны", show_alert=True)
        return

    text = f"<b>{product.name}</b>\n\n📏 Выберите размер:"
    keyboard = _size_selection_kb(product, callback_data.cat_id, callback_data.page)

    if callback.message.photo:
        await callback.message.edit_caption(caption=text, reply_markup=keyboard)
    else:
        await callback.message.edit_text(text=text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(SizeChosenCB.filter())
async def cb_size_chosen(
    callback: CallbackQuery,
    callback_data: SizeChosenCB,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    product = await crud.get_product_by_id(session, callback_data.product_id)
    if not product:
        await callback.answer("Товар не найден", show_alert=True)
        return

    sizes = product.sizes or []
    if not (0 <= callback_data.size_idx < len(sizes)):
        await callback.answer("Неверный размер", show_alert=True)
        return
    size = sizes[callback_data.size_idx]

    await add_to_cart(state, product.id, product.name, product.price, size=size)

    text = _product_text(product, chosen_size=size)
    keyboard = _product_card_kb(product, callback_data.cat_id, callback_data.page)

    if callback.message.photo:
        await callback.message.edit_caption(caption=text, reply_markup=keyboard)
    else:
        await callback.message.edit_text(text=text, reply_markup=keyboard)
    await callback.answer(f"✅ {product.name} ({size}) добавлен в корзину!")


@router.callback_query(AddToCartCB.filter())
async def cb_add_to_cart(
    callback: CallbackQuery,
    callback_data: AddToCartCB,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    product = await crud.get_product_by_id(session, callback_data.product_id)
    if not product:
        await callback.answer("Товар не найден", show_alert=True)
        return

    await add_to_cart(state, product.id, product.name, product.price)
    await callback.answer(f"✅ {product.name} добавлен в корзину!")


@router.callback_query(lambda c: c.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()
