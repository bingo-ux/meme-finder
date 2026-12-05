"""从环境变量读取配置。没有 .env 也能启动，只是对应功能会降级。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from app.source_defaults import DEFAULT_FOURCHAN_BOARDS, DEFAULT_REDDIT_SUBREDDITS

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _get(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _csv(name: str, default: str) -> tuple[str, ...]:
    raw = _get(name, default)
    items: list[str] = []
    for part in raw.split(","):
        item = part.strip()
        if item:
            items.append(item)
    return tuple(items)


GIPHY_API_KEY = _get("GIPHY_API_KEY")
GIPHY_RATING = _get("GIPHY_RATING", "pg-13") or "pg-13"
LLM_API_KEY = _get("LLM_API_KEY")
LLM_API_BASE = _get("LLM_API_BASE", "https://api.deepseek.com") or "https://api.deepseek.com"
LLM_MODEL = _get("LLM_MODEL", "deepseek-chat") or "deepseek-chat"

# Reddit 官方 OAuth。只有 client id + secret 时走 client_credentials；
# 同时填了用户名和密码则走 script 应用的 password grant。
REDDIT_CLIENT_ID = _get("REDDIT_CLIENT_ID")
REDDIT_CLIENT_SECRET = _get("REDDIT_CLIENT_SECRET")
REDDIT_USERNAME = _get("REDDIT_USERNAME")
REDDIT_PASSWORD = _get("REDDIT_PASSWORD")
REDDIT_USER_AGENT = _get("REDDIT_USER_AGENT")
REDDIT_SUBREDDITS = _csv("REDDIT_SUBREDDITS", ",".join(DEFAULT_REDDIT_SUBREDDITS))

# 4chan 不需要 key。默认只有工作安全的 /wsg/、/wsr/。
FOURCHAN_BOARDS = _csv("FOURCHAN_BOARDS", ",".join(DEFAULT_FOURCHAN_BOARDS))

# 单次搜索合并后的最多结果数。多个图源同时搜时，每个图源先各取一部分再轮流合并。
MAX_RESULTS = 24
PER_QUERY_LIMIT = 12
PER_SOURCE_LIMIT = 12
