"""梗图助手 API 与静态页面。"""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import __version__
from app.config import GIPHY_RATING, LLM_API_BASE, LLM_MODEL
from app.giphy import GiphyNotConfigured, has_giphy_key, is_allowed_download_url, search_giphy
from app.keywords import extract_keywords, has_llm_key

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(
    title="梗图助手",
    description="根据心情或场景描述，查找匹配的互联网梗图。",
    version=__version__,
)


class SearchRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=200, description="心情或场景描述")


@app.get("/api/health")
async def health() -> dict:
    return {
        "ok": True,
        "version": __version__,
        "giphy_configured": has_giphy_key(),
        "llm_configured": has_llm_key(),
        "llm_model": LLM_MODEL if has_llm_key() else None,
        "llm_base": LLM_API_BASE if has_llm_key() else None,
        "giphy_rating": GIPHY_RATING,
    }


@app.post("/api/search")
async def search(req: SearchRequest) -> dict:
    prompt = req.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="请先输入心情或场景。")

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        keywords = await extract_keywords(prompt, client)
        try:
            results = await search_giphy(keywords.queries, client)
        except GiphyNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Giphy 接口返回错误（{exc.response.status_code}），请稍后重试或检查 API key。",
            ) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"搜索梗图时网络出错：{exc}") from exc

    return {
        "prompt": prompt,
        "queries": keywords.queries,
        "keywords_zh": keywords.keywords_zh,
        "keywords_en": keywords.keywords_en,
        "llm_used": keywords.llm_used,
        "keyword_source": keywords.source,
        "results": results,
    }


@app.get("/api/download")
async def download(url: str = Query(..., min_length=8), filename: str = "meme.gif"):
    """把 Giphy 图片转到本地下载，避免浏览器跨域拦截。"""
    if not is_allowed_download_url(url):
        raise HTTPException(status_code=400, detail="只能下载来自 Giphy 的图片。")

    safe_name = Path(filename).name or "meme.gif"
    if "." not in safe_name:
        safe_name += ".gif"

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

