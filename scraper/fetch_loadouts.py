from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional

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

ALLOWED_TIERS = ("META", "A", "B")
TIER_ORDER = {"META": 0, "A": 1, "B": 2}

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
    "bolt": "Затвор",
    "perk": "Перк",
}

ATTACHMENT_PHRASES = (
    (re.compile(r"\b(\d+)\s*Round Drum Mag\b", re.I), r"Барабанный магазин на \1"),
    (re.compile(r"\b(\d+)\s*Round Drum\b", re.I), r"Барабан на \1"),
    (re.compile(r"\b(\d+)\s*Round Mag(?:azine)?\b", re.I), r"Магазин на \1"),
    (re.compile(r"\bHigh Velocity\b", re.I), "высокоскоростные"),
    (re.compile(r"\bSlug Rounds\b", re.I), "пулевые патроны"),
    (re.compile(r"\bNo Stock\b", re.I), "Без приклада"),
    (re.compile(r"\bBarrel\b", re.I), "ствол"),
    (re.compile(r"\bStockpad\b", re.I), "затыльник"),
    (re.compile(r"\bStock\b", re.I), "приклад"),
    (re.compile(r"\bSuppressor\b", re.I), "глушитель"),
    (re.compile(r"\bLaser\b", re.I), "лазер"),
    (re.compile(r"\bGrip\b", re.I), "рукоятка"),
)


def translate_attachment_name(name: str) -> str:
    text = (name or "").strip()
    if not text:
        return text
    for pattern, repl in ATTACHMENT_PHRASES:
        text = pattern.sub(repl, text)
    return text


def translate_attachments(attachments: List[dict]) -> List[dict]:
    translated = []
    for att in attachments:
        translated.append(
            {
                "slot": att.get("slot") or "",
                "name": translate_attachment_name(str(att.get("name") or "")),
            }
        )
    return translated


SLOT_LABELS = {
    "optic": "Оптика",
    "muzzle": "Дуло",
    "barrel": "Ствол",
    "underbarrel": "Подствол",
    "magazine": "Магазин",
    "stock": "Приклад",
    "rear grip": "Задняя рукоятка",
    "laser": "Лазер",
    "ammunition": "Боеприпасы",
    "ammo": "Боеприпасы",
    "bolt": "Затвор",
    "comb": "Гребень",
}

# Только оружие Modern Warfare 4, которое сейчас стоит в Warzone.
# Тиры — актуальная Warzone-мета Season 1 Reloaded; B закрывает стволы MW4,
# которые после патча 2 декабря уже не в мете, но ещё играбельны.
MW4_WARZONE_LOADOUTS: List[dict] = [
    {
        "id": "axion",
        "weapon": "Axion",
        "weapon_class": "AR",
        "tier": "META",
        "role_ru": "Дальняя дистанция",
        "slug": "axion-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "FSS IS300"},
            {"slot": "Ствол", "name": "Cronen DC-Forge 40"},
            {"slot": "Магазин", "name": "100 Round Drum"},
            {"slot": "Приклад", "name": "TA Harrow Stock"},
        ],
    },
    {
        "id": "han_86",
        "weapon": "Han 86",
        "weapon_class": "AR",
        "tier": "META",
        "role_ru": "Дальняя дистанция",
        "slug": "han-86-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "FSS IS300"},
            {"slot": "Ствол", "name": "Hanbit Lightning-7 465mm"},
            {"slot": "Магазин", "name": "60 Round Drum"},
            {"slot": "Боеприпасы", "name": "5.56 NATO High Velocity"},
        ],
    },
    {
        "id": "csg_35",
        "weapon": "CSG-35",
        "weapon_class": "SMG",
        "tier": "META",
        "role_ru": "Ближний бой",
        "slug": "csg-35-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "EXP Forage-HVY"},
            {"slot": "Магазин", "name": "40 Round Mag"},
            {"slot": "Задняя рукоятка", "name": "Matuzek Fire-Pro"},
            {"slot": "Приклад", "name": "XRK Slight Stock"},
            {"slot": "Лазер", "name": "SA Laz-500"},
        ],
    },
    {
        "id": "ppsh_41",
        "weapon": "PPSh-41",
        "weapon_class": "SMG",
        "tier": "META",
        "role_ru": "Ближний бой",
        "slug": "ppsh-41-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "SZ Prima-4 Dot"},
            {"slot": "Ствол", "name": "Hanbit Chimmuk-Intr"},
            {"slot": "Подствол", "name": "FSS Tac90 Grip"},
            {"slot": "Приклад", "name": "MT-L5 Jinhwa"},
            {"slot": "Лазер", "name": "Schlager VISIV-5"},
        ],
    },
    {
        "id": "mosin_nagant",
        "weapon": "Mosin-Nagant",
        "weapon_class": "Sniper",
        "tier": "META",
        "role_ru": "Снайпер / марксман",
        "slug": "mosin-nagant-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Schlager 7X"},
            {"slot": "Дуло", "name": "FTAC Silent Recon"},
            {"slot": "Ствол", "name": "Mosin K025 Barrel"},
            {"slot": "Лазер", "name": "XRK Clutch-LS"},
            {"slot": "Боеприпасы", "name": "7.62x54mmR High Velocity"},
        ],
    },
    {
        "id": "kg7_vulcan",
        "weapon": "KG-7 Vulcan",
        "weapon_class": "Sniper",
        "tier": "META",
        "role_ru": "Снайпер",
        "slug": "kg-7-vulcan-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "Gauge-12 Mono"},
            {"slot": "Ствол", "name": 'Haebang RMT762 29"'},
            {"slot": "Приклад", "name": "Bruen KG-7 Mk.IV"},
            {"slot": "Лазер", "name": "XRK Clutch-LS"},
            {"slot": "Боеприпасы", "name": "7.62x54mmR High Velocity"},
        ],
    },
    {
        "id": "cronen_osprey",
        "weapon": "Cronen Osprey",
        "weapon_class": "AR",
        "tier": "A",
        "role_ru": "Дальняя дистанция",
        "slug": "cronen-osprey-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "FSS IS300"},
            {"slot": "Ствол", "name": 'IO-556 Tac 18"'},
            {"slot": "Магазин", "name": "60 Round Mag"},
            {"slot": "Приклад", "name": "FT Stalwart MK2"},
        ],
    },
    {
        "id": "m4",
        "weapon": "M4",
        "weapon_class": "AR",
        "tier": "A",
        "role_ru": "Дальняя дистанция",
        "slug": "m4-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "FSS IS300"},
            {"slot": "Ствол", "name": '16" Highmark Barrel'},
            {"slot": "Магазин", "name": "60 Round Drum"},
            {"slot": "Приклад", "name": "Demo HVR2 Stock"},
        ],
    },
    {
        "id": "kastov_762",
        "weapon": "Kastov 762",
        "weapon_class": "AR",
        "tier": "A",
        "role_ru": "Дальняя дистанция",
        "slug": "kastov-762-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "Gauge-12 Mono"},
            {"slot": "Ствол", "name": "Haebang MT-414mm"},
            {"slot": "Магазин", "name": "45 Round Mag 7.62"},
            {"slot": "Приклад", "name": "Hanbit Blitz V.9"},
        ],
    },
    {
        "id": "patriot_xmr",
        "weapon": "Patriot XMR",
        "weapon_class": "AR",
        "tier": "A",
        "role_ru": "Дальняя дистанция",
        "slug": "patriot-xmr-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "EXP Undertow Gen. 2"},
            {"slot": "Ствол", "name": 'SO 898F 19"'},
            {"slot": "Магазин", "name": "50 Round Drum Mag"},
            {"slot": "Приклад", "name": "Hanbit B56T-L9"},
        ],
    },
    {
        "id": "hyeon_burst",
        "weapon": "Hyeon Burst",
        "weapon_class": "AR",
        "tier": "A",
        "role_ru": "Дальняя дистанция",
        "slug": "hyeon-burst-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "FSS IS300"},
            {"slot": "Ствол", "name": "Mugi Seungri-OP 609mm"},
            {"slot": "Магазин", "name": "60 Round Drum Mag"},
            {"slot": "Приклад", "name": "HVY-80 Stockpad"},
        ],
    },
    {
        "id": "oden",
        "weapon": "Oden",
        "weapon_class": "AR",
        "tier": "A",
        "role_ru": "Дальняя дистанция",
        "slug": "oden-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "SZ Lonewolf Holo"},
            {"slot": "Дуло", "name": "TV Multical-77"},
            {"slot": "Ствол", "name": "Rockfall-900 Barrel"},
            {"slot": "Магазин", "name": "30 Round Mag"},
            {"slot": "Боеприпасы", "name": "12.7x55mm High Velocity"},
        ],
    },
    {
        "id": "iso_nightshade",
        "weapon": "ISO Nightshade",
        "weapon_class": "SMG",
        "tier": "A",
        "role_ru": "Ближний бой",
        "slug": "iso-nightshade-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "XRK Herder 40"},
            {"slot": "Ствол", "name": 'RT Outride-X 8"'},
            {"slot": "Подствол", "name": "FSS Tac90 Grip"},
            {"slot": "Магазин", "name": "50 Round Drum Mag"},
            {"slot": "Лазер", "name": "Schlager VISIV-5"},
        ],
    },
    {
        "id": "vel_46",
        "weapon": "VEL 46",
        "weapon_class": "SMG",
        "tier": "A",
        "role_ru": "Ближний бой",
        "slug": "vel-46-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "TA Lightning R3M"},
            {"slot": "Подствол", "name": "FSS Tac90 Grip"},
            {"slot": "Магазин", "name": "60 Round Drum"},
            {"slot": "Приклад", "name": "EXP U-Turn Stock"},
            {"slot": "Лазер", "name": "XRK Clutch-LS"},
        ],
    },
    {
        "id": "wz55_striga",
        "weapon": "WZ.55 Striga",
        "weapon_class": "SMG",
        "tier": "A",
        "role_ru": "Ближний бой",
        "slug": "wz55-striga-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "RX-5 Overstrike"},
            {"slot": "Ствол", "name": "GW Sender 500"},
            {"slot": "Магазин", "name": "50 Round Drum Mag"},
            {"slot": "Приклад", "name": "EXP Narrow-Lite"},
            {"slot": "Лазер", "name": "Schlager VISIV-5"},
        ],
    },
    {
        "id": "jak_12",
        "weapon": "JAK 12",
        "weapon_class": "Shotgun",
        "tier": "A",
        "role_ru": "Ближний бой",
        "slug": "jak-12-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "FTAC LTS-707"},
            {"slot": "Ствол", "name": "XRK Rev-1200"},
            {"slot": "Подствол", "name": "Mire-50 Tac Grip"},
            {"slot": "Магазин", "name": "30 Round Drum"},
            {"slot": "Лазер", "name": "QFL-S4.5"},
        ],
    },
    {
        "id": "rezi_12",
        "weapon": "Rezi 12",
        "weapon_class": "Shotgun",
        "tier": "A",
        "role_ru": "Ближний бой",
        "slug": "rezi-12-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "Haebang Bulsae-10"},
            {"slot": "Ствол", "name": "Haebang 635R-7"},
            {"slot": "Приклад", "name": "No Stock"},
            {"slot": "Лазер", "name": "Pulse-MW Laser"},
            {"slot": "Боеприпасы", "name": "12G Slug Rounds"},
        ],
    },
    {
        "id": "astaroth_57",
        "weapon": "Astaroth .57",
        "weapon_class": "Sniper",
        "tier": "A",
        "role_ru": "Снайпер",
        "slug": "astaroth-57-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "Usenko 900 BL-X"},
            {"slot": "Ствол", "name": 'FTAC Harbinger 45"'},
            {"slot": "Приклад", "name": "Usenko V8-LKR"},
            {"slot": "Лазер", "name": "XRK Clutch-LS"},
            {"slot": "Боеприпасы", "name": ".57 Cal High Velocity"},
        ],
    },
    {
        "id": "finn_lmg",
        "weapon": "FiNN LMG",
        "weapon_class": "LMG",
        "tier": "A",
        "role_ru": "Подавление / дальняя дистанция",
        "slug": "finn-lmg-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Cronen R808"},
            {"slot": "Дуло", "name": "EXP V-Tac Suppressor"},
            {"slot": "Ствол", "name": 'TT Seongun 508mm'},
            {"slot": "Подствол", "name": "Bruen Renegade Grip"},
            {"slot": "Приклад", "name": "EXP Bulldog-9"},
        ],
    },
    {
        "id": "oris_86",
        "weapon": "Oris 8.6",
        "weapon_class": "Marksman",
        "tier": "A",
        "role_ru": "Марксман",
        "slug": "oris-86-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "SZ Helios Holo"},
            {"slot": "Ствол", "name": 'EXP Shadow-70 14"'},
            {"slot": "Магазин", "name": "20 Round Mag"},
            {"slot": "Задняя рукоятка", "name": "Bruen C-Wrap 60"},
            {"slot": "Затвор", "name": "Lightfire-5 Quick Bolt"},
        ],
    },
    {
        "id": "x58_nyx",
        "weapon": "X-58 Nyx",
        "weapon_class": "SMG",
        "tier": "B",
        "role_ru": "Ближний бой",
        "slug": "x-58-nyx-mw4",
        "attachments": [
            {"slot": "Ствол", "name": "Doksa 4F 305mm"},
            {"slot": "Подствол", "name": "FSS Tac90 Grip"},
            {"slot": "Магазин", "name": "60 Round Mag"},
            {"slot": "Приклад", "name": "Mugi HUL-73.M Stock"},
            {"slot": "Лазер", "name": "XRK Clutch-LS"},
        ],
    },
    {
        "id": "cronen_squall",
        "weapon": "Cronen Squall",
        "weapon_class": "AR",
        "tier": "B",
        "role_ru": "Дальняя дистанция",
        "slug": "cronen-squall-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "EXP Undertow Gen. 2"},
            {"slot": "Ствол", "name": 'FJX Sypher 27"'},
            {"slot": "Подствол", "name": "FSS Fireline Grip"},
            {"slot": "Магазин", "name": "60 Round Drum"},
        ],
    },
    {
        "id": "signal_50",
        "weapon": "Signal 50",
        "weapon_class": "Sniper",
        "tier": "B",
        "role_ru": "Снайпер",
        "slug": "signal-50-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "FSS HOC-30"},
            {"slot": "Ствол", "name": 'MR50 Tyrant 29"'},
            {"slot": "Задняя рукоятка", "name": "EXP Trim-54F"},
            {"slot": "Приклад", "name": "Cronen SN-Pad50"},
            {"slot": "Боеприпасы", "name": ".50 Cal High Velocity"},
        ],
    },
    {
        "id": "apoc_338",
        "weapon": "APOC-338",
        "weapon_class": "LMG",
        "tier": "B",
        "role_ru": "Подавление / дальняя дистанция",
        "slug": "apoc-338-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Locus PX3 Canted"},
            {"slot": "Дуло", "name": "TV Multical-77"},
            {"slot": "Ствол", "name": 'SA Trident 24.5"'},
            {"slot": "Подствол", "name": "Bruen Renegade Grip"},
            {"slot": "Задняя рукоятка", "name": "FSS TCB-1 Grip"},
        ],
    },
    {
        "id": "type_73",
        "weapon": "Type 73",
        "weapon_class": "LMG",
        "tier": "B",
        "role_ru": "Подавление / дальняя дистанция",
        "slug": "type-73-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "Cronen R808"},
            {"slot": "Дуло", "name": "Gauge-12 Mono"},
            {"slot": "Ствол", "name": 'SA Sentinel 30.4"'},
            {"slot": "Подствол", "name": "Bruen Renegade Grip"},
            {"slot": "Задняя рукоятка", "name": "Assault-L5 Grip"},
        ],
    },
    {
        "id": "mar_9",
        "weapon": "MAR-9",
        "weapon_class": "Marksman",
        "tier": "B",
        "role_ru": "Марксман",
        "slug": "mar-9-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "FJX 708 Pro"},
            {"slot": "Ствол", "name": "Bruen Reaper-X"},
            {"slot": "Подствол", "name": "FSS Tac90 Grip"},
            {"slot": "Задняя рукоятка", "name": "Hanbit Wrap 76"},
            {"slot": "Лазер", "name": "SA Laz-500"},
        ],
    },
    {
        "id": "warlord",
        "weapon": "Warlord",
        "weapon_class": "Shotgun",
        "tier": "B",
        "role_ru": "Ближний бой",
        "slug": "warlord-mw4",
        "attachments": [
            {"slot": "Дуло", "name": "WX-600 Choke"},
            {"slot": "Ствол", "name": "NK Gangta-12G"},
            {"slot": "Подствол", "name": "Mire-50 Tac Grip"},
            {"slot": "Приклад", "name": "Bruen 22-LPW"},
            {"slot": "Боеприпасы", "name": "12G Slug Rounds"},
        ],
    },
    {
        "id": "gs50",
        "weapon": ".50 GS",
        "weapon_class": "Pistol",
        "tier": "B",
        "role_ru": "Запасное оружие",
        "slug": "50-gs-mw4",
        "attachments": [
            {"slot": "Оптика", "name": "KV Corsac Holo"},
            {"slot": "Дуло", "name": "Bruen Retort .50"},
            {"slot": "Магазин", "name": "25 Round Drum Mag"},
            {"slot": "Задняя рукоятка", "name": "TT Iron Guard Kit"},
            {"slot": "Лазер", "name": "Corvus Aves-3"},
        ],
    },
]

MW4_WEAPON_IDS = {item["id"] for item in MW4_WARZONE_LOADOUTS}
MW4_WEAPON_NAMES = {item["weapon"].lower() for item in MW4_WARZONE_LOADOUTS}
OLD_LOADOUT_IDS = {
    "xm4_long_range",
    "jackal_pdw_smg",
    "c9_smg",
    "kar98k_sniper",
    "gpr91_ar",
    "xmg_lmg",
    "warzone_2026_ar_meta",
    "warzone_2026_smg_meta",
}


def _normalize_tier(raw: str) -> Optional[str]:
    text = (raw or "").strip().upper().replace("-", " ")
    if "META" in text or text in {"S", "S TIER", "ABSOLUTE META"}:
        return "META"
    if re.search(r"\bA\b", text):
        return "A"
    if re.search(r"\bB\b", text):
        return "B"
    return None


def _normalize_weapon_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


MW4_WEAPON_KEYS = {_normalize_weapon_key(item["weapon"]) for item in MW4_WARZONE_LOADOUTS}
RUNTIME_MW4_KEYS = set(MW4_WEAPON_KEYS)


def is_mw4_warzone_loadout(item: dict) -> bool:
    weapon_id = str(item.get("id") or "")
    if weapon_id in OLD_LOADOUT_IDS:
        return False
    if weapon_id in MW4_WEAPON_IDS:
        return True
    weapon_key = _normalize_weapon_key(str(item.get("weapon") or ""))
    return weapon_key in MW4_WEAPON_KEYS or weapon_key in RUNTIME_MW4_KEYS


def _public_loadout(item: dict) -> dict:
    return {
        "id": item["id"],
        "weapon": item["weapon"],
        "weapon_class": item["weapon_class"],
        "tier": item["tier"],
        "role_ru": item["role_ru"],
        "source": item.get("source") or "WZStats · MW4 Warzone",
        "attachments": translate_attachments(sanitize_attachments(item["attachments"])),
    }


def fallback_loadouts() -> List[dict]:
    return [_public_loadout(item) for item in MW4_WARZONE_LOADOUTS]


def _extract_warzone_tier(text: str) -> Optional[str]:
    match = re.search(
        r"Ranking of the .+? in Warzone.*?Tier\s+([A-Z][A-Z0-9 \-]*)",
        text,
        flags=re.I | re.S,
    )
    if not match:
        return None
    return _normalize_tier(match.group(1))


ROLE_LABELS = {
    "long range",
    "close range",
    "sniper",
    "sniper support",
    "apex",
    "wager match",
    "versatile",
    "mid range",
    "mid-range",
}

JUNK_ATTACHMENT_NAMES = {
    "final",
    "build",
    "final build",
    "updated on",
    "season 1",
    "season 1 reloaded",
    "season 2",
    "warzone",
    "battle royale",
    "resurgence",
}


def _is_junk_attachment_name(name: str) -> bool:
    low = re.sub(r"\s+", " ", (name or "").strip().lower())
    if not low:
        return True
    if low in JUNK_ATTACHMENT_NAMES or low in ROLE_LABELS:
        return True
    if low.startswith("preview your") or low.startswith("up to date"):
        return True
    if low.startswith("level ") or low.startswith("updated on") or low.startswith("in season"):
        return True
    if re.fullmatch(r"season \d+(?:\s+reloaded)?", low):
        return True
    if low.startswith("best ") and "loadout" in low:
        return True
    return False


def sanitize_attachments(attachments: List[dict]) -> List[dict]:
    cleaned: List[dict] = []
    seen_slots = set()
    seen_names = set()
    for att in attachments:
        slot = str(att.get("slot") or "").strip()
        name = str(att.get("name") or "").strip()
        if not slot or _is_junk_attachment_name(name):
            continue
        slot_key = slot.lower()
        name_key = name.lower()
        if slot_key in seen_slots or name_key in seen_names:
            continue
        seen_slots.add(slot_key)
        seen_names.add(name_key)
        cleaned.append({"slot": slot, "name": name})
    return cleaned[:8]


def attachments_look_valid(attachments: List[dict]) -> bool:
    cleaned = sanitize_attachments(attachments)
    return len(cleaned) >= 3


def _extract_warzone_attachments(text: str) -> List[dict]:
    start = re.search(
        r"Best .+ Loadout for Warzone Battle Royale",
        text,
        flags=re.I,
    )
    if not start:
        start = re.search(r"Best .+ Loadout for Warzone", text, flags=re.I)
    if not start:
        return []

    rest = text[start.end() :]
    end = re.search(
        r"Best .+ Loadout for Warzone Resurgence|Ranking of the .+ in Warzone|Best .+ Loadout for Modern Warfare 4",
        rest,
        flags=re.I,
    )
    block = rest[: end.start()] if end else rest[:1200]
    raw_lines = [re.sub(r"\s+", " ", line).strip() for line in block.splitlines()]
    lines = [line for line in raw_lines if line]

    attachments: List[dict] = []
    pending_name: Optional[str] = None
    seen_final_build = False
    index = 0

    def flush_pending() -> None:
        nonlocal pending_name
        if not pending_name:
            return
        inferred = _infer_slot(pending_name)
        if inferred and not _is_junk_attachment_name(pending_name):
            attachments.append({"slot": inferred, "name": pending_name})
        pending_name = None

    while index < len(lines):
        line = lines[index]
        low = line.lower()

        if low == "final" and index + 1 < len(lines) and lines[index + 1].lower() == "build":
            if seen_final_build and attachments:
                break
            seen_final_build = True
            pending_name = None
            index += 2
            continue
        if low == "final build":
            if seen_final_build and attachments:
                break
            seen_final_build = True
            pending_name = None
            index += 1
            continue

        if attachments and (low in ROLE_LABELS or low.startswith("up to date")):
            break

        if _is_junk_attachment_name(line) or low in ROLE_LABELS:
            index += 1
            continue

        if low in SLOT_LABELS:
            if pending_name and not _is_junk_attachment_name(pending_name):
                attachments.append({"slot": SLOT_LABELS[low], "name": pending_name})
            pending_name = None
            index += 1
            continue

        flush_pending()
        pending_name = line
        index += 1

    flush_pending()
    return sanitize_attachments(attachments)


def _infer_slot(name: str) -> Optional[str]:
    low = name.lower()
    if any(k in low for k in ("optic", "canted", "holo", "dot", "7x", "scope")):
        return "Оптика"
    if any(k in low for k in ("mag", "drum")):
        return "Магазин"
    if any(k in low for k in ("stock", "stockpad", "no stock")):
        return "Приклад"
    if any(k in low for k in ("laser", "laz-", "visiv", "peq", "clutch")):
        return "Лазер"
    if any(k in low for k in ("velocity", "slug", "rounds", "frangible")):
        return "Боеприпасы"
    if "bolt" in low:
        return "Затвор"
    if any(k in low for k in ("rear grip", "fire-pro", "c-wrap", "iron guard")):
        return "Задняя рукоятка"
    if any(k in low for k in ("grip", "hand stop")):
        return "Подствол"
    if any(k in low for k in ("barrel", "mm", '"')):
        return "Ствол"
    if any(
        k in low
        for k in (
            "suppressor",
            "choke",
            "muzzle",
            "brake",
            "compensator",
            "flash",
            "mono",
            "silencer",
            "forage",
            "is300",
            "undertow",
            "multical",
            "herder",
            "overstrike",
            "recon",
            "retort",
            "hoc-",
        )
    ):
        return "Дуло"
    return None


SEASON_LABELS = {
    "season 1 reloaded": "Сезон 1: перезагрузка",
    "season 1": "Сезон 1",
    "season 2 reloaded": "Сезон 2: перезагрузка",
    "season 2": "Сезон 2",
    "season 3 reloaded": "Сезон 3: перезагрузка",
    "season 3": "Сезон 3",
}

CLASS_HINTS = (
    ("assault rifle", "AR"),
    ("smg", "SMG"),
    ("sniper", "Sniper"),
    ("marksman", "Marksman"),
    ("shotgun", "Shotgun"),
    ("lmg", "LMG"),
    ("pistol", "Pistol"),
    ("battle rifle", "BR"),
)


def _season_label(raw: str) -> str:
    low = re.sub(r"\s+", " ", (raw or "").strip().lower())
    for key, label in SEASON_LABELS.items():
        if key in low:
            return label
    return raw.strip() or "Сезон 1: перезагрузка"


def _weapon_class_from_role(role: str) -> str:
    low = (role or "").lower()
    for hint, weapon_class in CLASS_HINTS:
        if hint in low:
            return weapon_class
    return "AR"


def _slug_for_weapon(weapon: str) -> str:
    known = {item["weapon"].lower(): item["slug"] for item in MW4_WARZONE_LOADOUTS}
    if weapon.lower() in known:
        return known[weapon.lower()]
    slug = re.sub(r"[^a-z0-9]+", "-", weapon.lower()).strip("-")
    return f"{slug}-mw4"


def parse_wzstats_homepage_text(text: str) -> dict:
    season_match = re.search(r"Updated[^\n]*\n+\s*(Season[^\n]+)", text, flags=re.I)
    season = _season_label(season_match.group(1) if season_match else "")
    tiers: Dict[str, str] = {}
    roles: Dict[str, str] = {}
    current_tier: Optional[str] = None
    pending_weapon: Optional[str] = None
    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue
        low = line.lower()
        if low in {"warzone meta", "meta"}:
            current_tier = "META"
            pending_weapon = None
            continue
        if low in {"a tier", "b tier", "c tier", "d tier"}:
            current_tier = {"a tier": "A", "b tier": "B"}.get(low)
            pending_weapon = None
            continue
        if current_tier not in ALLOWED_TIERS:
            continue
        if low in {"update", "nerf", "buff"} or re.fullmatch(r"\d+\.", line):
            continue
        if line.startswith("#") and pending_weapon:
            roles[pending_weapon] = line
            pending_weapon = None
            continue
        if line.lower().startswith("get all the best"):
            pending_weapon = None
            continue
        if 2 <= len(line) <= 24 and re.search(r"[A-Za-z]", line) and not line.startswith("#"):
            pending_weapon = line
            tiers[line] = current_tier
    weapons = []
    for weapon, tier in tiers.items():
        weapons.append(
            {
                "weapon": weapon,
                "tier": tier,
                "role": roles.get(weapon, ""),
                "weapon_class": _weapon_class_from_role(roles.get(weapon, "")),
                "slug": _slug_for_weapon(weapon),
            }
        )
    return {"season": season, "weapons": weapons}


def scrape_wzstats_homepage(session: Optional[requests.Session] = None) -> dict:
    """Read current Warzone META / A / B tiers from the WZStats homepage."""
    http = session or requests
    try:
        resp = http.get("https://wzstats.gg/", headers=HEADERS, timeout=25)
        if resp.status_code != 200:
            return {}
        soup = BeautifulSoup(resp.text, "html.parser")
        return parse_wzstats_homepage_text(soup.get_text("\n"))
    except Exception as exc:
        logger.debug("WZStats homepage scrape failed: %s", exc)
        return {}


def scrape_mw4_weapon_page(slug: str, session: Optional[requests.Session] = None) -> Optional[dict]:
    http = session or requests
    url = f"https://wzstats.gg/best-loadouts/{slug}"
    try:
        resp = http.get(url, headers=HEADERS, timeout=25)
        if resp.status_code != 200:
            return None
        soup = BeautifulSoup(resp.text, "html.parser")
        text = soup.get_text("\n")
        attachments = _extract_warzone_attachments(text)
        if not attachments_look_valid(attachments):
            return None
        return {
            "tier": _extract_warzone_tier(text),
            "attachments": attachments,
            "source": "WZStats · MW4 Warzone",
            "is_mw4": bool(re.search(r"modern warfare 4|\bmw4\b", text, flags=re.I)),
        }
    except Exception as exc:
        logger.debug("MW4 loadout scrape failed for %s: %s", slug, exc)
        return None


def scrape_wzstats_meta(session: Optional[requests.Session] = None) -> List[dict]:
    """Fetch current MW4 Warzone loadouts and keep only Meta / A / B guns."""
    homepage = scrape_wzstats_homepage(session=session)
    live_tiers = {
        _normalize_weapon_key(entry["weapon"]): entry
        for entry in homepage.get("weapons") or []
        if entry.get("tier") in ALLOWED_TIERS
    }
    catalog = [dict(item) for item in MW4_WARZONE_LOADOUTS]
    known_keys = {_normalize_weapon_key(item["weapon"]) for item in catalog}
    unknown_checked = 0
    for key, entry in live_tiers.items():
        if key in known_keys or unknown_checked >= 12:
            continue
        unknown_checked += 1
        scraped = scrape_mw4_weapon_page(entry["slug"], session=session)
        if not scraped or not scraped.get("is_mw4") or not attachments_look_valid(scraped["attachments"]):
            continue
        RUNTIME_MW4_KEYS.add(key)
        catalog.append(
            {
                "id": key,
                "weapon": entry["weapon"],
                "weapon_class": entry.get("weapon_class") or "AR",
                "tier": entry["tier"],
                "role_ru": "Warzone",
                "slug": entry["slug"],
                "attachments": scraped["attachments"],
                "source": scraped["source"],
            }
        )
        known_keys.add(key)

    builds: List[dict] = []
    consecutive_failures = 0
    live_enabled = True
    for item in catalog:
        merged = dict(item)
        live = live_tiers.get(_normalize_weapon_key(merged["weapon"]))
        if live:
            merged["tier"] = live["tier"]
            if live.get("weapon_class"):
                merged["weapon_class"] = live["weapon_class"]
        already_scraped = bool(merged.get("attachments") and merged.get("source"))
        if live_enabled and not already_scraped:
            scraped = scrape_mw4_weapon_page(merged["slug"], session=session)
            if scraped and attachments_look_valid(scraped["attachments"]):
                consecutive_failures = 0
                merged["attachments"] = scraped["attachments"]
                merged["source"] = scraped["source"]
                if scraped.get("tier") in ALLOWED_TIERS:
                    merged["tier"] = scraped["tier"]
            else:
                consecutive_failures += 1
                if consecutive_failures >= 6:
                    live_enabled = False
                    logger.info("MW4 loadout pages unavailable, using cached fallback builds")
        if merged["tier"] not in ALLOWED_TIERS:
            continue
        if not merged.get("attachments"):
            continue
        builds.append(_public_loadout(merged))
    scrape_wzstats_meta.last_season = homepage.get("season") or "Сезон 1: перезагрузка"
    return builds


scrape_wzstats_meta.last_season = "Сезон 1: перезагрузка"


def _sorted_loadouts(items: Iterable[dict]) -> List[dict]:
    return sorted(
        items,
        key=lambda item: (
            TIER_ORDER.get(str(item.get("tier") or ""), 9),
            str(item.get("weapon_class") or ""),
            str(item.get("weapon") or ""),
        ),
    )


def update_loadouts(session: Optional[requests.Session] = None) -> None:
    LOADOUTS_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    scraped = scrape_wzstats_meta(session=session)
    final_map: Dict[str, dict] = {}

    source_items = scraped if scraped else fallback_loadouts()
    for item in source_items:
        if is_mw4_warzone_loadout(item) and item.get("tier") in ALLOWED_TIERS:
            final_map[item["id"]] = item

    if len(final_map) < 8:
        for item in fallback_loadouts():
            final_map[item["id"]] = item

    payload = {
        "updated_at": utc_now_iso(),
        "game": "Modern Warfare 4 · Warzone",
        "season": getattr(scrape_wzstats_meta, "last_season", "Сезон 1: перезагрузка"),
        "total": len(final_map),
        "loadouts": _sorted_loadouts(final_map.values()),
    }
    LOADOUTS_OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Saved %d MW4 Warzone loadouts to %s", len(final_map), LOADOUTS_OUTPUT_PATH)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    update_loadouts()
