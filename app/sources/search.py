"""把多个图源合成一次搜索。"""

from __future__ import annotations

import asyncio

import httpx

from app.config import MAX_RESULTS, PER_SOURCE_LIMIT
from app.keywords import KeywordResult, queries_for_source
from app.sources.base import (
    AllSourcesFailedError,
    NoSourceAvailableError,
    SourceError,
    UnknownSourceError,
    interleave,
)
from app.sources.fourchan import FourchanSource
from app.sources.giphy import GiphySource
from app.sources.placeholders import WeiboSource, XSource
from app.sources.reddit import RedditSource


def source_catalog() -> list:
    return [
        GiphySource(),
        RedditSource(),
        FourchanSource(),
        XSource(),
        WeiboSource(),
    ]


def list_sources() -> list[dict]:
    return [source.status().as_dict() for source in source_catalog()]


def _friendly(source, exc: Exception) -> str:
    label = getattr(source, "label", "图源")
    if isinstance(exc, SourceError):
        return str(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        return f"{label} 接口返回错误（{exc.response.status_code}），请稍后重试。"
    if isinstance(exc, httpx.HTTPError):
        return f"{label} 搜索时网络出错，请稍后重试。"
    text = str(exc).strip()
    if text and len(text) <= 180:
        return f"{label} 搜索失败：{text}"
    return f"{label} 搜索失败。"


async def search_memes(
    keywords: KeywordResult,
    client: httpx.AsyncClient,
    source_ids: list[str] | None = None,
) -> dict:
    catalog = source_catalog()
    by_id = {source.id: source for source in catalog}

    if source_ids is None:
        chosen = list(catalog)
    else:
        normalized: list[str] = []
        for raw in source_ids:
            source_id = (raw or "").strip().lower()
            if source_id and source_id not in normalized:
                normalized.append(source_id)
        if not normalized:
            raise UnknownSourceError("请至少选择一个图源。")
        unknown = [source_id for source_id in normalized if source_id not in by_id]
        if unknown:
            known = "、".join(by_id)
            raise UnknownSourceError(f"未知图源：{'、'.join(unknown)}。可选：{known}。")
        chosen = [by_id[source_id] for source_id in normalized]

    available = []
    warnings: list[dict[str, str]] = []
    for source in chosen:
        status = source.status()
        if status.available:
            available.append(source)
            continue
        warnings.append({"source": source.id, "message": status.reason or f"{source.label} 暂不可用。"})

    if not available:
        detail = " ".join(item["message"] for item in warnings).strip() or "没有可用的图源。"
        raise NoSourceAvailableError(detail)

    per_limit = MAX_RESULTS if len(available) == 1 else PER_SOURCE_LIMIT

    async def run(source):
        try:
            items = await source.search(keywords, client, limit=per_limit)
            return source, items or [], None
        except Exception as exc:
            return source, [], _friendly(source, exc)

    finished = await asyncio.gather(*(run(source) for source in available))
    groups: list[list[dict]] = []
    sources_used: list[str] = []
    queries_by_source: dict[str, list[str]] = {}
    failures: list[str] = []
    labels = {source.id: source.label for source in catalog}

    for source, items, error in finished:
        queries_by_source[source.id] = queries_for_source(keywords, source.id)
        if error:
            failures.append(error)
            warnings.append({"source": source.id, "message": error})
            continue
        for item in items:
            source_id = str(item.get("source") or source.id)
            item["source"] = source_id
            item["source_label"] = item.get("source_label") or labels.get(source_id, source.label)
        groups.append(items)
        sources_used.append(source.id)

    if not groups and failures:
        raise AllSourcesFailedError(" ".join(failures))

    return {
        "results": interleave(groups, MAX_RESULTS),
        "warnings": warnings,
        "sources_used": sources_used,
        "queries_by_source": queries_by_source,
    }
