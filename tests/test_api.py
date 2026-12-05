from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.keywords import KeywordResult


client = TestClient(app)

MOCK_ITEMS = [
    {
        "id": "abc123",
        "title": "Monday Mood GIF",
        "url": "https://media.giphy.com/media/abc123/giphy.gif",
        "preview_url": "https://media.giphy.com/media/abc123/200w.gif",
        "width": 200,
        "height": 150,
        "page_url": "https://giphy.com/gifs/abc123",
        "source": "giphy",
        "query": "monday blues",
    }
]


def test_health_without_keys():
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert "giphy_configured" in data
    assert "llm_configured" in data


def test_frontend_is_served():
    res = client.get("/")
    assert res.status_code == 200
    assert "梗图助手" in res.text
    assert "/app.js" in res.text


def test_search_rejects_empty():
    res = client.post("/api/search", json={"prompt": "   "})
    assert res.status_code == 422 or res.status_code == 400


def test_health_lists_sources(monkeypatch):
    import app.giphy as giphy

    monkeypatch.setattr(giphy, "GIPHY_API_KEY", "")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_ID", "")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_SECRET", "")
    monkeypatch.setattr("app.config.FOURCHAN_BOARDS", ("wsg", "wsr"))

    res = client.get("/api/health")
    assert res.status_code == 200
    sources = {item["id"]: item for item in res.json()["sources"]}
    assert set(sources) == {"giphy", "reddit", "4chan", "x", "weibo"}
    assert sources["giphy"]["available"] is False
    assert sources["giphy"]["needs_config"] is True
    assert "GIPHY_API_KEY" in sources["giphy"]["reason"]
    assert sources["reddit"]["available"] is False
    assert sources["reddit"]["needs_config"] is True
    assert sources["4chan"]["available"] is True
    assert sources["x"]["available"] is False
    assert "付费" in sources["x"]["reason"]
    assert sources["weibo"]["available"] is False
    assert "审核" in sources["weibo"]["reason"]


def test_search_without_giphy_key_uses_fallback_keywords_and_returns_503(monkeypatch):
    import app.giphy as giphy
    import app.keywords as keywords

    monkeypatch.setattr(giphy, "GIPHY_API_KEY", "")
    monkeypatch.setattr(keywords, "LLM_API_KEY", "")

    res = client.post("/api/search", json={"prompt": "周一上班，生无可恋", "sources": ["giphy"]})
    assert res.status_code == 503
    assert "GIPHY_API_KEY" in res.json()["detail"]


def test_search_with_mocked_giphy_uses_keyword_fallback(monkeypatch):
    import app.giphy as giphy
    import app.keywords as keywords

    monkeypatch.setattr(giphy, "GIPHY_API_KEY", "test-key")
    monkeypatch.setattr(keywords, "LLM_API_KEY", "")

    async def fake_search(self, keywords, client, *, limit):
        assert keywords.queries, "fallback should produce queries"
        assert any("周一" in q or "monday" in q.lower() or "上班" in q or "生无可恋" in q for q in keywords.queries)
        return MOCK_ITEMS

    monkeypatch.setattr("app.sources.giphy.GiphySource.search", fake_search)
    res = client.post("/api/search", json={"prompt": "周一上班，生无可恋", "sources": ["giphy"]})

    assert res.status_code == 200
    data = res.json()
    assert data["llm_used"] is False
    assert data["keyword_source"] == "fallback"
    assert data["results"][0]["id"] == "abc123"
    assert data["results"][0]["source_label"] == "Giphy"
    assert data["sources_used"] == ["giphy"]
    assert data["queries"]


def test_search_llm_failure_falls_back(monkeypatch):
    import app.giphy as giphy
    import app.keywords as keywords

    monkeypatch.setattr(giphy, "GIPHY_API_KEY", "test-key")
    monkeypatch.setattr(keywords, "LLM_API_KEY", "sk-test-not-real")

    async def boom(prompt, client=None):
        raise RuntimeError("LLM down")

    with (
        patch("app.keywords._llm_keywords", side_effect=boom),
        patch("app.sources.giphy.GiphySource.search", new=AsyncMock(return_value=MOCK_ITEMS)),
    ):
        res = client.post("/api/search", json={"prompt": "开心", "sources": ["giphy"]})

    assert res.status_code == 200
    data = res.json()
    assert data["llm_used"] is False
    assert data["keyword_source"] == "llm_fallback"
    assert data["results"]


def test_search_can_mix_sources_and_skip_unconfigured(monkeypatch):
    import app.giphy as giphy
    import app.keywords as keywords

    monkeypatch.setattr(giphy, "GIPHY_API_KEY", "test-key")
    monkeypatch.setattr(keywords, "LLM_API_KEY", "")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_ID", "")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_SECRET", "")

    async def fake_giphy(self, keywords, client, *, limit):
        return MOCK_ITEMS

    async def fake_chan(self, keywords, client, *, limit):
        return [
            {
                "id": "wsg-1",
                "title": "Monday",
                "url": "https://i.4cdn.org/wsg/1.gif",
                "preview_url": "https://i.4cdn.org/wsg/1s.jpg",
                "page_url": "https://boards.4chan.org/wsg/thread/1",
                "source": "4chan",
                "query": "monday",
                "attribution": "/wsg/",
            }
        ]

    monkeypatch.setattr("app.sources.giphy.GiphySource.search", fake_giphy)
    monkeypatch.setattr("app.sources.fourchan.FourchanSource.search", fake_chan)

    res = client.post(
        "/api/search",
        json={"prompt": "周一上班，生无可恋", "sources": ["giphy", "4chan", "reddit", "x"]},
    )
    assert res.status_code == 200
    data = res.json()
    assert [item["source"] for item in data["results"]] == ["giphy", "4chan"]
    assert [item["source_label"] for item in data["results"]] == ["Giphy", "4chan"]
    warned = {item["source"] for item in data["warnings"]}
    assert "reddit" in warned
    assert "x" in warned


def test_placeholder_sources_do_not_search(monkeypatch):
    import app.keywords as keywords

    monkeypatch.setattr(keywords, "LLM_API_KEY", "")
    res = client.post("/api/search", json={"prompt": "开心", "sources": ["x", "weibo"]})
    assert res.status_code == 503
    detail = res.json()["detail"]
    assert "付费" in detail
    assert "审核" in detail


def test_unknown_source_is_rejected(monkeypatch):
    import app.keywords as keywords

    monkeypatch.setattr(keywords, "LLM_API_KEY", "")
    res = client.post("/api/search", json={"prompt": "开心", "sources": ["tumblr"]})
    assert res.status_code == 400
    assert "tumblr" in res.json()["detail"]


def test_download_rejects_non_giphy_url():
    res = client.get("/api/download", params={"url": "https://example.com/secret.gif"})
    assert res.status_code == 400
    assert "Giphy" in res.json()["detail"]


def test_download_rejects_reddit_and_4chan_html_pages():
    for url in (
        "https://www.reddit.com/r/memes/comments/abc/title",
        "https://boards.4chan.org/b/thread/1",
    ):
        res = client.get("/api/download", params={"url": url})
        assert res.status_code == 400
