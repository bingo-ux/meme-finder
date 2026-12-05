"""梗图助手 API 与静态页面。"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import __version__
from app.config import GIPHY_RATING, LLM_API_BASE, LLM_MODEL
from app.download import is_allowed_download_url
from app.giphy import has_giphy_key
from app.keywords import extract_keywords, has_llm_key
from app.sources.base import AllSourcesFailedError, NoSourceAvailableError, UnknownSourceError
from app.sources.reddit import reddit_configured
from app.sources.search import list_sources, search_memes

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
_IMAGE_EXTS = {".gif", ".jpg", ".jpeg", ".png", ".webp"}

app = FastAPI(
    title="梗图助手",
    description="根据心情或场景描述，从 Giphy、Reddit、4chan 等图源查找梗图。",
    version=__version__,
)


class SearchRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=200, description="心情或场景描述")
    sources: list[str] | None = Field(default=None, max_length=8, description="要搜索的图源 id，缺省则搜全部可用图源")


@app.get("/api/health")
async def health() -> dict:
    return {
        "ok": True,
        "version": __version__,
        "giphy_configured": has_giphy_key(),
        "reddit_configured": reddit_configured(),
        "llm_configured": has_llm_key(),
        "llm_model": LLM_MODEL if has_llm_key() else None,
        "llm_base": LLM_API_BASE if has_llm_key() else None,
        "giphy_rating": GIPHY_RATING,
        "sources": list_sources(),
    }


@app.post("/api/search")
async def search(req: SearchRequest) -> dict:
    prompt = req.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="请先输入心情或场景。")

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        keywords = await extract_keywords(prompt, client)
        try:
            outcome = await search_memes(keywords, client, req.sources)
        except UnknownSourceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except NoSourceAvailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AllSourcesFailedError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "prompt": prompt,
        "queries": keywords.queries,
        "keywords_zh": keywords.keywords_zh,
        "keywords_en": keywords.keywords_en,
        "llm_used": keywords.llm_used,
        "keyword_source": keywords.source,
        "sources_used": outcome["sources_used"],
        "queries_by_source": outcome["queries_by_source"],
        "warnings": outcome["warnings"],
        "results": outcome["results"],
    }


def _safe_filename(filename: str, url: str) -> str:
    safe_name = Path(filename).name or "meme"
    safe_name = safe_name.replace('"', "").replace("\\", "").replace("\r", "").replace("\n", "").strip()
    if not safe_name:
        safe_name = "meme"
    if "." not in safe_name:
        ext = Path(urlparse(url).path).suffix.lower()
        if ext not in _IMAGE_EXTS:
            ext = ".gif"
        safe_name += ext
    return safe_name


@app.get("/api/download")
async def download(url: str = Query(..., min_length=8), filename: str = "meme.gif"):
    """把图片转到本地下载，避免浏览器跨域拦截。只允许已接入图源的图片 CDN。"""
    if not is_allowed_download_url(url):
        raise HTTPException(status_code=400, detail="只能下载来自 Giphy、Reddit 或 4chan 的图片。")

    safe_name = _safe_filename(filename, url)

    try:
        client = httpx.AsyncClient(timeout=20.0, follow_redirects=True)
        req = client.build_request("GET", url)
        resp = await client.send(req, stream=True)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"下载失败：{exc}") from exc

    if resp.status_code >= 400:
        await resp.aclose()
        await client.aclose()
        raise HTTPException(status_code=502, detail="下载失败，远端返回错误。")

    content_type = resp.headers.get("content-type", "application/octet-stream")

    async def stream():
        try:
            async for chunk in resp.aiter_bytes():
                yield chunk
        finally:
            await resp.aclose()
            await client.aclose()

    return StreamingResponse(
        stream(),
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
