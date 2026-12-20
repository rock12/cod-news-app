from __future__ import annotations

import json
import logging
import os
import re
from typing import Optional, Tuple

import requests
from deep_translator import GoogleTranslator

logger = logging.getLogger(__name__)

_google_translator: Optional[GoogleTranslator] = None
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"


def _has_cyrillic(text: str) -> bool:
    return bool(re.search(r"[а-яА-ЯёЁ]", text or ""))


def _get_google_translator() -> GoogleTranslator:
    global _google_translator
    if _google_translator is None:
        _google_translator = GoogleTranslator(source="auto", target="ru")
    return _google_translator


def _translate_with_deepseek(title: str, body: str, api_key: str) -> Tuple[str, str]:
    prompt = (
        "Переведи новость по Call of Duty / Warzone на естественный русский язык. "
        "Сохраняй игровые термины понятными (Warzone, Ranked Play, Rebirth Island, "
        "бафф/нерф, патчноут, перк, лоудаут). "
        'Верни строго JSON с двумя полями: {"title_ru": "...", "text_ru": "..."}.\n\n'
        f"Заголовок: {title[:500]}\n"
        f"Текст: {body[:5000]}"
    )
    resp = requests.post(
        DEEPSEEK_API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "Ты игровой переводчик новостей Call of Duty. Отвечай только валидным JSON."},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        },
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    raw = (data["choices"][0]["message"]["content"] or "").strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            raise ValueError("DeepSeek did not return JSON")
        parsed = json.loads(match.group(0))

    if not isinstance(parsed, dict):
        raise ValueError("DeepSeek JSON is not an object")

    title_ru = str(parsed.get("title_ru") or title).strip()
    text_ru = str(parsed.get("text_ru") or body).strip()
    return title_ru or title, text_ru or body


def _translate_with_google(title: str, body: str) -> Tuple[str, str]:
    translator = _get_google_translator()
    if not title.strip() or _has_cyrillic(title):
        title_ru = title
    else:
        title_ru = translator.translate(title[:450])
    if body.strip() == title.strip():
        text_ru = title_ru
    elif not body.strip() or _has_cyrillic(body):
        text_ru = body
    else:
        text_ru = translator.translate(body[:4500])
    return (title_ru or title).strip(), (text_ru or body).strip()


def translate_to_russian(title: str, body: str) -> Tuple[str, str]:
    """Translate title and body to Russian using DeepSeek (if key set) or free Google Translate."""
    if not title.strip() and not body.strip():
        return "", ""
    if _has_cyrillic(title) and _has_cyrillic(body):
        return title, body

    deepseek_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if deepseek_key:
        try:
            return _translate_with_deepseek(title, body, deepseek_key)
        except Exception as e:
            logger.warning("DeepSeek translation failed, falling back to Google Translate: %s", e)

    try:
        return _translate_with_google(title, body)
    except Exception as e:
        logger.warning("Google Translate failed: %s", e)
        return title, body
