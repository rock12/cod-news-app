from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List

import requests

from fetch_loadouts import update_loadouts
from fetch_sites import fetch_all_sites
from fetch_twitter import fetch_all_twitter
from models import NewsItem, utc_now_iso
from translator import _has_cyrillic, translate_to_russian

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCES_PATH = Path(__file__).resolve().parent / "sources.json"
DOCS_DIR = ROOT_DIR / "docs"
NEWS_OUTPUT_PATH = DOCS_DIR / "news.json"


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

        merged: Dict[str, NewsItem] = dict(existing)
        new_count = 0
        leak_keywords = ("leak", "datamine", "datamined", "rumor", "rumour", "unreleased", "game files", "insider")

        for item in fetched:
            if not item.is_official and not item.is_leak:
                combined = f"{item.original_title} {item.original_text}".lower()
                if any(kw in combined for kw in leak_keywords):
                    item.is_leak = True
            cached = merged.get(item.id)
            if cached and cached.title_ru and _has_cyrillic(cached.title_ru):
                # Keep already translated item
                continue
            title_ru, text_ru = translate_to_russian(item.original_title, item.original_text)
            item.title_ru = title_ru
            item.text_ru = text_ru
            merged[item.id] = item
            new_count += 1

        # Re-translate any cached items that previously failed translation
        for item_id, cached in list(merged.items()):
            if not _has_cyrillic(cached.title_ru or "") or (
                cached.original_text and not _has_cyrillic(cached.text_ru or "")
            ):
                title_ru, text_ru = translate_to_russian(cached.original_title, cached.original_text)
                cached.title_ru = title_ru
                cached.text_ru = text_ru
                new_count += 1

        sorted_items = sorted(
            merged.values(),
            key=lambda x: x.published_at or x.fetched_at,
            reverse=True,
        )
        max_items = int(config.get("max_items", 120))
        final_items = sorted_items[:max_items]

        payload = {
            "updated_at": utc_now_iso(),
            "total": len(final_items),
            "items": [item.to_dict() for item in final_items],
        }

        NEWS_OUTPUT_PATH.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("Saved %d items (%d newly translated) to %s", len(final_items), new_count, NEWS_OUTPUT_PATH)
        update_loadouts(session=session)


if __name__ == "__main__":
    main()
