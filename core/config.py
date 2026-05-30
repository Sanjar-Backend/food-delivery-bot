from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve .env relative to the project root (two levels up from this file)
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_PATH),
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    # ── Telegram ──────────────────────────────────────────────────────────────
    BOT_TOKEN: str = Field(..., description="Telegram bot token from @BotFather")
    ADMIN_TELEGRAM_ID: int = Field(..., description="Telegram ID of the bot owner/admin")

    # ── AI ────────────────────────────────────────────────────────────────────
    GEMINI_API_KEY: str = Field(..., description="Google Gemini API key")

    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_URL: str = Field(
        default="sqlite+aiosqlite:///food_delivery.db",
        description="SQLAlchemy async database URL",
    )

    # ── Business rules ────────────────────────────────────────────────────────
    MIN_ORDER_AMOUNT: int = Field(
        default=2000,
        description="Minimum order amount in tenge",
    )


settings = Settings()
