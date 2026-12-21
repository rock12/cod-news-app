from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List

import requests

from fetch_loadouts import update_loadouts
from fetch_sites import fetch_all_sites
from fetch_twitter import fetch_all_twitter
from filter_mw4 import filter_mw4_items, is_mw4_news
from models import NewsItem, utc_now_iso
from translator import needs_russian, translate_to_russian

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCES_PATH = Path(__file__).resolve().parent / "sources.json"
DOCS_DIR = ROOT_DIR / "docs"
NEWS_OUTPUT_PATH = DOCS_DIR / "news.json"

LEAK_KEYWORDS = (
    "leak",
    "leaked",
    "datamine",
    "datamined",
    "rumor",
    "rumour",
    "rumored",
    "rumoured",
    "unreleased",
    "game files",
    "insider",
    "reportedly",
    "according to files",
    "слив",
    "слух",
    "датамайн",
    "инсайдер",
)


def load_existing_items(path: Path) -> Dict[str, NewsItem]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = (data.get("items") or []) if isinstance(data, dict) else (data or [])
        return {item["id"]: NewsItem.from_dict(item) for item in items if isinstance(item, dict) and item.get("id")}
    except Exception as e:
        logger.warning("Could not load existing cache %s: %s", path, e)
        return {}


def mark_leak_item(item: NewsItem) -> NewsItem:
    if item.is_official:
        item.is_leak = False
        return item
    if item.is_leak:
        return item
    combined = f"{item.original_title} {item.original_text} {item.url} {item.source_name}".lower()
    if any(kw in combined for kw in LEAK_KEYWORDS):
        item.is_leak = True
    return item


def item_needs_translation(item: NewsItem) -> bool:
    return needs_russian(item.title_ru or item.original_title) or needs_russian(
        item.text_ru or item.original_text
    )


def apply_translation(item: NewsItem) -> NewsItem:
    title_ru, text_ru = translate_to_russian(item.original_title, item.original_text)
    item.title_ru = title_ru
    item.text_ru = text_ru
    return item


def main() -> None:
    config = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    existing = load_existing_items(NEWS_OUTPUT_PATH)
    logger.info("Loaded %d cached news items", len(existing))

    fetched: List[NewsItem] = []
    with requests.Session() as session:
        fetched.extend(fetch_all_sites(config, session=session))
        fetched.extend(fetch_all_twitter(config, session=session))
        logger.info("Fetched %d raw items total", len(fetched))

        for item in fetched:
            mark_leak_item(item)

        fetched = filter_mw4_items(fetched)
        logger.info("Kept %d Modern Warfare 4 items after filtering", len(fetched))

        merged: Dict[str, NewsItem] = {}
        for item_id, item in existing.items():
            mark_leak_item(item)
            if is_mw4_news(item):
                merged[item_id] = item
        logger.info("Kept %d cached Modern Warfare 4 items", len(merged))
        new_count = 0

        for item in fetched:
            cached = merged.get(item.id)
            if cached:
                cached.is_leak = cached.is_leak or item.is_leak
                cached.is_official = item.is_official
                if item.image_url and not cached.image_url:
                    cached.image_url = item.image_url
                if item.original_text and len(item.original_text) > len(cached.original_text or ""):
                    cached.original_text = item.original_text
                    cached.original_title = item.original_title or cached.original_title
                if not item_needs_translation(cached):
                    continue
                apply_translation(cached)
                new_count += 1
                continue
            apply_translation(item)
            merged[item.id] = item
            new_count += 1

        # Re-translate any cached items that previously failed translation
        for item_id, cached in list(merged.items()):
            mark_leak_item(cached)
            if item_needs_translation(cached):
                apply_translation(cached)
                new_count += 1

        sorted_items = sorted(
            filter_mw4_items(merged.values()),
            key=lambda x: x.published_at or x.fetched_at,
            reverse=True,
        )
        max_items = int(config.get("max_items", 120))
        leak_items = [item for item in sorted_items if item.is_leak]
        other_items = [item for item in sorted_items if not item.is_leak]
        reserved_leaks = leak_items[: min(len(leak_items), max(24, max_items // 4))]
        remaining_slots = max(0, max_items - len(reserved_leaks))
        final_items = sorted(
            reserved_leaks + other_items[:remaining_slots],
            key=lambda x: x.published_at or x.fetched_at,
            reverse=True,
        )[:max_items]

        payload = {
            "updated_at": utc_now_iso(),
            "total": len(final_items),
            "items": [item.to_dict() for item in final_items],
        }

        NEWS_OUTPUT_PATH.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info(
            "Saved %d items (%d leaks, %d newly translated) to %s",
            len(final_items),
            sum(1 for item in final_items if item.is_leak),
            new_count,
            NEWS_OUTPUT_PATH,
        )
        update_loadouts(session=session)


if __name__ == "__main__":
    main()
