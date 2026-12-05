import asyncio

import pytest

from app.keywords import KeywordResult
from app.sources.fourchan import (
    ALLOWED_BOARDS,
    BLOCKED_BOARDS,
    DEFAULT_BOARDS,
    FourchanSource,
    matching_query,
    parse_catalog,
    reset_pace,
    resolve_boards,
)


CATALOG = [
    {
        "page": 1,
        "threads": [
            {
                "no": 10,
                "sticky": 1,
                "sub": "Monday blues sticky",
                "com": "rules",
                "tim": 1000,
                "ext": ".gif",
                "filename": "rules",
                "w": 200,
                "h": 200,
                "tn_w": 125,
                "tn_h": 125,
            },
            {
                "no": 11,
                "sub": "Monday blues again",
                "com": "don't want to <b>work</b>",
                "tim": 1100,
                "ext": ".gif",
                "filename": "office",
                "w": 300,
                "h": 200,
                "tn_w": 125,
                "tn_h": 83,
                "semantic_url": "monday-blues-again",
                "last_replies": [
                    {
                        "no": 12,
                        "resto": 11,
                        "com": "same",
                        "tim": 1200,
                        "ext": ".jpg",
                        "filename": "reply",
                        "w": 400,
                        "h": 300,
                        "tn_w": 125,
                        "tn_h": 94,
                    },
                    {
                        "no": 13,
                        "resto": 11,
                        "com": "not this porn one",
                        "tim": 1300,
                        "ext": ".jpg",
                        "filename": "nope",
                        "w": 100,
                        "h": 100,
                    },
                ],
            },
            {
                "no": 14,
                "sub": "Monday blues but a video",
                "com": "work",
                "tim": 1400,
                "ext": ".mp4",
                "filename": "clip",
                "w": 640,
                "h": 480,
            },
            {
                "no": 15,
                "sub": "Monday blues spoiler",
                "com": "work",
                "tim": 1500,
                "ext": ".png",
                "spoiler": 1,
                "filename": "hidden",
                "w": 100,
                "h": 100,
            },
            {
                "no": 16,
                "sub": "cute cats",
                "com": "aww",
                "tim": 1600,
                "ext": ".jpg",
                "filename": "cat",
                "w": 200,
                "h": 200,
            },
            {
                "no": 17,
                "sub": "worksafe requests",
                "com": "general",
                "tim": 1700,
                "ext": ".jpg",
                "filename": "welcome",
                "w": 200,
                "h": 200,
            },
        ],
    }
]


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError(f"unexpected status {self.status_code}")


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    async def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse(self.payload)


@pytest.fixture(autouse=True)
def _no_wait(monkeypatch):
    reset_pace()
    monkeypatch.setattr("app.sources.fourchan.REQUEST_INTERVAL", 0)
    monkeypatch.setattr("app.config.FOURCHAN_BOARDS", ("wsg", "wsr"))
    yield
    reset_pace()


def test_default_boards_are_conservative():
    assert DEFAULT_BOARDS == ("wsg", "wsr")
    assert set(DEFAULT_BOARDS) <= ALLOWED_BOARDS
    assert ALLOWED_BOARDS.isdisjoint(BLOCKED_BOARDS)
    for banned in ("b", "pol", "gif", "s4s", "r9k", "wg", "h", "hc", "e", "aco", "trash", "soc"):
        assert banned not in DEFAULT_BOARDS
        assert banned not in ALLOWED_BOARDS
        assert banned in BLOCKED_BOARDS


def test_blocked_and_unknown_boards_are_not_searched():
    allowed, rejected = resolve_boards(("b", "pol", "/wg/", "Wsg", "nope", "wsg"))
    assert allowed == ("wsg",)
    assert "b" in rejected
    assert "pol" in rejected
    assert "wg" in rejected
    assert "nope" in rejected


def test_only_blocked_boards_disable_the_source(monkeypatch):
    monkeypatch.setattr("app.config.FOURCHAN_BOARDS", ("b", "pol"))
    status = FourchanSource().status()
    assert status.available is False
    assert "/b/" in status.reason
    assert "/pol/" in status.reason


def test_opt_in_board_is_allowed_and_rejected_boards_are_noted(monkeypatch):
    monkeypatch.setattr("app.config.FOURCHAN_BOARDS", ("wsg", "co", "b"))
    status = FourchanSource().status()
    assert status.available is True
    assert status.note is not None
    assert "/b/" in status.note
    assert "/co/" not in (status.note or "")
    allowed, rejected = resolve_boards()
    assert allowed == ("wsg", "co")
    assert rejected == ("b",)


def test_word_match_does_not_treat_worksafe_as_work():
    assert matching_query("Welcome to worksafe requests", ["work"]) is None
    assert matching_query("I don't want to work on Monday", ["don't want to work"]) == "don't want to work"
    assert matching_query("just monday", ["monday blues"]) == "monday blues"
    assert matching_query("just work today", ["monday work meme"]) is None
    assert matching_query("monday at the office", ["monday work meme"]) == "monday work meme"


def test_parse_catalog_filters_nsfw_video_spoiler_and_unrelated():
    items = parse_catalog(CATALOG, "wsg", ["monday blues", "don't want to work"], limit=10)
    ids = [item["id"] for item in items]
    assert "wsg-10" not in ids  # sticky
    assert "wsg-14" not in ids  # video
    assert "wsg-15" not in ids  # spoiler
    assert "wsg-16" not in ids  # unrelated
    assert "wsg-17" not in ids  # "worksafe" must not match "work"
    assert "wsg-13" not in ids  # nsfw reply
    assert ids[0] == "wsg-11"
    assert "wsg-12" in ids
    opener = items[0]
    assert opener["source"] == "4chan"
    assert opener["source_label"] == "4chan"
    assert opener["attribution"] == "/wsg/"
    assert opener["url"] == "https://i.4cdn.org/wsg/1100.gif"
    assert opener["preview_url"] == "https://i.4cdn.org/wsg/1100s.jpg"
    assert opener["page_url"] == "https://boards.4chan.org/wsg/thread/11"
    reply = next(item for item in items if item["id"] == "wsg-12")
    assert reply["page_url"].endswith("#p12")
    assert "<b>" not in opener["title"]


def test_search_requests_only_allowed_catalogs(monkeypatch):
    monkeypatch.setattr("app.config.FOURCHAN_BOARDS", ("/b/", "wsg", "pol"))
    client = FakeClient(CATALOG)
    keywords = KeywordResult(queries=["monday blues"], keywords_en=["monday blues"])
    items = asyncio.run(FourchanSource().search(keywords, client, limit=5))
    urls = [call[0] for call in client.calls]
    assert urls == ["https://a.4cdn.org/wsg/catalog.json"]
    assert "b" not in urls[0]
    headers = client.calls[0][1]["headers"]
    assert headers["User-Agent"].startswith("meme-finder/")
    assert "Mozilla" not in headers["User-Agent"]
    assert client.calls[0][1]["follow_redirects"] is False
    assert items
    assert all(item["source"] == "4chan" for item in items)
