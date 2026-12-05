"""Giphy 图源。没配 key 时标记为不可用，不发起请求。"""

from __future__ import annotations

import httpx

from app.giphy import GIPHY_NOT_CONFIGURED_MESSAGE, GiphyNotConfigured, has_giphy_key, search_giphy
from app.keywords import KeywordResult, queries_for_source
from app.sources.base import SourceError, SourceStatus


class GiphySource:
    id = "giphy"
    label = "Giphy"

    def status(self) -> SourceStatus:
        if has_giphy_key():
            return SourceStatus(self.id, self.label, True)
        return SourceStatus(
            self.id,
            self.label,
            False,
            reason=GIPHY_NOT_CONFIGURED_MESSAGE,
            needs_config=True,
        )

    async def search(self, keywords: KeywordResult, client: httpx.AsyncClient, *, limit: int) -> list[dict]:
        if not has_giphy_key():
            raise SourceError(self.id, GIPHY_NOT_CONFIGURED_MESSAGE)
        queries = queries_for_source(keywords, self.id)
        try:
            return await search_giphy(queries, client, limit=limit)
        except GiphyNotConfigured as exc:
            raise SourceError(self.id, str(exc)) from exc
