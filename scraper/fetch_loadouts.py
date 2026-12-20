from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup

from models import utc_now_iso

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
LOADOUTS_OUTPUT_PATH = ROOT_DIR / "docs" / "loadouts.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

SLOT_TRANSLATIONS = {
    "muzzle": "Дуло",
    "barrel": "Ствол",
    "optic": "Оптика",
    "stock": "Приклад",
    "underbarrel": "Подствол",
    "magazine": "Магазин",
    "rear grip": "Задняя рукоятка",
    "fire mods": "Мод. огня",
    "laser": "Лазер",
    "ammunition": "Боеприпасы",
    "comb": "Гребень",
}

STARTER_LOADOUTS: List[dict] = [
    {
        "id": "xm4_long_range",
        "weapon": "XM4",
        "weapon_class": "AR",
        "tier": "META",
        "role_ru": "Дальняя дистанция",
        "source": "WZStats / Мета",
        "attachments": [
            {"slot": "Оптика", "name": "Willis 3x"},
            {"slot": "Дуло", "name": "Compensator / Suppressor"},
            {"slot": "Ствол", "name": "Reinforced Barrel"},
            {"slot": "Подствол", "name": "Vertical Foregrip"},
            {"slot": "Магазин", "name": "Extended Mag II"},
        ],
    },
    {
        "id": "jackal_pdw_smg",
        "weapon": "Jackal PDW",
        "weapon_class": "SMG",
        "tier": "META",
        "role_ru": "Ближний бой",
        "source": "WZStats / Мета",
        "attachments": [
            {"slot": "Дуло", "name": "Compensator"},
            {"slot": "Ствол", "name": "Long Barrel"},
            {"slot": "Подствол", "name": "Ranger Foregrip"},
            {"slot": "Магазин", "name": "Extended Mag I"},
            {"slot": "Задняя рукоятка", "name": "Ergonomic Grip"},
        ],
    },
    {
        "id": "c9_smg",
        "weapon": "C9",
        "weapon_class": "SMG",
        "tier": "META",
        "role_ru": "Ближний бой / Мобильность",
        "source": "CODMunity / Мета",
        "attachments": [
            {"slot": "Дуло", "name": "Suppressor"},
            {"slot": "Ствол", "name": "Long Barrel"},
            {"slot": "Подствол", "name": "Ranger Foregrip"},
            {"slot": "Магазин", "name": "Extended Mag II"},
            {"slot": "Приклад", "name": "No Stock / Balanced Stock"},
        ],
    },
    {
        "id": "kar98k_sniper",
        "weapon": "Kar98k",
        "weapon_class": "Sniper",
        "tier": "META",
        "role_ru": "Ваншот-снайперка",
        "source": "WZStats / Мета",
        "attachments": [
            {"slot": "Дуло", "name": "Sonic Suppressor L"},
            {"slot": "Ствол", "name": "Prazisionsgewehr 762 Long Barrel"},
            {"slot": "Оптика", "name": "Range Caller V3.4"},
            {"slot": "Приклад", "name": "No Stock"},
            {"slot": "Боеприпасы", "name": "7.92x57mm High Grain"},
        ],
    },
    {
        "id": "gpr91_ar",
        "weapon": "GPR 91",
        "weapon_class": "AR",
        "tier": "A-Tier",
        "role_ru": "Дальняя дистанция / Низкая отдача",
        "source": "TrueGameData",
        "attachments": [
            {"slot": "Оптика", "name": "Jason Armory 2x / Willis 3x"},
            {"slot": "Дуло", "name": "Ported Compensator"},
            {"slot": "Ствол", "name": "Reinforced Barrel"},
            {"slot": "Подствол", "name": "Vertical Foregrip"},
            {"slot": "Магазин", "name": "Extended Mag II"},
        ],
    },
    {
        "id": "xmg_lmg",
        "weapon": "XMG",
        "weapon_class": "LMG",
        "tier": "A-Tier",
        "role_ru": "Удержание позиций / Дальняя",
        "source": "WZStats",
        "attachments": [
            {"slot": "Оптика", "name": "Willis 3x"},
            {"slot": "Дуло", "name": "Compensator"},
            {"slot": "Ствол", "name": "Reinforced Barrel"},
            {"slot": "Подствол", "name": "Vertical Foregrip"},
            {"slot": "Приклад", "name": "Buffer Weight Stock"},
        ],
    },
]


def _translate_slot(raw_slot: str) -> str:
    key = raw_slot.strip().lower()
    return SLOT_TRANSLATIONS.get(key, raw_slot.strip())


def _infer_class(text: str) -> str:
    low = text.lower()
    if any(k in low for k in ("smg", "pdw", "submachine")):
        return "SMG"
    if any(k in low for k in ("sniper", "marksman", "kar98")):
        return "Sniper"
    if any(k in low for k in ("lmg", "light machine")):
        return "LMG"
    return "AR"


def scrape_wzstats_meta(session: Optional[requests.Session] = None) -> List[dict]:
    """Attempt to fetch live Warzone meta builds from wzstats.gg."""
    http = session or requests
    builds: List[dict] = []
    try:
        resp = http.get("https://wzstats.gg/", headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.select("[class*='weapon'], [class*='loadout'], article")
        for card in cards[:25]:
            name_el = card.select_one("h2, h3, h4, [class*='name'], [class*='title']")
            if not name_el:
                continue
            weapon = re.sub(r"\s+", " ", name_el.get_text(" ")).strip()
            if not weapon or len(weapon) > 40:
                continue
            weapon_id = re.sub(r"[^a-z0-9]+", "_", weapon.lower()).strip("_")
            if not weapon_id:
                continue
            atts = []
            for row in card.select("li, [class*='attachment']"):
                txt = re.sub(r"\s+", " ", row.get_text(" ")).strip()
                if ":" in txt:
                    slot, name = txt.split(":", 1)
                    atts.append({"slot": _translate_slot(slot), "name": name.strip()})
            if len(atts) < 3:
                continue
            builds.append(
                {
                    "id": weapon_id,
                    "weapon": weapon,
                    "weapon_class": _infer_class(card.get_text(" ")),
                    "tier": "META",
                    "role_ru": "Актуальная мета Warzone",
                    "source": "wzstats.gg",
                    "attachments": atts[:8],
                }
            )
    except Exception as e:
        logger.debug("wzstats.gg scrape failed: %s", e)
    return builds


def update_loadouts(session: Optional[requests.Session] = None) -> None:
    LOADOUTS_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing: Dict[str, dict] = {}
    if LOADOUTS_OUTPUT_PATH.exists():
        try:
            raw = json.loads(LOADOUTS_OUTPUT_PATH.read_text(encoding="utf-8"))
            for item in raw.get("loadouts") or []:
                if isinstance(item, dict) and item.get("id"):
                    existing[item["id"]] = item
        except Exception:
            pass

    if not existing:
        for item in STARTER_LOADOUTS:
            existing[item["id"]] = item

    scraped = scrape_wzstats_meta(session=session)
    for item in scraped:
        existing[item["id"]] = item

    payload = {
        "updated_at": utc_now_iso(),
        "total": len(existing),
        "loadouts": list(existing.values()),
    }
    LOADOUTS_OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Saved %d weapon loadouts to %s", len(existing), LOADOUTS_OUTPUT_PATH)


if __name__ == "__main__":
    update_loadouts()
