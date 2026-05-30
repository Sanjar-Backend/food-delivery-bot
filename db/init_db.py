"""
Run directly to create the database and populate it with sample data:
    python -m db.init_db
"""
import asyncio

from .database import AsyncSessionLocal, engine
from .models import Base, DiscountType
from . import crud


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("[init_db] All tables created.")


async def populate_sample_data() -> None:
    async with AsyncSessionLocal() as session:
        existing = await crud.get_all_categories(session, active_only=False)
        if existing:
            print("[init_db] Sample data already present — skipping.")
            return

        # ── Categories ────────────────────────────────────────────────────────
        pizza = await crud.create_category(
            session,
            name="Пицца",
            description="Свежая пицца, приготовленная в дровяной печи",
            image_url="https://example.com/images/categories/pizza.jpg",
        )
        burgers = await crud.create_category(
            session,
            name="Бургеры",
            description="Сочные бургеры из свежей говядины",
            image_url="https://example.com/images/categories/burgers.jpg",
        )
        drinks = await crud.create_category(
            session,
            name="Напитки",
            description="Холодные и горячие напитки",
            image_url="https://example.com/images/categories/drinks.jpg",
        )

        print(f"[init_db] Created categories: {pizza.name}, {burgers.name}, {drinks.name}")

        # ── Products ──────────────────────────────────────────────────────────
        margherita = await crud.create_product(
            session,
            name="Маргарита",
            description="Томатный соус, моцарелла фиор ди латте, свежий базилик, оливковое масло",
            price=2_500.0,
            category_id=pizza.id,
            images=["https://example.com/images/products/margherita.jpg"],
            sizes=["Маленькая 25 см", "Средняя 30 см", "Большая 35 см"],
        )
        pepperoni = await crud.create_product(
            session,
            name="Пепперони",
            description="Томатный соус, моцарелла, острая пепперони, орегано",
            price=3_500.0,
            category_id=pizza.id,
            images=["https://example.com/images/products/pepperoni.jpg"],
            sizes=["Маленькая 25 см", "Средняя 30 см", "Большая 35 см"],
        )
        classic_burger = await crud.create_product(
            session,
            name="Классический бургер",
            description="Говяжья котлета 150г, салат айсберг, томат, огурец, лук, фирменный соус",
            price=2_000.0,
            category_id=burgers.id,
            images=["https://example.com/images/products/classic_burger.jpg"],
            sizes=["Одинарный", "Двойной"],
        )
        cheeseburger = await crud.create_product(
            session,
            name="Чизбургер",
            description="Говяжья котлета 150г, чеддер, салат, томат, маринованный огурец, горчица",
            price=2_500.0,
            category_id=burgers.id,
            images=["https://example.com/images/products/cheeseburger.jpg"],
            sizes=["Одинарный", "Двойной"],
        )
        cola = await crud.create_product(
            session,
            name="Кока-Кола",
            description="Газированный напиток Coca-Cola",
            price=500.0,
            category_id=drinks.id,
            images=["https://example.com/images/products/coca_cola.jpg"],
            sizes=["0.33 л", "0.5 л", "1 л"],
        )

        print(
            f"[init_db] Created products: "
            f"{margherita.name}, {pepperoni.name}, {classic_burger.name}, "
            f"{cheeseburger.name}, {cola.name}"
        )

        # ── Promo code ────────────────────────────────────────────────────────
        promo = await crud.create_promo_code(
            session,
            code="SALE10",
            discount_type=DiscountType.percent,
            discount_value=10.0,
            min_order=5_000.0,
            max_uses=100,
            is_active=True,
        )

        print(
            f"[init_db] Created promo: {promo.code} — "
            f"{promo.discount_value:.0f}% скидка при заказе от {promo.min_order:,.0f}₸"
        )
        print("[init_db] Sample data populated successfully.")


async def main() -> None:
    await init_db()
    await populate_sample_data()


if __name__ == "__main__":
    asyncio.run(main())
