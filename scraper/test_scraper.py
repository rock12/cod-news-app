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

        title_ru, text_ru = translator.translate_to_russian("New update", "New update")
        self.assertTrue(title_ru.startswith("RU:"))
        self.assertEqual(title_ru, text_ru)

    def test_fetch_loadouts_skips_empty_weapon_id(self):
        fake_card = MagicMock()
        fake_card.select_one.return_value = types.SimpleNamespace(get_text=lambda *a: "!!!")
        fake_soup = MagicMock()
        fake_soup.select.return_value = [fake_card]
        fake_resp = types.SimpleNamespace(status_code=200, text="<html></html>")
        fake_session = MagicMock()
        fake_session.get.return_value = fake_resp

        with patch.object(fetch_loadouts, "BeautifulSoup", return_value=fake_soup):
            builds = fetch_loadouts.scrape_wzstats_meta(session=fake_session)
        self.assertEqual(builds, [])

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


if __name__ == "__main__":
    unittest.main()
