from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Iterable, Optional

from models import NewsItem

# Modern Warfare 4 launched with Warzone Season 1 on 6 Nov 2026.
MW4_ERA_START = datetime(2026, 11, 1, tzinfo=timezone.utc)

MW4_PATTERNS = (
    re.compile(r"modern\s*warfare\s*(?:4|iv)\b", re.I),
    re.compile(r"modernwarfare\s*(?:4|iv)\b", re.I),
    re.compile(r"#?mw(?:4|iv)\b", re.I),
    re.compile(r"\bhajin\b", re.I),
    re.compile(r"\bzodiac\b", re.I),
)

CURRENT_WARZONE_PATTERNS = (
    re.compile(r"\bwarzone\b", re.I),
    re.compile(r"\bdmz\b", re.I),
    re.compile(r"\brebirth island\b", re.I),
)

MW4_ERA_CONTEXT_PATTERNS = (
    re.compile(r"ranked play", re.I),
    re.compile(r"\btop 250\b", re.I),
    re.compile(r"infinity ward", re.I),
    re.compile(r"modern warfare continues", re.I),
    re.compile(r"campaign'?s next chapter", re.I),
)

COD_LEAK_CONTEXT_PATTERNS = (
    re.compile(r"modern warfare", re.I),
    re.compile(r"#?mw(?:4|iv)\b", re.I),
    re.compile(r"\bwarzone\b", re.I),
    re.compile(r"\bdmz\b", re.I),
    re.compile(r"\bhajin\b", re.I),
    re.compile(r"\bzodiac\b", re.I),
    re.compile(r"infinity ward", re.I),
    re.compile(r"raven software", re.I),
    re.compile(r"battle pass", re.I),
    re.compile(r"\bseason\s*\d+\b", re.I),
    re.compile(r"\boperator\b", re.I),
    re.compile(r"\bdatamine", re.I),
    re.compile(r"слив", re.I),
)

OFFTOPIC_PATTERNS = (
    re.compile(r"\bveterans?\b", re.I),
    re.compile(r"\bcdl\b", re.I),
    re.compile(r"kickoff classic", re.I),
    re.compile(r"call of duty league", re.I),
)

EXCLUDE_PATTERNS = (
    re.compile(r"black\s*ops", re.I),
    re.compile(r"\bbo(?:6|7|2|3|4)\b", re.I),
    re.compile(r"#blackops", re.I),
    re.compile(r"call of duty:?\s*mobile", re.I),
    re.compile(r"\bcod\s*mobile\b", re.I),
    re.compile(r"#codmobile\b", re.I),
    re.compile(r"\bcodm\b", re.I),
    re.compile(r"modern\s*warfare\s*(?:2|3|ii|iii)\b", re.I),
    re.compile(r"#?mw(?:2|3|ii|iii)\b", re.I),
    re.compile(r"\bwarzone\s+season\s+0?[2-6]\b", re.I),
    re.compile(r"fortnite", re.I),
    re.compile(r"marvel rivals", re.I),
    re.compile(r"\bvalorant\b", re.I),
    re.compile(r"\bcs2\b", re.I),
    re.compile(r"nitro-?fueled", re.I),
    re.compile(r"crash (?:bandicoot|team racing)", re.I),
    re.compile(r"\bctr\b", re.I),
    re.compile(r"call of duty:?\s*wwii", re.I),
    re.compile(r"#codwwii\b", re.I),
    re.compile(r"\bvanguard\b", re.I),
    re.compile(r"cold war", re.I),
    re.compile(r"advanced warfare", re.I),
)

EXCLUDE_URL_MARKERS = (
    "/blog/mobile",
    "call-of-duty-mobile",
    "cod-mobile",
    "black-ops",
    "bo6-",
    "bo7-",
    "-bo6-",
    "-bo7-",
    "modern-warfare-2",
    "modern-warfare-3",
    "modern-warfare-ii",
    "modern-warfare-iii",
    "warzone-season-02",
    "warzone-season-03",
    "warzone-season-04",
    "warzone-season-05",
    "warzone-season-06",
)

JUNK_TITLES = {
    "canada français",
    "english canada",
    "united kingdom",
    "call of duty mobile",
    "cod: warzone",
    "modern warfare iii",
    "modern warfare 4",
    "zombies",
}


def _combined_text(item: NewsItem) -> str:
    return " ".join(
        part
        for part in (
            item.original_title,
            item.original_text,
            item.title_ru,
            item.text_ru,
            item.url,
            item.source_name,
        )
        if part
    )


def _matches_any(text: str, patterns: Iterable[re.Pattern[str]]) -> bool:
    return any(pattern.search(text) for pattern in patterns)


def _parse_published_at(raw: str) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def is_mw4_news(item: NewsItem) -> bool:
    title = (item.original_title or "").strip()
    if title.lower() in JUNK_TITLES:
        return False
    body = (item.original_text or title).strip()
    if item.source_type == "twitter" and len(title) < 12 and not _matches_any(f"{title} {body}", MW4_PATTERNS):
        return False

    url = (item.url or "").lower()
    if any(marker in url for marker in EXCLUDE_URL_MARKERS):
        return False

    text = _combined_text(item)
    if _matches_any(text, MW4_PATTERNS):
        return True

    published = _parse_published_at(item.published_at)
    in_mw4_era = published is not None and published >= MW4_ERA_START
    other_game = _matches_any(text, EXCLUDE_PATTERNS)

    if item.is_leak and in_mw4_era and not other_game and _matches_any(text, COD_LEAK_CONTEXT_PATTERNS):
        return True

    if other_game or _matches_any(text, OFFTOPIC_PATTERNS):
        return False

    if in_mw4_era and _matches_any(text, CURRENT_WARZONE_PATTERNS):
        return True
    if in_mw4_era and _matches_any(text, MW4_ERA_CONTEXT_PATTERNS):
        return True

    source = (item.source_name or "").lower()
    if in_mw4_era and "infinity ward" in source:
        return True

    return False


def filter_mw4_items(items: Iterable[NewsItem]) -> list[NewsItem]:
    return [item for item in items if is_mw4_news(item)]
