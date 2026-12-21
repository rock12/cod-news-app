from __future__ import annotations

import html
import json
import logging
import os
import re
import time
from typing import Any, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    import requests
except ImportError:  # Local translation can still run through urllib.
    requests = None  # type: ignore

try:
    from deep_translator import GoogleTranslator
except ImportError:  # pragma: no cover
    GoogleTranslator = None  # type: ignore

logger = logging.getLogger(__name__)

_google_translator: Optional[Any] = None
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
GTX_TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"
GTX_CLIENTS5_URL = "https://clients5.google.com/translate_a/t"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"

CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")
LATIN_RE = re.compile(r"[A-Za-z]")


def _has_cyrillic(text: str) -> bool:
    return bool(CYRILLIC_RE.search(text or ""))


def needs_russian(text: str) -> bool:
    """True when the text is still mostly English and should be translated."""
    clean = html.unescape(text or "").strip()
    if not clean:
        return False
    latin = len(LATIN_RE.findall(clean))
    cyr = len(CYRILLIC_RE.findall(clean))
    if latin < 4:
        return False
    # Mixed titles with game names are fine once Russian words are already there.
    return cyr < 4


def _normalize_source(text: str) -> str:
    return html.unescape(text or "").replace("\xa0", " ").strip()


def _http_get_json(url: str, params: dict, timeout: int = 12) -> Any:
    query = urlencode(params)
    full_url = f"{url}?{query}"
    if requests is not None:
        resp = requests.get(url, params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    req = Request(full_url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_google_translator() -> Any:
    global _google_translator
    if GoogleTranslator is None:
        raise RuntimeError("deep_translator is not installed")
    if _google_translator is None:
        _google_translator = GoogleTranslator(source="auto", target="ru")
    return _google_translator


def _looks_translated(original: str, translated: str) -> bool:
    result = (translated or "").strip()
    if not result:
        return False
    if not needs_russian(original):
        return True
    return _has_cyrillic(result) and not needs_russian(result)


def _translate_with_deepseek(title: str, body: str, api_key: str) -> Tuple[str, str]:
    prompt = (
        "Переведи новость по Call of Duty / Warzone на естественный русский язык. "
        "Сохраняй игровые термины понятными (Warzone, Ranked Play, Rebirth Island, "
        "бафф/нерф, патчноут, перк, лоудаут). "
        'Верни строго JSON с двумя полями: {"title_ru": "...", "text_ru": "..."}.\n\n'
        f"Заголовок: {title[:500]}\n"
        f"Текст: {body[:5000]}"
    )
    if requests is None:
        raise RuntimeError("requests is required for DeepSeek translation")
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


def _gtx_translate_chunk(text: str) -> str:
    last_error: Optional[Exception] = None
    for attempt in range(3):
        try:
            data = _http_get_json(
                GTX_TRANSLATE_URL,
                {"client": "gtx", "sl": "auto", "tl": "ru", "dt": "t", "q": text},
                timeout=12,
            )
            if not isinstance(data, list) or not data or not isinstance(data[0], list):
                raise ValueError("Unexpected gtx response")
            translated = "".join(
                part[0] for part in data[0] if isinstance(part, list) and part and part[0]
            ).strip()
            if translated:
                return translated
            raise ValueError("Empty gtx translation")
        except Exception as exc:
            last_error = exc
            time.sleep(0.4 * (attempt + 1))
    raise last_error or ValueError("GTX translation failed")


def _clients5_translate_chunk(text: str) -> str:
    data = _http_get_json(
        GTX_CLIENTS5_URL,
        {"client": "dict-chrome-ex", "sl": "auto", "tl": "ru", "q": text},
        timeout=12,
    )
    if isinstance(data, list) and data:
        first = data[0]
        if isinstance(first, str):
            return first.strip()
        if isinstance(first, list) and first and isinstance(first[0], str):
            return first[0].strip()
    if isinstance(data, str):
        return data.strip()
    raise ValueError("Unexpected clients5 response")


def _mymemory_translate_chunk(text: str) -> str:
    data = _http_get_json(
        MYMEMORY_URL,
        {"q": text[:450], "langpair": "en|ru"},
        timeout=12,
    )
    translated = str(((data or {}).get("responseData") or {}).get("translatedText") or "").strip()
    if not translated or translated.lower() == text.lower():
        raise ValueError("Empty MyMemory translation")
    return html.unescape(translated)


def _split_chunks(text: str, limit: int = 1400) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    current = ""
    for part in re.split(r"(?<=[.!?])\s+", text):
        if len(current) + len(part) + 1 <= limit:
            current = f"{current} {part}".strip()
        else:
            if current:
                chunks.append(current)
            current = part[:limit]
    if current:
        chunks.append(current)
    return chunks or [text[:limit]]


def _translate_chunks(text: str, translate_chunk) -> str:
    parts = [translate_chunk(chunk) for chunk in _split_chunks(text)]
    return " ".join(part for part in parts if part).strip()


def _translate_text(text: str) -> str:
    clean = _normalize_source(text)
    if not clean or not needs_russian(clean):
        return clean

    backends = (
        ("gtx", lambda chunk: _gtx_translate_chunk(chunk)),
        ("clients5", lambda chunk: _clients5_translate_chunk(chunk)),
        ("google", lambda chunk: _get_google_translator().translate(chunk[:4500]) if GoogleTranslator is not None else ""),
        ("mymemory", lambda chunk: _mymemory_translate_chunk(chunk)),
    )
    last_error: Optional[Exception] = None
    for name, backend in backends:
        try:
            translated = _translate_chunks(clean[:4500], backend)
            if _looks_translated(clean, translated):
                return translated
            last_error = ValueError(f"{name} returned untranslated text")
        except Exception as exc:
            last_error = exc
            logger.debug("%s translation failed: %s", name, exc)
    if last_error:
        logger.warning("All translators failed for text starting %r: %s", clean[:60], last_error)
    return clean


def translate_to_russian(title: str, body: str) -> Tuple[str, str]:
    """Translate title and body to Russian using DeepSeek (if key set) or free translators."""
    title = _normalize_source(title)
    body = _normalize_source(body)
    if not title and not body:
        return "", ""
    if not needs_russian(title) and not needs_russian(body):
        return title, body

    deepseek_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if deepseek_key:
        try:
            title_ru, text_ru = _translate_with_deepseek(title, body, deepseek_key)
            if _looks_translated(title, title_ru) and (not needs_russian(body) or _looks_translated(body, text_ru)):
                return title_ru, text_ru
            logger.warning("DeepSeek returned incomplete translation, falling back to free translators")
        except Exception as e:
            logger.warning("DeepSeek translation failed, falling back to free translators: %s", e)

    try:
        title_ru = _translate_text(title) if needs_russian(title) else title
        if body.strip() == title.strip():
            text_ru = title_ru
        else:
            text_ru = _translate_text(body) if needs_russian(body) else body
        return (title_ru or title).strip(), (text_ru or body).strip()
    except Exception as e:
        logger.warning("Translation failed: %s", e)
        return title, body
