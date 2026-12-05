"""4chan 图源。只用公开 JSON API（a.4cdn.org），不需要 key，也不抓网页。

默认只搜官方标记为 worksafe、且主题就是图/GIF 的 /wsg/ 和 /wsr/。
/b/、/pol/、成人版，以及名字像但其实不是 worksafe 的 /wg/，都不会搜。
更多版块只能从 OPT_IN_BOARDS 里显式打开，见 README。
"""

from __future__ import annotations

import asyncio
import html
import re
import time
from typing import Any

import httpx

from app import __version__, config as app_config
from app.keywords import KeywordResult, queries_for_source
from app.source_defaults import DEFAULT_FOURCHAN_BOARDS
from app.sources.base import SourceError, SourceStatus, as_int, make_result

API_ROOT = "https://a.4cdn.org"
USER_AGENT = f"meme-finder/{__version__} (personal local search; uses the public a.4cdn.org JSON API)"

# 4chan 要求大约每秒不超过 1 次请求。
REQUEST_INTERVAL = 1.0

DEFAULT_BOARDS = DEFAULT_FOURCHAN_BOARDS

# 官方 ws_board=1，而且内容和梗图/图片比较接近，允许用户在 FOURCHAN_BOARDS 里额外打开。
OPT_IN_BOARDS = frozenset(
    {
        "co",  # Comics & Cartoons
        "w",  # Anime/Wallpapers
        "c",  # Anime/Cute
        "an",  # Animals & Nature
        "mlp",  # Pony
        "tv",  # Television & Film
        "ck",  # Food & Cooking
        "vp",  # Pokémon
        "mu",  # Music
    }
)

ALLOWED_BOARDS = frozenset(DEFAULT_BOARDS) | OPT_IN_BOARDS

# 成人版、高风险版，以及官方并未标成 worksafe 的 /wg/。即使写进配置也不会请求。
BLOCKED_BOARDS = frozenset(
    {
        "b",
        "pol",
        "s4s",
        "r9k",
        "gif",
        "s",
        "hc",
        "h",
        "d",
        "e",
        "u",
        "aco",
        "r",
        "t",
        "soc",
        "bant",
        "trash",
        "hm",
        "hr",
        "y",
        "wg",
        "int",
        "biz",
        "news",
        "k",
        "vip",
    }
)

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-z0-9']{3,}|[\u4e00-\u9fff]{2,}", re.IGNORECASE)
_BOARD_RE = re.compile(r"^[a-z0-9]{1,8}$")
_NSFW_RE = re.compile(
    r"\b(?:nsfw|porn|porno|hentai|rule\s*34|r34|nudes?|xxx|onlyfans|sex|gore|guro|loli|lolicon|shota)\b"
    r"|色情|裸体|黄图|工口|裸照",
    re.IGNORECASE,
)
_STOP = {
    "meme",
    "memes",
    "gif",
    "gifs",
    "the",
    "and",
    "for",
    "you",
    "your",
    "this",
    "that",
    "with",
    "have",
    "just",
    "about",
    "from",
    "are",
    "was",
    "were",
    "feeling",
    "when",
    "what",
    "how",
    "not",
    "but",
    "its",
    "it's",
}

# 短语里单独出现时太宽，不能靠它们命中。作为唯一关键词时仍然算数。
_GENERIC = {
    "work",
    "want",
    "dont",
    "don't",
    "like",
    "feel",
    "time",
    "good",
    "very",
    "really",
    "need",
    "make",
    "know",
    "think",
    "going",
    "gonna",
    "still",
    "back",
    "home",
    "will",
    "live",
    "inside",
}

_last_request_at = 0.0


def reset_pace() -> None:
    global _last_request_at
    _last_request_at = 0.0


def strip_html(value: str) -> str:
    text = _TAG_RE.sub(" ", value or "")
    text = html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def normalize_board(value: str) -> str:
    board = (value or "").strip().lower()
    board = board.strip("/")
    if board.startswith("board/"):
        board = board[6:]
    return board


def resolve_boards(boards: tuple[str, ...] | None = None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """返回 (会请求的版块, 被拒绝的版块)。拒绝的不会发出请求。"""
    raw = boards if boards is not None else tuple(app_config.FOURCHAN_BOARDS)
    allowed: list[str] = []
    rejected: list[str] = []
    for item in raw:
        board = normalize_board(item)
        if not board:
            continue
        if board in BLOCKED_BOARDS or board not in ALLOWED_BOARDS or not _BOARD_RE.fullmatch(board):
            if board not in rejected:
                rejected.append(board)
            continue
        if board not in allowed:
            allowed.append(board)
    return tuple(allowed), tuple(rejected)


def _tokens(query: str) -> list[str]:
    return [token.lower() for token in _TOKEN_RE.findall(query) if token.lower() not in _STOP]


def _contains(haystack: str, token: str) -> bool:
    if re.fullmatch(r"[a-z0-9']+", token):
        return re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", haystack) is not None
    return token in haystack


def _is_distinctive(token: str) -> bool:
    return len(token) >= 4 and token not in _GENERIC


def matching_query(text: str, queries: list[str]) -> str | None:
    """在很小的目录里做本地匹配。

    一个词的查询要求这个词本身出现。多个词的查询优先看有辨识度的词
    （例如 monday、tired），不要因为短语里夹了 work 就命中 worksafe。
    """
    haystack = strip_html(text).lower()
    if not haystack:
        return None
    best_query: str | None = None
    best_score = 0
    for query in queries:
        tokens = _tokens(query)
        if not tokens:
            continue
        hits = [token for token in tokens if _contains(haystack, token)]
        if not hits:
            continue
        distinctive = [token for token in hits if _is_distinctive(token)]
        if len(tokens) == 1:
            score = 1 if (distinctive or len(hits[0]) >= 4) else 0
        elif distinctive:
            score = len(hits) + 1
        elif len(hits) >= 2:
            score = len(hits)
        else:
            score = 0
        if score > best_score:
            best_query = query
            best_score = score
    return best_query


def _is_nsfw(*parts: str) -> bool:
    blob = " ".join(part for part in parts if part)
    return bool(_NSFW_RE.search(blob))


def _post_image(post: dict[str, Any], board: str, query: str, thread_no: object) -> dict[str, Any] | None:
    if post.get("filedeleted") or post.get("spoiler"):
        return None
    ext = str(post.get("ext") or "").lower()
    tim = post.get("tim")
    number = post.get("no")
    if not tim or number is None or ext not in _IMAGE_EXTS:
        return None
    url = f"https://i.4cdn.org/{board}/{tim}{ext}"
    preview = f"https://i.4cdn.org/{board}/{tim}s.jpg"
    resto = post.get("resto") or 0
    if resto:
        page_url = f"https://boards.4chan.org/{board}/thread/{resto}#p{number}"
    else:
        page_url = f"https://boards.4chan.org/{board}/thread/{thread_no or number}"
    title = strip_html(str(post.get("sub") or "")) or strip_html(str(post.get("com") or ""))
    if not title:
        title = str(post.get("filename") or "").strip()
    return make_result(
        id=f"{board}-{number}",
        title=(title or query)[:140],
        url=url,
        preview_url=preview,
        page_url=page_url,
        source="4chan",
        source_label="4chan",
        query=query,
        width=as_int(post.get("tn_w") or post.get("w")),
        height=as_int(post.get("tn_h") or post.get("h")),
        attribution=f"/{board}/",
    )


def _thread_text(thread: dict[str, Any]) -> str:
    semantic = str(thread.get("semantic_url") or "").replace("_", " ").replace("-", " ")
    return " ".join(
        part
        for part in (
            strip_html(str(thread.get("sub") or "")),
            strip_html(str(thread.get("com") or "")),
            str(thread.get("filename") or ""),
            semantic,
        )
        if part
    )


def parse_catalog(payload: object, board: str, queries: list[str], *, limit: int) -> list[dict[str, Any]]:
    """在目录 JSON 里本地匹配。视频、无图、剧透和疑似 NSFW 的帖子都丢掉。"""
    if not isinstance(payload, list) or not queries:
        return []
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for page in payload:
        if not isinstance(page, dict):
            continue
        for thread in page.get("threads") or []:
            if not isinstance(thread, dict) or thread.get("sticky"):
                continue
            parent_text = _thread_text(thread)
            if _is_nsfw(parent_text):
                continue
            parent_match = matching_query(parent_text, queries)
            reply_images = 0
            posts: list[tuple[dict[str, Any], bool]] = [(thread, False)]
            for reply in thread.get("last_replies") or []:
                if isinstance(reply, dict):
                    posts.append((reply, True))
            for post, is_reply in posts:
                if len(results) >= limit:
                    return results
                if is_reply and reply_images >= 3:
                    break
                reply_text = ""
                if is_reply:
                    reply_text = " ".join(
                        part
                        for part in (
                            strip_html(str(post.get("com") or "")),
                            str(post.get("filename") or ""),
                        )
                        if part
                    )
                    if _is_nsfw(reply_text):
                        continue
                matched = parent_match or matching_query(f"{parent_text} {reply_text}", queries)
                if not matched:
                    continue
                item = _post_image(post, board, matched, thread.get("no"))
                if not item or item["id"] in seen:
                    continue
                seen.add(item["id"])
                results.append(item)
                if is_reply:
                    reply_images += 1
    return results


def _unavailable_reason(rejected: tuple[str, ...]) -> str:
    shown = "、".join(f"/{board}/" for board in rejected) if rejected else "空列表"
    return (
        f"4chan 没有可搜索的版块（已忽略 {shown}）。"
        "默认只搜工作安全的 /wsg/ 和 /wsr/，/b/、/pol/、/wg/ 等不会被搜索。"
    )


async def _pace() -> None:
    global _last_request_at
    now = time.monotonic()
    if _last_request_at and REQUEST_INTERVAL > 0:
        wait = REQUEST_INTERVAL - (now - _last_request_at)
        if wait > 0:
            await asyncio.sleep(wait)
    _last_request_at = time.monotonic()


class FourchanSource:
    id = "4chan"
    label = "4chan"

    def status(self) -> SourceStatus:
        allowed, rejected = resolve_boards()
        if not allowed:
            return SourceStatus(
                self.id,
                self.label,
                False,
                reason=_unavailable_reason(rejected),
                needs_config=False,
            )
        note = None
        if rejected:
            note = "已忽略不允许的版块：" + "、".join(f"/{board}/" for board in rejected)
        return SourceStatus(self.id, self.label, True, note=note)

    async def search(self, keywords: KeywordResult, client: httpx.AsyncClient, *, limit: int) -> list[dict]:
        allowed, _rejected = resolve_boards()
        if not allowed:
            raise SourceError(self.id, _unavailable_reason(_rejected))
        queries = [query for query in queries_for_source(keywords, self.id) if query.strip()]
        if not queries:
            return []

        seen: set[str] = set()
        results: list[dict] = []
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        for board in allowed:
            await _pace()
            response = await client.get(
                f"{API_ROOT}/{board}/catalog.json",
                headers=headers,
                timeout=15.0,
                follow_redirects=False,
            )
            if response.status_code == 404:
                continue
            if response.status_code == 429:
                raise SourceError(self.id, "4chan 触发了速率限制，请稍后再试。")
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise SourceError(self.id, "4chan 返回了无法解析的数据。") from exc
            for item in parse_catalog(payload, board, queries, limit=limit - len(results)):
                if item["id"] in seen:
                    continue
                seen.add(item["id"])
                results.append(item)
                if len(results) >= limit:
                    return results
        return results
