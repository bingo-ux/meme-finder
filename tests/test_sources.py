import asyncio

import httpx
import pytest

from app.keywords import KeywordResult
from app.sources.base import AllSourcesFailedError, NoSourceAvailableError, SourceError, UnknownSourceError, interleave
from app.sources.placeholders import WeiboSource, XSource
from app.sources.search import search_memes


def _item(source, source_id, index):
    return {
        "id": f"{source_id}-{index}",
        "title": f"{source} {index}",
        "url": "https://media.giphy.com/x.gif" if source_id == "giphy" else "https://i.4cdn.org/wsg/1.gif",
        "preview_url": "https://media.giphy.com/x.gif",
        "page_url": "https://example.invalid/post",
        "source": source_id,
        "query": "monday",
    }


def test_interleave_alternates_sources_and_dedupes():
    groups = [
        [_item("Giphy", "giphy", 1), _item("Giphy", "giphy", 1), _item("Giphy", "giphy", 2)],
        [_item("4chan", "4chan", 1)],
    ]
    mixed = interleave(groups, limit=10)
    assert [item["id"] for item in mixed] == ["giphy-1", "4chan-1", "giphy-2"]


def test_placeholders_never_search():
    assert XSource().status().available is False
    assert "付费" in XSource().status().reason
    assert WeiboSource().status().available is False
    assert "审核" in WeiboSource().status().reason


def test_search_merges_available_sources_and_warns(monkeypatch):
    monkeypatch.setattr("app.giphy.GIPHY_API_KEY", "test-key")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_ID", "")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_SECRET", "")

    async def fake_giphy(self, keywords, client, *, limit):
        return [_item("Giphy", "giphy", 1), _item("Giphy", "giphy", 2)]

    async def fake_chan(self, keywords, client, *, limit):
        return [_item("4chan", "4chan", 1)]

    monkeypatch.setattr("app.sources.giphy.GiphySource.search", fake_giphy)
    monkeypatch.setattr("app.sources.fourchan.FourchanSource.search", fake_chan)

    keywords = KeywordResult(queries=["monday blues"], keywords_en=["monday blues"], keywords_zh=["周一"])
    outcome = asyncio.run(search_memes(keywords, client=None, source_ids=["giphy", "reddit", "4chan", "x"]))
    assert [item["id"] for item in outcome["results"]] == ["giphy-1", "4chan-1", "giphy-2"]
    assert outcome["results"][0]["source_label"] == "Giphy"
    assert outcome["results"][1]["source_label"] == "4chan"
    assert outcome["sources_used"] == ["giphy", "4chan"]
    warned = {item["source"] for item in outcome["warnings"]}
    assert warned == {"reddit", "x"}
    assert "4chan" in outcome["queries_by_source"]


def test_single_configured_source_still_searches(monkeypatch):
    monkeypatch.setattr("app.giphy.GIPHY_API_KEY", "")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_ID", "")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_SECRET", "")

    async def fake_chan(self, keywords, client, *, limit):
        assert limit == 24
        return [_item("4chan", "4chan", 1)]

    monkeypatch.setattr("app.sources.fourchan.FourchanSource.search", fake_chan)
    keywords = KeywordResult(queries=["cat"], keywords_en=["cat"])
    outcome = asyncio.run(search_memes(keywords, client=None, source_ids=None))
    assert outcome["sources_used"] == ["4chan"]
    assert outcome["results"][0]["source"] == "4chan"


def test_no_available_source_raises(monkeypatch):
    monkeypatch.setattr("app.giphy.GIPHY_API_KEY", "")
    keywords = KeywordResult(queries=["cat"], keywords_en=["cat"])
    with pytest.raises(NoSourceAvailableError) as caught:
        asyncio.run(search_memes(keywords, client=None, source_ids=["giphy"]))
    assert "GIPHY_API_KEY" in str(caught.value)


def test_unknown_and_empty_sources_raise():
    keywords = KeywordResult(queries=["cat"], keywords_en=["cat"])
    with pytest.raises(UnknownSourceError):
        asyncio.run(search_memes(keywords, client=None, source_ids=["tumblr"]))
    with pytest.raises(UnknownSourceError):
        asyncio.run(search_memes(keywords, client=None, source_ids=[" ", ""]))


def test_partial_failure_keeps_other_results(monkeypatch):
    monkeypatch.setattr("app.giphy.GIPHY_API_KEY", "test-key")

    async def fake_giphy(self, keywords, client, *, limit):
        return [_item("Giphy", "giphy", 1)]

    async def boom(self, keywords, client, *, limit):
        request = httpx.Request("GET", "https://a.4cdn.org/wsg/catalog.json")
        response = httpx.Response(503, request=request)
        raise httpx.HTTPStatusError("nope", request=request, response=response)

    monkeypatch.setattr("app.sources.giphy.GiphySource.search", fake_giphy)
    monkeypatch.setattr("app.sources.fourchan.FourchanSource.search", boom)
    keywords = KeywordResult(queries=["cat"], keywords_en=["cat"])
    outcome = asyncio.run(search_memes(keywords, client=None, source_ids=["giphy", "4chan"]))
    assert [item["id"] for item in outcome["results"]] == ["giphy-1"]
    assert any(item["source"] == "4chan" and "503" in item["message"] for item in outcome["warnings"])


def test_all_sources_failing_raises(monkeypatch):
    monkeypatch.setattr("app.giphy.GIPHY_API_KEY", "test-key")

    async def boom(self, keywords, client, *, limit):
        raise SourceError(self.id, f"{self.label} 挂了")

    monkeypatch.setattr("app.sources.giphy.GiphySource.search", boom)
    monkeypatch.setattr("app.sources.fourchan.FourchanSource.search", boom)
    keywords = KeywordResult(queries=["cat"], keywords_en=["cat"])
    with pytest.raises(AllSourcesFailedError) as caught:
        asyncio.run(search_memes(keywords, client=None, source_ids=["giphy", "4chan"]))
    assert "Giphy" in str(caught.value)
    assert "4chan" in str(caught.value)
