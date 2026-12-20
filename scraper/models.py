from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class NewsItem:
    id: str
    source_name: str
    source_type: str  # "official_site", "patchnotes", "twitter", "community"
    is_official: bool
    is_leak: bool = False
    url: str = ""
    original_title: str = ""
    original_text: str = ""
    title_ru: str = ""
    text_ru: str = ""
    image_url: Optional[str] = None
    published_at: str = ""  # ISO 8601 UTC string
    fetched_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "NewsItem":
        return cls(
            id=data["id"],
            source_name=data.get("source_name", ""),
            source_type=data.get("source_type", "community"),
            is_official=bool(data.get("is_official", False)),
            is_leak=bool(data.get("is_leak", False)),
            url=data.get("url", ""),
            original_title=data.get("original_title", ""),
            original_text=data.get("original_text", ""),
            title_ru=data.get("title_ru", ""),
            text_ru=data.get("text_ru", ""),
            image_url=data.get("image_url"),
            published_at=data.get("published_at", ""),
            fetched_at=data.get("fetched_at", ""),
        )


def make_item_id(url: str, fallback_text: str = "") -> str:
    raw = (url or fallback_text).strip().encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
