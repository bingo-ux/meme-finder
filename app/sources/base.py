"""图源插件共用的状态、结果和错误。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SourceStatus:
    id: str
    label: str
    available: bool
    reason: str | None = None
    needs_config: bool = False
    note: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "available": self.available,
            "needs_config": self.needs_config,
            "reason": self.reason,
            "note": self.note,
        }


class SourceError(RuntimeError):
    """某个图源搜索失败，消息可以直接给用户看。"""

    def __init__(self, source_id: str, message: str):
        super().__init__(message)
        self.source_id = source_id


class UnknownSourceError(ValueError):
    """请求了不存在的图源 id。"""


class NoSourceAvailableError(RuntimeError):
    """选中的图源全都不可用（缺凭证，或本来就没接入）。"""


class AllSourcesFailedError(RuntimeError):
    """选中的图源都发起了搜索，但全部失败。"""


def make_result(
    *,
    id: str,
    title: str,
    url: str,
    preview_url: str | None,
    page_url: str,
    source: str,
    source_label: str,
    query: str,
    width: int | None = None,
    height: int | None = None,
    attribution: str | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": str(id),
        "title": (title or "").strip() or query or source_label,
        "url": url,
        "preview_url": preview_url or url,
        "width": width,
        "height": height,
        "page_url": page_url,
        "source": source,
        "source_label": source_label,
        "query": query,
    }
    if attribution:
        item["attribution"] = attribution
    return item


def as_int(value: object) -> int | None:
    try:
        return int(value) if value is not None and value != "" else None
    except (TypeError, ValueError):
        return None


def interleave(groups: list[list[dict[str, Any]]], limit: int) -> list[dict[str, Any]]:
    """按图源轮流取结果，避免一个来源占满整页。"""
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    positions = [0] * len(groups)
    while len(out) < limit:
        progressed = False
        for index, group in enumerate(groups):
            while positions[index] < len(group):
                item = group[positions[index]]
                positions[index] += 1
                key = (str(item.get("source") or ""), str(item.get("id") or ""))
                if key in seen:
                    continue
                seen.add(key)
                out.append(item)
                progressed = True
                break
            if len(out) >= limit:
                break
        if not progressed:
            break
    return out
