"""Reddit 图源。只走官方 OAuth API（oauth.reddit.com），不抓网页。

script 应用：同时提供用户名和密码时使用 password grant。
只提供 client id 和 secret 时使用 client_credentials（application-only）。
"""

from __future__ import annotations

import asyncio
import html
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app import __version__, config as app_config
from app.keywords import KeywordResult, queries_for_source
from app.sources.base import SourceError, SourceStatus, as_int, make_result

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
SEARCH_URL = "https://oauth.reddit.com/r/{subs}/search"

# Reddit 要求描述性的 User-Agent，并且 OAuth 客户端大约每秒不超过 1 次。
REQUEST_INTERVAL = 1.0

_SUB_RE = re.compile(r"^[A-Za-z0-9_]{2,21}$")
_IMAGE_EXTS = {"jpg", "jpeg", "png", "gif", "webp"}

REDDIT_SETUP = (
    "还没有配置 Reddit 应用凭证。请到 https://www.reddit.com/prefs/apps 创建一个免费的 script 应用，"
    "把 client id 和 secret 填进 .env 后重启。"
)

_token: str | None = None
_token_expiry = 0.0
_last_request_at = 0.0


def clear_token_cache() -> None:
    global _token, _token_expiry, _last_request_at
    _token = None
    _token_expiry = 0.0
    _last_request_at = 0.0


def reddit_configured() -> bool:
    return bool(app_config.REDDIT_CLIENT_ID and app_config.REDDIT_CLIENT_SECRET)


def user_agent() -> str:
    custom = (app_config.REDDIT_USER_AGENT or "").strip()
    if custom:
        return custom
    username = (app_config.REDDIT_USERNAME or "").strip()
    contact = f"by /u/{username}" if username else "personal local use"
    return f"python:meme-finder:{__version__} ({contact})"


def valid_subreddits() -> list[str]:
    seen: list[str] = []
    seen_lower: set[str] = set()
    for raw in app_config.REDDIT_SUBREDDITS:
        name = raw.strip()
        if name.lower().startswith("r/"):
            name = name[2:]
        name = name.strip().strip("/")
        if not _SUB_RE.fullmatch(name):
            continue
        if name.lower() in seen_lower:
            continue
        seen.append(name)
        seen_lower.add(name.lower())
    return seen


def _ext(url: str) -> str:
    path = urlparse(url).path.lower()
    if "." not in path:
        return ""
    return path.rsplit(".", 1)[-1]


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().rstrip(".")


def is_direct_image_url(url: str) -> bool:
    """只接受 Reddit 或 i.imgur.com 上的静态图 / GIF，不接受视频和网页。"""
    if not url or not url.startswith(("http://", "https://")):
        return False
    host = _host(url)
    if not (host.endswith(".redd.it") or host == "i.imgur.com"):
        return False
    return _ext(url) in _IMAGE_EXTS


def _unescape(url: str) -> str:
    return html.unescape(url or "").strip()


def _preview_image(data: dict[str, Any]) -> tuple[str, int | None, int | None] | None:
    images = ((data.get("preview") or {}).get("images") or [])
    if not images or not isinstance(images[0], dict):
        return None
    image = images[0]
    resolutions = [item for item in (image.get("resolutions") or []) if isinstance(item, dict)]
    chosen: dict[str, Any] | None = None
    for item in resolutions:
        width = as_int(item.get("width")) or 0
        if width >= 320:
            chosen = item
            break
    if chosen is None and resolutions:
        chosen = resolutions[-1]
    if chosen is None and isinstance(image.get("source"), dict):
        chosen = image["source"]
    if not chosen:
        return None
    url = _unescape(str(chosen.get("url") or ""))
    if not is_direct_image_url(url):
        return None
    return url, as_int(chosen.get("width")), as_int(chosen.get("height"))


def _gallery_image(data: dict[str, Any]) -> tuple[str, int | None, int | None] | None:
    meta = data.get("media_metadata") or {}
    if not isinstance(meta, dict):
        return None
    order = []
    gallery = data.get("gallery_data") or {}
    if isinstance(gallery, dict):
        for item in gallery.get("items") or []:
            if isinstance(item, dict) and item.get("media_id"):
                order.append(str(item["media_id"]))
    media_ids = order or [str(key) for key in meta.keys()]
    for media_id in media_ids:
        info = meta.get(media_id) or {}
        if not isinstance(info, dict):
            continue
        kind = info.get("e")
        if kind not in {None, "Image", "AnimatedImage"}:
            continue
        mime = str(info.get("m") or "")
        if mime and not mime.startswith("image/"):
            continue
        source = info.get("s") or {}
        if not isinstance(source, dict):
            continue
        url = _unescape(str(source.get("u") or source.get("gif") or ""))
        if not is_direct_image_url(url):
            continue
        return url, as_int(source.get("x")), as_int(source.get("y"))
    return None


def parse_post(data: dict[str, Any], query: str) -> dict[str, Any] | None:
    """从一条 t3 帖子里抽出图片。视频、文字帖、成人帖都丢掉。"""
    if not isinstance(data, dict):
        return None
    if data.get("over_18") or data.get("is_video") or data.get("is_self"):
        return None
    thumbnail = str(data.get("thumbnail") or "").lower()
    if thumbnail in {"nsfw", "spoiler"}:
        return None
    post_id = str(data.get("id") or "").strip()
    if not post_id:
        return None

    direct = _unescape(str(data.get("url_overridden_by_dest") or data.get("url") or ""))
    if _ext(direct) in {"mp4", "webm", "gifv", "m3u8"} or _host(direct) == "v.redd.it":
        return None
    width: int | None = None
    height: int | None = None
    image_url = ""
    if data.get("is_gallery"):
        gallery = _gallery_image(data)
        if not gallery:
            return None
        image_url, width, height = gallery
    elif is_direct_image_url(direct):
        image_url = direct
    elif data.get("post_hint") == "image":
        preview = _preview_image(data)
        if not preview:
            return None
        image_url, width, height = preview
    else:
        return None

    preview = _preview_image(data)
    preview_url = image_url
    if preview and is_direct_image_url(preview[0]):
        preview_url = preview[0]
        if width is None:
            width, height = preview[1], preview[2]

    permalink = str(data.get("permalink") or "")
    if permalink.startswith("/"):
        page_url = f"https://www.reddit.com{permalink}"
    elif permalink:
        page_url = permalink
    else:
        page_url = f"https://www.reddit.com/comments/{post_id}"

    subreddit = str(data.get("subreddit") or "").strip()
    title = str(data.get("title") or "").strip() or query
    return make_result(
        id=post_id,
        title=title,
        url=image_url,
        preview_url=preview_url,
        page_url=page_url,
        source="reddit",
        source_label="Reddit",
        query=query,
        width=width,
        height=height,
        attribution=f"r/{subreddit}" if subreddit else None,
    )


def parse_listing(payload: dict[str, Any], query: str) -> list[dict[str, Any]]:
    children = ((payload.get("data") or {}).get("children") or []) if isinstance(payload, dict) else []
    items: list[dict[str, Any]] = []
    for child in children:
        if not isinstance(child, dict):
            continue
        post = child.get("data")
        if not isinstance(post, dict):
            continue
        item = parse_post(post, query)
        if item:
            items.append(item)
    return items


async def _pace() -> None:
    global _last_request_at
    now = time.monotonic()
    if _last_request_at and REQUEST_INTERVAL > 0:
        wait = REQUEST_INTERVAL - (now - _last_request_at)
        if wait > 0:
            await asyncio.sleep(wait)
    _last_request_at = time.monotonic()


def _auth_error(status_code: int) -> SourceError:
    if status_code == 429:
        return SourceError("reddit", "Reddit 触发了速率限制，请稍后再试。")
    if status_code in {401, 403}:
        return SourceError(
            "reddit",
            "Reddit 拒绝了访问。请检查 REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET；"
            "在 prefs/apps 里创建的 script 应用还需要填写 REDDIT_USERNAME 和 REDDIT_PASSWORD。"
            "也请确认 User-Agent 是描述性的，而不是浏览器默认值。",
        )
    return SourceError("reddit", f"Reddit 接口返回错误（{status_code}）。")


class RedditSource:
    id = "reddit"
    label = "Reddit"

    def status(self) -> SourceStatus:
        if not reddit_configured():
            return SourceStatus(self.id, self.label, False, reason=REDDIT_SETUP, needs_config=True)
        subs = valid_subreddits()
        if not subs:
            return SourceStatus(
                self.id,
                self.label,
                False,
                reason="REDDIT_SUBREDDITS 里没有合法的版块名。",
                needs_config=True,
            )
        note = None
        has_user = bool(app_config.REDDIT_USERNAME)
        has_password = bool(app_config.REDDIT_PASSWORD)
        if has_user != has_password:
            note = "用户名和密码需要一起填，script 应用才会走密码授权。现在只会使用 client id 和 secret。"
        return SourceStatus(self.id, self.label, True, note=note)

    async def search(self, keywords: KeywordResult, client: httpx.AsyncClient, *, limit: int) -> list[dict]:
        if not reddit_configured():
            raise SourceError(self.id, REDDIT_SETUP)
        subs = valid_subreddits()
        if not subs:
            raise SourceError(self.id, "REDDIT_SUBREDDITS 里没有合法的版块名。")
        queries = [query for query in queries_for_source(keywords, self.id) if query.strip()]
        if not queries:
            return []

        token = await self._access_token(client)
        seen: set[str] = set()
        results: list[dict] = []
        multi = "+".join(subs)
        for query in queries:
            await _pace()
            response = await client.get(
                SEARCH_URL.format(subs=multi),
                params={
                    "q": query,
                    "restrict_sr": "true",
                    "include_over_18": "false",
                    "sort": "relevance",
                    "t": "all",
                    "type": "link",
                    "limit": str(min(25, max(limit, 5))),
                    "raw_json": "1",
                },
                headers={
                    "Authorization": f"Bearer {token}",
                    "User-Agent": user_agent(),
                },
                timeout=15.0,
                follow_redirects=False,
            )
            if response.status_code in {401, 403, 429}:
                if response.status_code == 401:
                    clear_token_cache()
                raise _auth_error(response.status_code)
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise SourceError(self.id, "Reddit 返回了无法解析的数据。") from exc
            for item in parse_listing(payload, query):
                if item["id"] in seen:
                    continue
                seen.add(item["id"])
                results.append(item)
                if len(results) >= limit:
                    return results
        return results

    async def _access_token(self, client: httpx.AsyncClient) -> str:
        global _token, _token_expiry
        now = time.monotonic()
        if _token and now < _token_expiry:
            return _token

        username = app_config.REDDIT_USERNAME
        password = app_config.REDDIT_PASSWORD
        if username and password:
            form = {
                "grant_type": "password",
                "username": username,
                "password": password,
            }
        else:
            form = {"grant_type": "client_credentials"}

        await _pace()
        response = await client.post(
            TOKEN_URL,
            data=form,
            auth=(app_config.REDDIT_CLIENT_ID, app_config.REDDIT_CLIENT_SECRET),
            headers={"User-Agent": user_agent()},
            timeout=15.0,
            follow_redirects=False,
        )
        if response.status_code in {401, 403, 429}:
            raise _auth_error(response.status_code)
        response.raise_for_status()
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceError(self.id, "Reddit 没有返回 access token。") from exc
        if not isinstance(payload, dict) or not payload.get("access_token"):
            raise SourceError(self.id, "Reddit 没有返回 access token。")
        expires = as_int(payload.get("expires_in")) or 3600
        _token = str(payload["access_token"])
        _token_expiry = time.monotonic() + max(30, expires - 30)
        return _token
