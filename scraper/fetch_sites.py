from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timezone
from typing import List, Optional
from urllib.parse import urljoin

import feedparser
import requests
from bs4 import BeautifulSoup
from dateutil import parser as date_parser

from models import NewsItem, make_item_id, utc_now_iso

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _parse_date(raw: Optional[str]) -> str:
    if not raw:
        return utc_now_iso()
    try:
        dt = date_parser.parse(raw, fuzzy=True)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        return utc_now_iso()


LEAK_HINTS = (
    "leak",
    "leaked",
    "datamine",
    "datamined",
    "rumor",
    "rumour",
    "rumored",
    "rumoured",
    "reportedly",
    "insider",
    "unreleased",
    "game files",
)


def _clean_text(text: str, max_len: int = 1200) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        return text[: max_len - 3].rstrip() + "..."
    return text


def _looks_like_leak(title: str, text: str, url: str, feed_cfg: Optional[dict] = None) -> bool:
    if feed_cfg and feed_cfg.get("is_leak"):
        return True
    combined = f"{title} {text} {url}".lower()
    return any(hint in combined for hint in LEAK_HINTS)


def _fetch_article_body(url: str, http) -> str:
    """Fetch full article paragraphs from an official site URL."""
    try:
        resp = http.get(url, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return ""
        soup = BeautifulSoup(resp.text, "html.parser")
        container = soup.select_one("article, main, .blog-post, .patch-notes, .content") or soup
        parts = []
        for el in container.select("h2, h3, p, li"):
            txt = re.sub(r"\s+", " ", el.get_text(" ")).strip()
            if len(txt) < 25:
                continue
            if any(skip in txt.lower() for skip in ("cookie", "privacy policy", "terms of use", "all rights reserved")):
                continue
            parts.append(txt)
            if sum(len(p) for p in parts) >= 2600:
                break
        return _clean_text("\n\n".join(parts), 3000)
    except Exception:
        return ""


def fetch_cod_blog(site: dict, session: Optional[requests.Session] = None) -> List[NewsItem]:
    """Fetch articles from callofduty.com/blog (JSON endpoint or HTML fallback)."""
    http = session or requests
    items: List[NewsItem] = []
    # Call of Duty blog exposes a public JSON feed used by their frontend
    json_url = "https://www.callofduty.com/content/atvi/callofduty/blog/web/en/home/jcr:content/root/responsivegrid/blog_feed.feed.json"
    try:
        resp = http.get(json_url, headers=HEADERS, timeout=15)
        content_type = resp.headers.get("content-type", "").lower()
        if resp.status_code == 200 and "application/json" in content_type:
            data = resp.json()
            if isinstance(data, list):
                articles = data
            elif isinstance(data, dict):
                articles = data.get("articles") or data.get("items") or []
            else:
                articles = []
            for art in articles[:15]:
                if not isinstance(art, dict):
                    continue
                title = _clean_text(art.get("title") or art.get("headline") or "", 220)
                if not title:
                    continue
                rel_url = art.get("url") or art.get("link") or ""
                if not isinstance(rel_url, str):
                    rel_url = ""
                url = urljoin("https://www.callofduty.com", rel_url)
                summary = _clean_text(art.get("summary") or art.get("description") or "", 1000)
                if len(summary) < 80 and url:
                    full_body = _fetch_article_body(url, http)
                    if full_body:
                        summary = full_body
                if not summary:
                    summary = title
                raw_img = art.get("image") or art.get("thumbnail")
                if isinstance(raw_img, dict):
                    raw_img = raw_img.get("url") or raw_img.get("src")
                img = raw_img if isinstance(raw_img, str) and raw_img.strip() else None
                if img and img.startswith("/"):
                    img = urljoin("https://www.callofduty.com", img)
                pub = _parse_date(art.get("publishDate") or art.get("date"))
                items.append(
                    NewsItem(
                        id=make_item_id(url, title),
                        source_name=site["name"],
                        source_type=site.get("category", "official_site"),
                        is_official=True,
                        url=url,
                        original_title=title,
                        original_text=summary,
                        image_url=img,
                        published_at=pub,
                    )
                )
            if items:
                return items
    except Exception as e:
        logger.debug("CoD blog JSON endpoint failed (%s), trying HTML", e)

    # HTML fallback
    try:
        resp = http.get(site["url"], headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        seen = set()
        for a in soup.select("a[href*='/blog/']"):
            href = a.get("href", "")
            if not href or href.rstrip("/").endswith("/blog"):
                continue
            url = urljoin("https://www.callofduty.com", href)
            if url in seen:
                continue
            title_el = a.select_one("h2, h3, h4, .title, .headline") or a
            title = _clean_text(title_el.get_text(" "), 220)
            if len(title) < 12:
                continue
            seen.add(url)
            desc_el = a.select_one("p, .description, .summary")
            desc = _clean_text(desc_el.get_text(" "), 900) if desc_el else title
            img_el = a.select_one("img")
            img = None
            if img_el:
                src = img_el.get("src") or img_el.get("data-src")
                if src:
                    img = urljoin("https://www.callofduty.com", src)
            items.append(
                NewsItem(
                    id=make_item_id(url, title),
                    source_name=site["name"],
                    source_type=site.get("category", "official_site"),
                    is_official=True,
                    url=url,
                    original_title=title,
                    original_text=desc,
                    image_url=img,
                    published_at=utc_now_iso(),
                )
            )
            if len(items) >= 12:
                break
    except Exception as e:
        logger.warning("Failed to fetch %s: %s", site["url"], e)
    return items


def fetch_generic_official_site(site: dict, session: Optional[requests.Session] = None) -> List[NewsItem]:
    """Fetch patch notes or community posts from CoD patchnotes / Raven Software."""
    http = session or requests
    items: List[NewsItem] = []
    try:
        resp = http.get(site["url"], headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        base = site["url"]
        seen = set()
        candidates = soup.select("article a, .card a, a[href*='patchnotes'], a[href*='community/']")
        if not candidates:
            candidates = soup.select("a[href]")
        for a in candidates:
            href = a.get("href", "")
            if not href or href.startswith("#") or href.startswith("javascript:"):
                continue
            url = urljoin(base, href)
            if url in seen or url.rstrip("/") == base.rstrip("/"):
                continue
            if not any(k in url.lower() for k in ("patch", "note", "update", "blog", "community", "season", "warzone")):
                continue
            title_el = a.select_one("h1, h2, h3, h4, .title") or a
            title = _clean_text(title_el.get_text(" "), 220)
            if len(title) < 12:
                continue
            seen.add(url)
            desc_el = a.select_one("p, .summary, .description")
            desc = _clean_text(desc_el.get_text(" "), 900) if desc_el else ""
            if len(desc) < 80:
                full_body = _fetch_article_body(url, http)
                if full_body:
                    desc = full_body
            if not desc:
                desc = title
            items.append(
                NewsItem(
                    id=make_item_id(url, title),
                    source_name=site["name"],
                    source_type=site.get("category", "patchnotes"),
                    is_official=True,
                    url=url,
                    original_title=title,
                    original_text=desc,
                    published_at=utc_now_iso(),
                )
            )
            if len(items) >= 10:
                break
    except Exception as e:
        logger.warning("Failed to fetch %s: %s", site["url"], e)
    return items


def fetch_rss_feed(feed_cfg: dict, session: Optional[requests.Session] = None) -> List[NewsItem]:
    """Fetch news from an RSS/Atom feed (e.g. CharlieINTEL)."""
    http = session or requests
    items: List[NewsItem] = []
    try:
        resp = http.get(feed_cfg["url"], headers=HEADERS, timeout=20)
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)
        logger.info("RSS %s: %d entries", feed_cfg.get("name") or feed_cfg["url"], len(parsed.entries))
        for entry in parsed.entries[:30]:
            url = entry.get("link", "")
            title = _clean_text(entry.get("title", ""), 220)
            if not title or not url:
                continue
            raw_html = entry.get("summary") or entry.get("description") or ""
            soup = BeautifulSoup(raw_html, "html.parser")
            text = _clean_text(soup.get_text(" "), 1000) or title
            img = None
            media = entry.get("media_content") or entry.get("media_thumbnail")
            if media and isinstance(media, list) and isinstance(media[0], dict):
                img = media[0].get("url")
            if not img:
                img_el = soup.select_one("img")
                if img_el:
                    img = img_el.get("src")
            pub = _parse_date(entry.get("published") or entry.get("updated"))
            items.append(
                NewsItem(
                    id=make_item_id(url, title),
                    source_name=feed_cfg["name"],
                    source_type=feed_cfg.get("category", "community"),
                    is_official=bool(feed_cfg.get("is_official", False)),
                    is_leak=_looks_like_leak(title, text, url, feed_cfg),
                    url=url,
                    original_title=title,
                    original_text=text,
                    image_url=img,
                    published_at=pub,
                )
            )
    except Exception as e:
        logger.warning("Failed to fetch RSS %s: %s", feed_cfg["url"], e)
    return items


def fetch_all_sites(config: dict, session: Optional[requests.Session] = None) -> List[NewsItem]:
    results: List[NewsItem] = []
    for site in config.get("official_sites", []):
        if not site.get("enabled", True):
            continue
        if site.get("type") == "cod_blog":
            results.extend(fetch_cod_blog(site, session=session))
        else:
            results.extend(fetch_generic_official_site(site, session=session))

    for feed_cfg in config.get("rss_feeds", []):
        if not feed_cfg.get("enabled", True):
            continue
        results.extend(fetch_rss_feed(feed_cfg, session=session))
    return results
