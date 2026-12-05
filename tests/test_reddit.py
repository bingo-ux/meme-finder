import asyncio

import pytest

from app.keywords import KeywordResult
from app.sources.reddit import (
    RedditSource,
    clear_token_cache,
    parse_listing,
    parse_post,
    reddit_configured,
    valid_subreddits,
)


def _post(**overrides):
    data = {
        "id": "abc123",
        "title": "Monday blues",
        "subreddit": "memes",
        "permalink": "/r/memes/comments/abc123/monday_blues/",
        "url": "https://i.redd.it/abc123.jpg",
        "url_overridden_by_dest": "https://i.redd.it/abc123.jpg",
        "post_hint": "image",
        "over_18": False,
        "is_video": False,
        "is_self": False,
        "thumbnail": "https://b.thumbs.redditmedia.com/x.jpg",
        "preview": {
            "images": [
                {
                    "source": {"url": "https://preview.redd.it/abc123.jpg?width=400&amp;auto=webp", "width": 400, "height": 300},
                    "resolutions": [
                        {"url": "https://preview.redd.it/abc123.jpg?width=320&amp;auto=webp", "width": 320, "height": 240},
                    ],
                }
            ]
        },
    }
    data.update(overrides)
    if "url" in overrides and "url_overridden_by_dest" not in overrides:
        data["url_overridden_by_dest"] = overrides["url"]
    return data


def _listing(*posts):
    return {"data": {"children": [{"kind": "t3", "data": post} for post in posts]}}


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError(f"unexpected status {self.status_code}")


class FakeClient:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    async def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return self.handler("GET", url, kwargs)

    async def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.handler("POST", url, kwargs)


@pytest.fixture(autouse=True)
def _isolated_reddit(monkeypatch):
    clear_token_cache()
    monkeypatch.setattr("app.sources.reddit.REQUEST_INTERVAL", 0)
    monkeypatch.setattr("app.config.REDDIT_CLIENT_ID", "client-id")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr("app.config.REDDIT_USERNAME", "")
    monkeypatch.setattr("app.config.REDDIT_PASSWORD", "")
    monkeypatch.setattr("app.config.REDDIT_USER_AGENT", "")
    monkeypatch.setattr(
        "app.config.REDDIT_SUBREDDITS",
        ("memes", "r/dankmemes", "bad name", "../etc", "memes"),
    )
    yield
    clear_token_cache()


def test_missing_credentials_disable_the_source(monkeypatch):
    monkeypatch.setattr("app.config.REDDIT_CLIENT_ID", "")
    monkeypatch.setattr("app.config.REDDIT_CLIENT_SECRET", "")
    status = RedditSource().status()
    assert reddit_configured() is False
    assert status.available is False
    assert status.needs_config is True
    assert "prefs/apps" in status.reason


def test_valid_subreddits_drop_junk_and_prefixes():
    assert valid_subreddits() == ["memes", "dankmemes"]


def test_parse_listing_keeps_images_and_drops_nsfw_video_and_text():
    items = parse_listing(
        _listing(
            _post(),
            _post(id="nsfw1", over_18=True, url="https://i.redd.it/nsfw.jpg"),
            _post(id="video1", is_video=True, url="https://v.redd.it/video"),
            _post(id="gifv1", url="https://i.imgur.com/abc.gifv", post_hint="rich:video"),
            _post(id="self1", is_self=True, url="https://www.reddit.com/r/memes/comments/self1"),
            _post(
                id="imgur1",
                url="https://i.imgur.com/cat.gif",
                url_overridden_by_dest="https://i.imgur.com/cat.gif",
                subreddit="wholesomememes",
                preview={},
            ),
            _post(id="page1", url="https://example.com/not-an-image", post_hint="link", preview={}),
            _post(
                id="gallery1",
                is_gallery=True,
                url="https://www.reddit.com/gallery/gallery1",
                gallery_data={"items": [{"media_id": "m1"}]},
                media_metadata={
                    "m1": {
                        "e": "Image",
                        "m": "image/jpg",
                        "s": {"u": "https://preview.redd.it/gallery.jpg?width=100&amp;auto=webp", "x": 100, "y": 80},
                    }
                },
            ),
        ),
        "monday blues",
    )
    ids = [item["id"] for item in items]
    assert ids == ["abc123", "imgur1", "gallery1"]
    assert items[0]["source"] == "reddit"
    assert items[0]["source_label"] == "Reddit"
    assert items[0]["attribution"] == "r/memes"
    assert items[0]["url"] == "https://i.redd.it/abc123.jpg"
    assert "amp;" not in items[0]["preview_url"]
    assert items[0]["preview_url"].startswith("https://preview.redd.it/")
    assert items[1]["url"].endswith(".gif")
    assert items[2]["url"].endswith("gallery.jpg?width=100&auto=webp") or "gallery.jpg" in items[2]["url"]
    assert items[2]["page_url"].startswith("https://www.reddit.com/")


def test_spoiler_thumbnail_is_dropped():
    assert parse_post(_post(thumbnail="nsfw"), "monday") is None
    assert parse_post(_post(thumbnail="spoiler"), "monday") is None


def test_search_uses_oauth_and_caches_token():
    listing = _listing(_post())

    def handler(method, url, kwargs):
        if method == "POST":
            assert url == "https://www.reddit.com/api/v1/access_token"
            assert kwargs["data"] == {"grant_type": "client_credentials"}
            assert kwargs["auth"] == ("client-id", "client-secret")
            assert kwargs["follow_redirects"] is False
            assert kwargs["headers"]["User-Agent"].startswith("python:meme-finder:")
            assert "client-secret" not in url
            return FakeResponse({"access_token": "token-1", "expires_in": 3600})
        assert method == "GET"
        assert url.startswith("https://oauth.reddit.com/r/memes+dankmemes/search")
        assert kwargs["params"]["include_over_18"] == "false"
        assert kwargs["params"]["type"] == "link"
        assert kwargs["params"]["q"] == "monday blues"
        assert kwargs["headers"]["Authorization"] == "Bearer token-1"
        assert "python:meme-finder:" in kwargs["headers"]["User-Agent"]
        assert ".json" not in url
        return FakeResponse(listing)

    client = FakeClient(handler)
    keywords = KeywordResult(queries=["monday blues"], keywords_en=["monday blues"])
    source = RedditSource()
    first = asyncio.run(source.search(keywords, client, limit=5))
    second = asyncio.run(source.search(keywords, client, limit=5))

    assert [item["id"] for item in first] == ["abc123"]
    assert second[0]["source_label"] == "Reddit"
    posts = [call for call in client.calls if call[0] == "POST"]
    assert len(posts) == 1


def test_script_app_uses_password_grant(monkeypatch):
    monkeypatch.setattr("app.config.REDDIT_USERNAME", "meme_user")
    monkeypatch.setattr("app.config.REDDIT_PASSWORD", "not-a-real-password")

    def handler(method, url, kwargs):
        if method == "POST":
            assert kwargs["data"]["grant_type"] == "password"
            assert kwargs["data"]["username"] == "meme_user"
            assert kwargs["data"]["password"] == "not-a-real-password"
            assert "not-a-real-password" not in url
            assert kwargs["headers"]["User-Agent"].endswith("(by /u/meme_user)")
            return FakeResponse({"access_token": "token-2", "expires_in": 3600})
        return FakeResponse(_listing())

    client = FakeClient(handler)
    keywords = KeywordResult(queries=["cat"], keywords_en=["cat"])
    asyncio.run(RedditSource().search(keywords, client, limit=3))
