import logging
from typing import Optional

import google.generativeai as genai

from core.config import settings

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are a helpful assistant for food delivery service 'Вкусная Доставка'. "
    "Help customers with questions about menu, delivery, allergies, ingredients. "
    "Answer in Russian. Be friendly and concise."
)

_model: Optional[genai.GenerativeModel] = None


def _get_model() -> genai.GenerativeModel:
    global _model
    if _model is None:
        genai.configure(api_key=settings.GEMINI_API_KEY)
        _model = genai.GenerativeModel(
            model_name="gemini-1.5-flash",
            system_instruction=_SYSTEM_PROMPT,
        )
    return _model


async def ask_gemini(question: str) -> str:
    """Send a question to Gemini and return the text response."""
    try:
        model = _get_model()
        response = await model.generate_content_async(question)
        return response.text.strip()
    except Exception as exc:
        logger.error("Gemini API error: %s", exc)
        low = str(exc).lower()
        if any(k in low for k in ("quota", "rate", "429", "resource exhausted")):
            return "⚠️ Превышен лимит запросов к AI. Попробуйте чуть позже."
        if any(k in low for k in ("api key", "permission", "401", "403")):
            return "⚠️ Ошибка авторизации AI. Обратитесь к администратору."
        if any(k in low for k in ("block", "safety", "harm")):
            return "⚠️ Вопрос не прошёл проверку безопасности. Попробуйте переформулировать."
        return "⚠️ Не удалось получить ответ от AI. Попробуйте ещё раз."
