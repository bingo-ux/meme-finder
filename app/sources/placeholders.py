"""尚未接入的图源。

这里只保留和 Giphy / Reddit / 4chan 一样的插件接口，不发起任何请求。
X 的官方搜索是付费 API；微博开放平台的搜索接口需要审核。
不要用抓网页或非官方接口来填这两个空位。
"""

from __future__ import annotations

import httpx

from app.keywords import KeywordResult
from app.sources.base import SourceError, SourceStatus


class XSource:
    id = "x"
    label = "X"
    reason = "X 的官方搜索 API 为付费接口，暂未接入。"

    def status(self) -> SourceStatus:
        return SourceStatus(self.id, self.label, False, reason=self.reason, needs_config=False)

    async def search(self, keywords: KeywordResult, client: httpx.AsyncClient, *, limit: int) -> list[dict]:
        raise SourceError(self.id, self.reason)


class WeiboSource:
    id = "weibo"
    label = "微博"
    reason = "微博开放平台的搜索接口需要审核，暂未接入。"

    def status(self) -> SourceStatus:
        return SourceStatus(self.id, self.label, False, reason=self.reason, needs_config=False)

    async def search(self, keywords: KeywordResult, client: httpx.AsyncClient, *, limit: int) -> list[dict]:
        raise SourceError(self.id, self.reason)
