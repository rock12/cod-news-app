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
    "grip": "Рукоятка",
    "fire mods": "Мод. огня",
    "laser": "Лазер",
    "ammunition": "Боеприпасы",
    "ammo": "Боеприпасы",
    "comb": "Гребень",
    "perk": "Перк",
}

# Актуальный резервный набор на случай, если сайты временно недоступны
FALLBACK_LOADOUTS: List[dict] = [
    {
        "id": "warzone_2026_ar_meta",
        "weapon": "Мета Штурмовая (Warzone 2026)",
        "weapon_class": "AR",
        "tier": "META",
        "role_ru": "Дальняя дистанция / MW4 · Warzone",
        "source": "Warzone Meta",
        "attachments": [
            {"slot": "Оптика", "name": "2.5x / 3x Оптический прицел"},
            {"slot": "Дуло", "name": "Компенсатор / Глушитель"},
            {"slot": "Ствол", "name": "Удлиненный тяжелый ствол"},
            {"slot": "Подствол", "name": "Вертикальная рукоятка"},
            {"slot": "Магазин", "name": "Увеличенный магазин (45–60 патр.)"},
        ],
    },
    {
        "id": "warzone_2026_smg_meta",
        "weapon": "Мета ПП (Warzone 2026)",
        "weapon_class": "SMG",
        "tier": "META",
        "role_ru": "Ближний бой / Мобильность",
        "source": "Warzone Meta",
        "attachments": [
            {"slot": "Дуло", "name": "Компенсатор"},
            {"slot": "Ствол", "name": "Удлиненный ствол"},
            {"slot": "Подствол", "name": "Рукоятка контроля отдачи"},
            {"slot": "Магазин", "name": "Увеличенный магазин"},
            {"slot": "Приклад", "name": "Облегченный приклад / Без приклада"},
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
    """Fetch live Warzone meta builds from wzstats.gg and warzoneloadout.games."""
    http = session or requests
    builds: List[dict] = []

    # 1. Try warzoneloadout.games (server-rendered HTML)
    try:
        resp = http.get("https://warzoneloadout.games/", headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for card in soup.select("article, .loadout-card, .weapon-card, [class*='loadout']")[:30]:
                name_el = card.select_one("h2, h3, h4, .weapon-name, [class*='title']")
                if not name_el:
                    continue
                weapon = re.sub(r"\s+", " ", name_el.get_text(" ")).strip()
                if not weapon or len(weapon) > 45:
                    continue
                weapon_id = re.sub(r"[^a-z0-9]+", "_", weapon.lower()).strip("_")
                if not weapon_id:
                    continue
                atts = []
                for row in card.select("li, tr, [class*='attachment']"):
                    txt = re.sub(r"\s+", " ", row.get_text(" ")).strip()
                    if ":" in txt:
                        slot, name = txt.split(":", 1)
                        if slot.strip() and name.strip():
                            atts.append({"slot": _translate_slot(slot), "name": name.strip()})
                if len(atts) < 3:
                    continue
                builds.append(
                    {
                        "id": weapon_id,
                        "weapon": weapon,
                        "weapon_class": _infer_class(card.get_text(" ")),
                        "tier": "META",
                        "role_ru": "Актуальная мета Warzone (2026)",
                        "source": "warzoneloadout.games",
                        "attachments": atts[:8],
                    }
                )
    except Exception as e:
        logger.debug("warzoneloadout.games scrape failed: %s", e)

    if builds:
        return builds

    # 2. Fallback: wzstats.gg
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
                    "role_ru": "Актуальная мета Warzone (2026)",
                    "source": "wzstats.gg",
                    "attachments": atts[:8],
                }
            )
    except Exception as e:
        logger.debug("wzstats.gg scrape failed: %s", e)
    return builds


def update_loadouts(session: Optional[requests.Session] = None) -> None:
    LOADOUTS_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    scraped = scrape_wzstats_meta(session=session)
    final_map: Dict[str, dict] = {}

    if scraped:
        for item in scraped:
            final_map[item["id"]] = item
    elif LOADOUTS_OUTPUT_PATH.exists():
        try:
            raw = json.loads(LOADOUTS_OUTPUT_PATH.read_text(encoding="utf-8"))
            for item in raw.get("loadouts", []):
                if item.get("id") not in ("xm4_long_range", "jackal_pdw_smg", "c9_smg", "kar98k_sniper", "gpr91_ar", "xmg_lmg"):
                    final_map[item["id"]] = item
        except Exception:
            pass

    if not final_map:
        for item in FALLBACK_LOADOUTS:
            final_map[item["id"]] = item

    payload = {
        "updated_at": utc_now_iso(),
        "total": len(final_map),
        "loadouts": list(final_map.values()),
    }
    LOADOUTS_OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Saved %d weapon loadouts to %s", len(final_map), LOADOUTS_OUTPUT_PATH)


if __name__ == "__main__":
    update_loadouts()
