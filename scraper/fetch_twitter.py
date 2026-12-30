from __future__ import annotations

import html
import json
import logging
import re
from datetime import datetime, timezone
from typing import List, Optional
from urllib.parse import quote_plus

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


def _clean_tweet_text(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"https://t\.co/\S+", "", text)
    text = re.sub(
        r"https?://(?:nitter|xitter|teapawt?|xcancel)\.[^/\s]+/",
        "https://x.com/",
        text,
        flags=re.I,
    )
    text = re.sub(r"https?://(?:x|twitter)\.com/t\.co/\S+", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _make_title(text: str, label: str) -> str:
    if not text:
        return f"Пост от {label}"
    first_sentence = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0]
    if len(first_sentence) <= 110:
        return first_sentence
    return text[:107].rstrip() + "..."


def fetch_via_syndication(account: dict, session: Optional[requests.Session] = None) -> List[NewsItem]:
    """Fetch public profile timeline via Twitter's free syndication endpoint."""
    http = session or requests
    handle = account["handle"]
    url = f"https://syndication.twitter.com/srv/timeline-profile/screen-name/{handle}"
    try:
        resp = http.get(url, headers=HEADERS, timeout=12)
        if resp.status_code != 200:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        next_data = soup.find("script", id="__NEXT_DATA__")
        if not next_data or not next_data.string:
            return []

        data = json.loads(next_data.string)
    except Exception as e:
        logger.debug("Twitter syndication failed for @%s: %s", handle, e)
        return []

    entries = (
        ((data.get("props") or {}).get("pageProps") or {})
        .get("timeline") or {}
    ).get("entries") or []

    items: List[NewsItem] = []
    tweet_limit = 30 if account.get("is_leak") else 20
    for entry in entries[:tweet_limit]:
        if not isinstance(entry, dict) or entry.get("type") != "tweet":
            continue
        tweet = (entry.get("content") or {}).get("tweet") or {}
        # If it's a retweet, unwrap the original tweet text if available
        rt = tweet.get("retweeted_status")
        target = rt if isinstance(rt, dict) and rt.get("full_text") else tweet

        tweet_id = tweet.get("id_str") or target.get("id_str")
        full_text = _clean_tweet_text(target.get("full_text") or target.get("text") or "")
        if not full_text or not tweet_id:
            continue

        # Skip pure replies starting with @ unless it's a thread self-reply
        if full_text.startswith("@") and not full_text.lower().startswith(f"@{handle.lower()}"):
            continue

        tweet_url = f"https://x.com/{handle}/status/{tweet_id}"
        pub = _parse_date(tweet.get("created_at") or target.get("created_at"))

        img = None
        media = (
            (target.get("entities") or {}).get("media")
            or (target.get("extended_entities") or {}).get("media")
            or []
        )
        if media and isinstance(media, list) and isinstance(media[0], dict):
            img = media[0].get("media_url_https") or media[0].get("media_url")

        items.append(
            NewsItem(
                id=make_item_id(tweet_url, full_text),
                source_name=f"@{handle}",
                source_type="twitter",
                is_official=bool(account.get("is_official", False)),
                is_leak=bool(account.get("is_leak", False)),
                url=tweet_url,
                original_title=_make_title(full_text, f"@{handle}"),
                original_text=full_text,
                image_url=img,
                published_at=pub,
            )
        )
    return items


def _parse_nitter_rss(
    rss_url: str,
    base_url: str,
    source_label: str,
    is_official: bool,
    is_leak: bool = False,
    session: Optional[requests.Session] = None,
) -> List[NewsItem]:
    http = session or requests
    resp = http.get(rss_url, headers=HEADERS, timeout=12)
    if resp.status_code != 200:
        return []
    parsed = feedparser.parse(resp.content)
    if not parsed.entries:
        return []

    items: List[NewsItem] = []
    entry_limit = 25 if is_leak else 15
    for entry in parsed.entries[:entry_limit]:
        link = entry.get("link", "")
        x_link = re.sub(r"^https?://[^/]+/", "https://x.com/", link).split("#")[0]
        raw_html = entry.get("description") or entry.get("title") or ""
        soup = BeautifulSoup(raw_html, "html.parser")
        text = _clean_tweet_text(soup.get_text(" "))
        if not text:
            continue
        img_el = soup.select_one("img")
        img = img_el.get("src") if img_el else None
        if img and img.startswith("/"):
            img = f"{base_url.rstrip('/')}{img}"
        pub = _parse_date(entry.get("published"))
        items.append(
            NewsItem(
                id=make_item_id(x_link, text),
                source_name=source_label,
                source_type="twitter",
                is_official=is_official,
                is_leak=is_leak,
                url=x_link,
                original_title=_make_title(text, source_label),
                original_text=text,
                image_url=img,
                published_at=pub,
            )
        )
    return items


def fetch_via_nitter(
    account: dict,
    instances: List[str],
    session: Optional[requests.Session] = None,
) -> List[NewsItem]:
    """Fallback: fetch RSS from public Nitter instances."""
    handle = account["handle"]
    for base in instances:
        rss_url = f"{base.rstrip('/')}/{handle}/rss"
        try:
            items = _parse_nitter_rss(
                rss_url,
                base,
                f"@{handle}",
                bool(account.get("is_official", False)),
                bool(account.get("is_leak", False)),
                session=session,
            )
            if items:
                return items
        except Exception as e:
            logger.debug("Nitter %s failed for @%s: %s", base, handle, e)
            continue
    return []


def fetch_twitter_search(
    query: str,
    instances: List[str],
    session: Optional[requests.Session] = None,
) -> List[NewsItem]:
    """Fetch tweets matching a Call of Duty search query via Nitter RSS."""
    encoded = quote_plus(query)
    is_leak_query = any(w in query.lower() for w in ("leak", "datamine", "rumor", "rumour"))
    for base in instances:
        rss_url = f"{base.rstrip('/')}/search/rss?f=tweets&q={encoded}"
        try:
            items = _parse_nitter_rss(
                rss_url,
                base,
                f"X Поиск: {query}",
                False,
                is_leak=is_leak_query,
                session=session,
            )
            if items:
                return items
        except Exception as e:
            logger.debug("Nitter search %s failed for '%s': %s", base, query, e)
            continue
    return []


def fetch_all_twitter(config: dict, session: Optional[requests.Session] = None) -> List[NewsItem]:
    results: List[NewsItem] = []
    instances = config.get("nitter_instances", [])
    for account in config.get("twitter_accounts", []):
        if not account.get("enabled", True):
            continue
        handle = account["handle"]
        try:
            items: List[NewsItem] = []
            if instances:
                items = fetch_via_nitter(account, instances, session=session)
            if not items:
                items = fetch_via_syndication(account, session=session)
            logger.info("Twitter @%s: fetched %d items", handle, len(items))
            results.extend(items)
        except Exception as e:
            logger.warning("Twitter @%s failed: %s", handle, e)

    search_enabled = bool(instances)
    for query in config.get("twitter_search_queries", []):
        if not search_enabled:
            break
        try:
            items = fetch_twitter_search(query, instances, session=session)
            logger.info("Twitter search '%s': fetched %d items", query, len(items))
            if not items:
                search_enabled = False
                logger.info("Twitter search unavailable, skipping remaining queries")
                break
            results.extend(items)
        except Exception as e:
            logger.warning("Twitter search '%s' failed: %s", query, e)
            search_enabled = False
            break

    return results
