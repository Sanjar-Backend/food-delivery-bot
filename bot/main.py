import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import TelegramObject

from core.config import settings
from db.database import AsyncSessionLocal
from db.init_db import init_db

from bot.handlers.admin import router as admin_router
from bot.handlers.ai_assistant import router as ai_router
from bot.handlers.broadcast import router as broadcast_router
from bot.handlers.cart import router as cart_router
from bot.handlers.checkout import router as checkout_router
from bot.handlers.contact import router as contact_router
from bot.handlers.menu import router as menu_router
from bot.handlers.orders import router as orders_router
from bot.handlers.reviews import router as reviews_router
from bot.handlers.start import router as start_router

logger = logging.getLogger(__name__)


# ─── Database middleware ───────────────────────────────────────────────────────

class DatabaseMiddleware(BaseMiddleware):
    """Opens an AsyncSession for every incoming update and injects it as `session`."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        async with AsyncSessionLocal() as session:
            data["session"] = session
            return await handler(event, data)


# ─── Bot factory ──────────────────────────────────────────────────────────────

def create_bot() -> Bot:
    return Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())

    # Middleware runs for every update type
    dp.update.middleware(DatabaseMiddleware())

    # ── Routers (order matters — more specific first) ─────────────────────────
    dp.include_router(admin_router)      # FSM-based; order-ID input handler
    dp.include_router(broadcast_router)  # FSM-based; broadcast message handler
    dp.include_router(checkout_router)   # FSM-based; must come before cart
    dp.include_router(ai_router)         # FSM-based; message handler for AI questions
    dp.include_router(contact_router)    # FSM-based; message handler for manager messages
    dp.include_router(reviews_router)    # FSM-based; message handler for review text
    dp.include_router(orders_router)
    dp.include_router(menu_router)
    dp.include_router(cart_router)
    dp.include_router(start_router)

    return dp


# ─── Entry point ──────────────────────────────────────────────────────────────

async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  [%(levelname)-8s]  %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # Silence noisy third-party loggers
    logging.getLogger("aiosqlite").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

    # Ensure all tables exist before accepting updates
    await init_db()

    bot = create_bot()
    dp = create_dispatcher()

    bot_info = await bot.get_me()
    logger.info("Bot started: @%s (id=%d)", bot_info.username, bot_info.id)
    logger.info("Admin Telegram ID: %d", settings.ADMIN_TELEGRAM_ID)
    logger.info("Min order amount: %d ₸", settings.MIN_ORDER_AMOUNT)

    try:
        # Drop pending updates accumulated while the bot was offline
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
        )
    finally:
        await bot.session.close()
        logger.info("Bot stopped.")


if __name__ == "__main__":
    asyncio.run(main())
