import asyncio

import pytest

from app.giphy import is_allowed_download_url, parse_giphy_items, search_giphy, GiphyNotConfigured


SAMPLE = {
    "data": [
        {
            "id": "abc123",
            "title": "Monday Mood GIF",
            "url": "https://giphy.com/gifs/abc123",
            "images": {
                "original": {
                    "url": "https://media.giphy.com/media/abc123/giphy.gif",
                    "width": "400",
                    "height": "300",
                },
                "fixed_width": {
                    "url": "https://media.giphy.com/media/abc123/200w.gif",
                    "width": "200",
                    "height": "150",
                },
            },
        },
        {
            "id": "skip-me",
            "title": "No images",
            "images": {},
        },
    ]
}


def test_parse_giphy_items():
    items = parse_giphy_items(SAMPLE, "monday mood")
    assert len(items) == 1
    item = items[0]
    assert item["id"] == "abc123"
    assert item["preview_url"].endswith("200w.gif")
    assert item["url"].endswith("giphy.gif")
    assert item["source"] == "giphy"
    assert item["width"] == 200
    assert item["page_url"] == "https://giphy.com/gifs/abc123"


def test_download_url_allowlist():
    assert is_allowed_download_url("https://media.giphy.com/media/x/giphy.gif")
    assert is_allowed_download_url("https://media0.giphy.com/media/x/giphy.gif")
    assert is_allowed_download_url("https://i.giphy.com/x.gif")
    assert is_allowed_download_url("https://i.redd.it/abc.jpg")
    assert is_allowed_download_url("https://preview.redd.it/abc.jpg?width=320")
    assert is_allowed_download_url("https://i.imgur.com/abc.gif")
    assert is_allowed_download_url("https://i.4cdn.org/wsg/123.gif")
    assert not is_allowed_download_url("https://evil.example/steal")
    assert not is_allowed_download_url("file:///etc/passwd")
    assert not is_allowed_download_url("https://giphy.com.evil.com/x")
    assert not is_allowed_download_url("https://i.redd.it.evil.com/a.jpg")
    assert not is_allowed_download_url("https://www.reddit.com/r/memes/comments/abc")
    assert not is_allowed_download_url("https://boards.4chan.org/wsg/thread/1")
    assert not is_allowed_download_url("https://a.4cdn.org/wsg/catalog.json")
    assert not is_allowed_download_url("not a url")


def test_search_requires_key(monkeypatch):
    import app.giphy as giphy

    monkeypatch.setattr(giphy, "GIPHY_API_KEY", "")
    with pytest.raises(GiphyNotConfigured):
        asyncio.run(search_giphy(["monday"], client=None))
