"""从环境变量读取配置。没有 .env 也能启动，只是对应功能会降级。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _get(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


GIPHY_API_KEY = _get("GIPHY_API_KEY")
GIPHY_RATING = _get("GIPHY_RATING", "pg-13") or "pg-13"
LLM_API_KEY = _get("LLM_API_KEY")
LLM_API_BASE = _get("LLM_API_BASE", "https://api.deepseek.com") or "https://api.deepseek.com"
LLM_MODEL = _get("LLM_MODEL", "deepseek-chat") or "deepseek-chat"

# 单次搜索合并后的最多结果数
MAX_RESULTS = 24
PER_QUERY_LIMIT = 12
