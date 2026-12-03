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


def test_search_without_giphy_key_uses_fallback_keywords_and_returns_503(monkeypatch):
    import app.giphy as giphy
    import app.keywords as keywords

    monkeypatch.setattr(giphy, "GIPHY_API_KEY", "")
    monkeypatch.setattr(keywords, "LLM_API_KEY", "")

    res = client.post("/api/search", json={"prompt": "周一上班，生无可恋"})
    assert res.status_code == 503
    assert "GIPHY_API_KEY" in res.json()["detail"]


def test_search_with_mocked_giphy_uses_keyword_fallback(monkeypatch):
    import app.keywords as keywords

    monkeypatch.setattr(keywords, "LLM_API_KEY", "")

    async def fake_search(queries, client, **kwargs):
        assert queries, "fallback should produce queries"
        assert any("周一" in q or "monday" in q.lower() or "上班" in q or "生无可恋" in q for q in queries)
        return MOCK_ITEMS

    with patch("app.main.search_giphy", side_effect=fake_search):
        res = client.post("/api/search", json={"prompt": "周一上班，生无可恋"})

    assert res.status_code == 200
    data = res.json()
    assert data["llm_used"] is False
    assert data["keyword_source"] == "fallback"
    assert data["results"][0]["id"] == "abc123"
    assert data["queries"]


def test_search_llm_failure_falls_back(monkeypatch):
    import app.keywords as keywords

    monkeypatch.setattr(keywords, "LLM_API_KEY", "sk-test-not-real")

    async def boom(prompt, client=None):
        raise RuntimeError("LLM down")

    with (
        patch("app.keywords._llm_keywords", side_effect=boom),
        patch("app.main.search_giphy", new=AsyncMock(return_value=MOCK_ITEMS)),
    ):
        res = client.post("/api/search", json={"prompt": "开心"})

    assert res.status_code == 200
    data = res.json()
    assert data["llm_used"] is False
    assert data["keyword_source"] == "llm_fallback"
    assert data["results"]


def test_download_rejects_non_giphy_url():
    res = client.get("/api/download", params={"url": "https://example.com/secret.gif"})
    assert res.status_code == 400
    assert "Giphy" in res.json()["detail"]
