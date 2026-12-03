"""Giphy 搜索与下载代理（只允许 Giphy CDN 域名）。"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import GIPHY_API_KEY, GIPHY_RATING, MAX_RESULTS, PER_QUERY_LIMIT

SEARCH_URL = "https://api.giphy.com/v1/gifs/search"
HAS_CJK = re.compile(r"[\u4e00-\u9fff]")

# 下载代理白名单，防止被当成任意 URL 抓取器。
ALLOWED_DOWNLOAD_HOSTS = frozenset(
    {
        "giphy.com",
        "media.giphy.com",
        "i.giphy.com",
        "media0.giphy.com",
        "media1.giphy.com",
        "media2.giphy.com",
        "media3.giphy.com",
        "media4.giphy.com",
    }
)


class GiphyNotConfigured(RuntimeError):
    """没有配置 GIPHY_API_KEY。"""


def has_giphy_key() -> bool:
    return bool(GIPHY_API_KEY)


def is_allowed_download_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    return host in ALLOWED_DOWNLOAD_HOSTS or host.endswith(".giphy.com")


def parse_giphy_items(payload: dict[str, Any], query: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for raw in payload.get("data") or []:
        images = raw.get("images") or {}
        original = images.get("original") or {}
        preview = (
            images.get("fixed_width")
            or images.get("downsized")
            or images.get("preview_gif")
            or original
        )
        url = original.get("url") or preview.get("url")
        preview_url = preview.get("url") or url
        if not url:
            continue
        items.append(
            {
                "id": raw.get("id") or url,
                "title": (raw.get("title") or "").strip() or query,
                "url": url,
                "preview_url": preview_url,
                "width": _as_int(preview.get("width") or original.get("width")),
                "height": _as_int(preview.get("height") or original.get("height")),
                "page_url": raw.get("url") or f"https://giphy.com/gifs/{raw.get('id', '')}",
                "source": "giphy",
                "query": query,
            }
        )
    return items


async def search_giphy(
    queries: list[str],
    client: httpx.AsyncClient,
    *,
    limit: int = MAX_RESULTS,
    per_query: int = PER_QUERY_LIMIT,
) -> list[dict[str, Any]]:
    if not has_giphy_key():
        raise GiphyNotConfigured(
            "还没有配置 GIPHY_API_KEY。请复制 .env.example 为 .env，"
            "并到 https://developers.giphy.com/dashboard/ 申请免费 key。"
        )

    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for query in queries:
        q = query.strip()
        if not q:
            continue
        params = {
            "api_key": GIPHY_API_KEY,
            "q": q,
            "limit": min(per_query, 50),
            "rating": GIPHY_RATING,
            "lang": "zh" if HAS_CJK.search(q) else "en",
            "bundle": "messaging_non_clips",
        }
        resp = await client.get(SEARCH_URL, params=params, timeout=12.0)
        resp.raise_for_status()
        for item in parse_giphy_items(resp.json(), q):
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            results.append(item)
            if len(results) >= limit:
                return results
    return results


def _as_int(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None
