from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SCRAPER_DIR = Path(__file__).resolve().parent
if str(SCRAPER_DIR) not in sys.path:
    sys.path.insert(0, str(SCRAPER_DIR))


def _install_dependency_stubs() -> None:
    if "requests" not in sys.modules:
        req = types.ModuleType("requests")

        class _Session:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def get(self, *args, **kwargs):
                raise RuntimeError("Stubbed Session.get")

        req.Session = _Session
        req.get = MagicMock()
        sys.modules["requests"] = req

    if "bs4" not in sys.modules:
        bs4 = types.ModuleType("bs4")

        class _BeautifulSoup:
            def __init__(self, text="", parser="html.parser"):
                self.text = text

            def find(self, *args, **kwargs):
                return None

            def select(self, *args, **kwargs):
                return []

            def select_one(self, *args, **kwargs):
                return None

            def get_text(self, *args, **kwargs):
                return self.text

        bs4.BeautifulSoup = _BeautifulSoup
        sys.modules["bs4"] = bs4

    if "feedparser" not in sys.modules:
        fp = types.ModuleType("feedparser")
        fp.parse = MagicMock(return_value=types.SimpleNamespace(entries=[]))
        sys.modules["feedparser"] = fp

    if "dateutil" not in sys.modules:
        du = types.ModuleType("dateutil")
        du_parser = types.ModuleType("dateutil.parser")
        du_parser.parse = MagicMock()
        du.parser = du_parser
        sys.modules["dateutil"] = du
        sys.modules["dateutil.parser"] = du_parser

    if "deep_translator" not in sys.modules:
        dt = types.ModuleType("deep_translator")

        class _GoogleTranslator:
            def __init__(self, source="auto", target="ru"):
                pass

            def translate(self, text: str) -> str:
                return f"RU:{text}"

        dt.GoogleTranslator = _GoogleTranslator
        sys.modules["deep_translator"] = dt


_install_dependency_stubs()

import fetch_loadouts  # noqa: E402
import fetch_sites  # noqa: E402
import fetch_twitter  # noqa: E402
import filter_mw4  # noqa: E402
import main as scraper_main  # noqa: E402
import models  # noqa: E402
import translator  # noqa: E402


class TestScraperAuditFixes(unittest.TestCase):
    def test_sources_json_valid(self):
        sources_path = SCRAPER_DIR / "sources.json"
        data = json.loads(sources_path.read_text(encoding="utf-8"))
        self.assertIn("official_sites", data)
        self.assertIn("twitter_accounts", data)
        self.assertIn("nitter_instances", data)
        self.assertTrue(len(data["twitter_accounts"]) > 0)

    def test_load_existing_items_handles_null_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "news.json"
            p.write_text('{"updated_at": "2026-01-01T00:00:00Z", "items": null}', encoding="utf-8")
            loaded = scraper_main.load_existing_items(p)
            self.assertEqual(loaded, {})

    def test_fetch_cod_blog_handles_null_articles_and_charset_content_type(self):
        fake_resp = types.SimpleNamespace(
            status_code=200,
            headers={"Content-Type": "Application/JSON; charset=utf-8"},
            json=lambda: {"articles": None, "items": None},
            text="",
            raise_for_status=lambda: None,
        )
        fake_session = MagicMock()
        fake_session.get.return_value = fake_resp

        items = fetch_sites.fetch_cod_blog(
            {"name": "Call of Duty Blog", "url": "https://www.callofduty.com/blog"},
            session=fake_session,
        )
        self.assertEqual(items, [])

    def test_fetch_all_twitter_falls_back_to_nitter_when_syndication_errors(self):
        config = {
            "nitter_instances": ["https://nitter.example"],
            "twitter_accounts": [{"handle": "CODUpdates", "enabled": True, "is_official": True}],
            "twitter_search_queries": [],
        }
        expected_item = models.NewsItem(
            id="abc123",
            source_name="@CODUpdates",
            source_type="twitter",
            is_official=True,
            url="https://x.com/CODUpdates/status/1",
            original_title="Patch live",
            original_text="Patch live",
        )
        fake_session = MagicMock()
        fake_session.get.side_effect = RuntimeError("network error")

        with patch.object(fetch_twitter, "fetch_via_nitter", return_value=[expected_item]) as mock_nitter:
            items = fetch_twitter.fetch_all_twitter(config, session=fake_session)
            mock_nitter.assert_called_once()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].id, "abc123")

    def test_fetch_all_twitter_prefers_nitter_before_syndication(self):
        config = {
            "nitter_instances": ["https://nitter.example"],
            "twitter_accounts": [{"handle": "CODUpdates", "enabled": True, "is_official": True}],
            "twitter_search_queries": [],
        }
        expected_item = models.NewsItem(
            id="nitter1",
            source_name="@CODUpdates",
            source_type="twitter",
            is_official=True,
            url="https://x.com/CODUpdates/status/2",
            original_title="MW4 patch live",
            original_text="MW4 patch live",
        )
        with patch.object(fetch_twitter, "fetch_via_nitter", return_value=[expected_item]) as mock_nitter, patch.object(
            fetch_twitter, "fetch_via_syndication", return_value=[]
        ) as mock_syndication:
            items = fetch_twitter.fetch_all_twitter(config, session=MagicMock())
            mock_nitter.assert_called_once()
            mock_syndication.assert_not_called()
            self.assertEqual(items[0].id, "nitter1")

    def test_fetch_via_syndication_handles_null_entities(self):
        payload = {
            "props": {
                "pageProps": {
                    "timeline": {
                        "entries": [
                            {
                                "type": "tweet",
                                "content": {
                                    "tweet": {
                                        "id_str": "42",
                                        "full_text": "Warzone Season 2 update is live!",
                                        "created_at": "2026-01-01T00:00:00Z",
                                        "entities": None,
                                        "extended_entities": None,
                                    }
                                },
                            }
                        ]
                    }
                }
            }
        }
        fake_script = types.SimpleNamespace(string=json.dumps(payload))
        fake_soup = MagicMock()
        fake_soup.find.return_value = fake_script
        fake_resp = types.SimpleNamespace(status_code=200, text="<html></html>")
        fake_session = MagicMock()
        fake_session.get.return_value = fake_resp

        with patch.object(fetch_twitter, "BeautifulSoup", return_value=fake_soup):
            items = fetch_twitter.fetch_via_syndication({"handle": "CallofDuty"}, session=fake_session)

        self.assertEqual(len(items), 1)
        self.assertIsNone(items[0].image_url)
        self.assertEqual(items[0].original_text, "Warzone Season 2 update is live!")

    def test_translator_reuses_google_translator_singleton(self):
        translator._google_translator = None
        t1 = translator._get_google_translator()
        t2 = translator._get_google_translator()
        self.assertIs(t1, t2)

        with patch.object(translator, "_translate_text", side_effect=lambda text: f"RU:{text}"):
            title_ru, text_ru = translator.translate_to_russian("New update", "New update")
        self.assertTrue(title_ru.startswith("RU:"))
        self.assertEqual(title_ru, text_ru)

    def test_needs_russian_detects_english_and_keeps_ready_russian(self):
        self.assertTrue(translator.needs_russian("One infil. Three unexpected detours."))
        self.assertTrue(translator.needs_russian("Call of Duty: #MW4 Season 1 is officially LIVE in Warzone!"))
        self.assertFalse(translator.needs_russian("Рейтинговая игра появится во втором сезоне!"))
        self.assertFalse(translator.needs_russian("DMZ получит PvE-режим в Modern Warfare 4 Season 1 Reloaded"))
        self.assertTrue(translator.needs_russian("RANKED PLAY UPDATE"))

    def test_fetch_loadouts_keeps_only_mw4_warzone_meta_a_b(self):
        fake_session = MagicMock()
        fake_session.get.side_effect = RuntimeError("network error")
        builds = fetch_loadouts.scrape_wzstats_meta(session=fake_session)
        self.assertGreaterEqual(len(builds), 20)
        self.assertFalse(fetch_loadouts.is_mw4_warzone_loadout({"id": "vmp", "weapon": "VMP", "source": "WZStats · MW4 Warzone"}))
        homepage = fetch_loadouts.parse_wzstats_homepage_text(
            "Updated Dec 30, 2026\nSeason 1 Reloaded\nWarzone Meta\nAXION\n#1 Long Range Assault Rifle\nA Tier\nM4\n#5 Long Range Assault Rifle\nB Tier\nVOYAK KT-3\n#15 Long Range Assault Rifle\nC Tier\nKAR98K\n"
        )
        self.assertEqual(homepage["season"], "Сезон 1: перезагрузка")
        tiers_by_weapon = {item["weapon"]: item["tier"] for item in homepage["weapons"]}
        self.assertEqual(tiers_by_weapon["AXION"], "META")
        self.assertEqual(tiers_by_weapon["M4"], "A")
        self.assertEqual(tiers_by_weapon["VOYAK KT-3"], "B")
        self.assertNotIn("KAR98K", tiers_by_weapon)
        tiers = {item["tier"] for item in builds}
        self.assertEqual(tiers, {"META", "A", "B"})
        weapons = {item["weapon"] for item in builds}
        self.assertIn("Axion", weapons)
        self.assertIn("CSG-35", weapons)
        self.assertIn("PPSh-41", weapons)
        self.assertNotIn("XM4", weapons)
        self.assertNotIn("Kar98k", weapons)
        self.assertTrue(all(fetch_loadouts.is_mw4_warzone_loadout(item) for item in builds))
        self.assertFalse(
            fetch_loadouts.is_mw4_warzone_loadout(
                {"id": "xm4_long_range", "weapon": "XM4", "tier": "META"}
            )
        )
        self.assertFalse(
            fetch_loadouts.is_mw4_warzone_loadout(
                {"id": "warzone_2026_ar_meta", "weapon": "Мета Штурмовая (Warzone 2026)"}
            )
        )

    def test_extract_warzone_attachments_from_mw4_page_text(self):
        text = """
Best AXION Loadout for Warzone Battle Royale in Season 1 Reloaded
Long Range
Final
build
Preview your Long Range build at an Armory milestone
LOCUS PX3 CANTED
Optic
Level 20
FSS IS300
Muzzle
Level 27
CRONEN DC-FORGE 40
Barrel
Level 40
100 ROUND DRUM
Magazine
Level 37
TA HARROW STOCK
Stock
Level 1
Sniper Support
Final
build
MATUZEK S5-BRACE
Barrel
Best AXION Loadout for Warzone Resurgence in Season 1 Reloaded
"""
        attachments = fetch_loadouts._extract_warzone_attachments(text)
        names = [item["name"] for item in attachments]
        slots = [item["slot"] for item in attachments]
        self.assertEqual(len(attachments), 5)
        self.assertEqual(attachments[0]["slot"], "Оптика")
        self.assertEqual(attachments[1]["name"], "FSS IS300")
        self.assertEqual(attachments[0]["name"], "LOCUS PX3 CANTED")
        self.assertEqual(slots.count("Дуло"), 1)
        self.assertNotIn("Final", names)
        self.assertNotIn("build", names)
        self.assertNotIn("MATUZEK S5-BRACE", names)
        self.assertEqual(len(slots), len(set(slots)))

    def test_extract_warzone_attachments_infers_missing_slot_labels(self):
        text = """
Best CSG-35 Loadout for Warzone Battle Royale in Season 2
Final
build
EXP FORAGE-HVY
Muzzle
40 ROUND MAG
MATUZEK FIRE-PRO
Rear Grip
Level 38
XRK SLIGHT STOCK
Stock
SA LAZ-500
Best CSG-35 Loadout for Warzone Resurgence in Season 2
"""
        attachments = fetch_loadouts._extract_warzone_attachments(text)
        by_slot = {item["slot"]: item["name"] for item in attachments}
        self.assertEqual(by_slot["Дуло"], "EXP FORAGE-HVY")
        self.assertEqual(by_slot["Магазин"], "40 ROUND MAG")
        self.assertEqual(by_slot["Задняя рукоятка"], "MATUZEK FIRE-PRO")
        self.assertEqual(by_slot["Приклад"], "XRK SLIGHT STOCK")
        self.assertEqual(by_slot["Лазер"], "SA LAZ-500")
        self.assertEqual(len(attachments), 5)

    def test_sanitize_attachments_drops_duplicate_muzzle_junk(self):
        cleaned = fetch_loadouts.sanitize_attachments(
            [
                {"slot": "Дуло", "name": "Final"},
                {"slot": "Дуло", "name": "build"},
                {"slot": "Дуло", "name": "Close Range"},
                {"slot": "Оптика", "name": "LOCUS PX3 CANTED"},
                {"slot": "Дуло", "name": "FSS IS300"},
                {"slot": "Ствол", "name": "CRONEN DC-FORGE 40"},
                {"slot": "Ствол", "name": "MATUZEK S5-BRACE"},
                {"slot": "Дуло", "name": "Season 1 Reloaded"},
            ]
        )
        self.assertEqual(
            cleaned,
            [
                {"slot": "Оптика", "name": "LOCUS PX3 CANTED"},
                {"slot": "Дуло", "name": "FSS IS300"},
                {"slot": "Ствол", "name": "CRONEN DC-FORGE 40"},
            ],
        )

    def test_fetch_cod_blog_handles_dict_image_without_crashing(self):
        fake_resp = types.SimpleNamespace(
            status_code=200,
            headers={"content-type": "application/json"},
            json=lambda: {
                "articles": [
                    {
                        "title": "Season 03 Patch Notes",
                        "url": "/blog/2026/season-03",
                        "image": {"url": "/content/dam/s03.jpg"},
                    }
                ]
            },
            text="",
            raise_for_status=lambda: None,
        )
        fake_session = MagicMock()
        fake_session.get.return_value = fake_resp

        items = fetch_sites.fetch_cod_blog(
            {"name": "Call of Duty Blog", "url": "https://www.callofduty.com/blog"},
            session=fake_session,
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].image_url, "https://www.callofduty.com/content/dam/s03.jpg")

    def test_fetch_rss_feed_handles_non_dict_media_entry(self):
        fake_resp = types.SimpleNamespace(content=b"<rss/>", raise_for_status=lambda: None)
        fake_session = MagicMock()
        fake_session.get.return_value = fake_resp
        fake_parsed = types.SimpleNamespace(
            entries=[
                {
                    "title": "Warzone Update",
                    "link": "https://example.com/1",
                    "summary": "Details",
                    "media_content": ["not-a-dict"],
                }
            ]
        )
        with patch.object(fetch_sites.feedparser, "parse", return_value=fake_parsed):
            items = fetch_sites.fetch_rss_feed(
                {"name": "TestRSS", "url": "https://example.com/rss"},
                session=fake_session,
            )
        self.assertEqual(len(items), 1)
        self.assertIsNone(items[0].image_url)

    def test_translator_skips_empty_strings(self):
        mock_tr = MagicMock()
        translator._google_translator = mock_tr
        title_ru, text_ru = translator.translate_to_russian("   ", "")
        self.assertEqual(title_ru, "")
        self.assertEqual(text_ru, "")
        mock_tr.translate.assert_not_called()
        translator._google_translator = None

    def test_translate_attachment_name_to_russian(self):
        self.assertEqual(fetch_loadouts.translate_attachment_name("100 Round Drum"), "Барабан на 100")
        self.assertEqual(fetch_loadouts.translate_attachment_name("No Stock"), "Без приклада")
        self.assertIn("высокоскоростные", fetch_loadouts.translate_attachment_name("5.56 NATO High Velocity"))

    def test_translator_uses_deepseek_when_key_set(self):
        fake_resp = MagicMock()
        fake_resp.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "title_ru": "Обновление Warzone",
                                "text_ru": "Вышел патч с нерфом пистолетов-пулемётов.",
                            }
                        )
                    }
                }
            ]
        }
        with patch.dict(translator.os.environ, {"DEEPSEEK_API_KEY": "test-key"}), patch.object(
            translator.requests, "post", return_value=fake_resp, create=True
        ) as mock_post:
            title_ru, text_ru = translator.translate_to_russian("Warzone Update", "SMG nerf patch is live.")
        mock_post.assert_called_once()
        self.assertEqual(title_ru, "Обновление Warzone")
        self.assertEqual(text_ru, "Вышел патч с нерфом пистолетов-пулемётов.")

    def _item(self, title: str, text: str = "", url: str = "https://example.com/news", published_at: str = "2026-12-10T00:00:00+00:00", source_name: str = "CharlieINTEL") -> models.NewsItem:
        return models.NewsItem(
            id="test",
            source_name=source_name,
            source_type="community",
            is_official=False,
            url=url,
            original_title=title,
            original_text=text or title,
            published_at=published_at,
        )

    def test_mw4_filter_keeps_modern_warfare_4_and_current_warzone(self):
        self.assertTrue(filter_mw4.is_mw4_news(self._item("Modern Warfare 4 Season 1 Patch Notes")))
        self.assertTrue(filter_mw4.is_mw4_news(self._item("DMZ gets PvE mode in Modern Warfare 4 Season 1 Reloaded")))
        self.assertTrue(filter_mw4.is_mw4_news(self._item("A few surprises are dropping into Hajin")))
        self.assertTrue(filter_mw4.is_mw4_news(self._item("Call of Duty: Warzone Season 1 Reloaded")))
        self.assertTrue(filter_mw4.is_mw4_news(self._item("Best Feng 82 loadout in Warzone")))
        self.assertTrue(
            filter_mw4.is_mw4_news(
                self._item(
                    "Call of Duty: Modern Warfare 4 review – A few maps short of a classic",
                    "Modern Warfare 4 stands alongside Black Ops 6 and Modern Warfare 2 (2009).",
                )
            )
        )
        self.assertTrue(filter_mw4.is_mw4_news(self._item("Ranked Play arrives with Season 2!")))
        self.assertTrue(
            filter_mw4.is_mw4_news(
                self._item("Infinity Ward co-studio head Jack O'Hara sat down with IGN")
            )
        )

    def test_mw4_filter_drops_other_games_and_old_warzone(self):
        self.assertFalse(filter_mw4.is_mw4_news(self._item("Black Ops 7 Season 02 Battle Pass")))
        self.assertFalse(filter_mw4.is_mw4_news(self._item("Introducing Call of Duty: Mobile Season 2")))
        self.assertFalse(filter_mw4.is_mw4_news(self._item("Best Feng 82 loadout in Black Ops 6")))
        self.assertFalse(filter_mw4.is_mw4_news(self._item("How to get Santa Shaq skin in Fortnite")))
        self.assertFalse(filter_mw4.is_mw4_news(self._item("Call of Duty: Warzone Season 05 Reloaded Patch Notes August 28, 2026")))
        self.assertFalse(
            filter_mw4.is_mw4_news(
                self._item(
                    "Welcome to Al Mazrah.",
                    published_at="2022-11-16T00:00:00+00:00",
                )
            )
        )
        leak = self._item("Season 2 battle pass operators spotted in files")
        leak.is_leak = True
        self.assertTrue(filter_mw4.is_mw4_news(leak))
        noisy_leak = self._item("Friends already doing a two-week Minecraft Realm arc")
        noisy_leak.is_leak = True
        noisy_leak.source_type = "twitter"
        self.assertFalse(filter_mw4.is_mw4_news(noisy_leak))
        leak_other = self._item("Black Ops 7 Season 2 leak: new operator")
        leak_other.is_leak = True
        self.assertFalse(filter_mw4.is_mw4_news(leak_other))
        self.assertFalse(filter_mw4.is_mw4_news(self._item("Canada Français")))
        short = self._item("well..")
        short.source_type = "twitter"
        self.assertFalse(filter_mw4.is_mw4_news(short))
        self.assertFalse(filter_mw4.is_mw4_news(self._item("Thank You for Showing Up for Veterans in 2026")))
        self.assertFalse(filter_mw4.is_mw4_news(self._item("Drop your wildest #CDL2027 predictions")))
        self.assertFalse(
            filter_mw4.is_mw4_news(
                self._item(
                    "Season 02 Battle Pass",
                    url="https://www.ravensoftware.com/blog/2026/02/call-of-duty-black-ops-7-warzone-battle-pass",
                )
            )
        )


if __name__ == "__main__":
    unittest.main()
