import os
import base64
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from .gemini import analyze_image
from .ebay import research

app = FastAPI(title="Bookoff Scanner API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class ResearchRequest(BaseModel):
    image_base64: Optional[str] = None   # base64-encoded image (without data URL prefix)
    mime_type: str = "image/jpeg"
    search_query: Optional[str] = None  # manual override / re-search query


class ResearchResponse(BaseModel):
    product_name_ja: str
    product_name_en: str
    ebay_query: str
    sold: dict
    active_listings: dict
    demand: str
    demand_reason: str
    meta: dict


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

@app.post("/api/research", response_model=ResearchResponse)
async def api_research(req: ResearchRequest):
    gemini_data: dict = {}

    # 1. Gemini Vision (skip if search_query is provided without image)
    if req.image_base64:
        # Strip data URL prefix if present
        img_b64 = req.image_base64
        if "," in img_b64:
            img_b64 = img_b64.split(",", 1)[1]
        try:
            gemini_data = await analyze_image(img_b64, req.mime_type)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise HTTPException(status_code=429, detail="少し待ってから再試行してください（Gemini レート制限）")
            if not req.search_query:
                raise HTTPException(
                    status_code=422,
                    detail=f"商品を認識できませんでした。手動で入力してください: {exc}",
                )
        except Exception as exc:
            if not req.search_query:
                raise HTTPException(
                    status_code=422,
                    detail=f"商品を認識できませんでした。手動で入力してください: {exc}",
                )
            # Fall through with manual query

    # 2. Determine search query
    query = (
        req.search_query
        or gemini_data.get("ebay_search_query", "")
        or gemini_data.get("product_name_en", "")
    )
    if not query:
        raise HTTPException(status_code=422, detail="検索クエリが空です。手動で入力してください。")

    product_name_ja = gemini_data.get("product_name_ja", query)
    product_name_en = gemini_data.get("product_name_en", query)
    category = gemini_data.get("category", "other")

    # 3. eBay research
    try:
        result = await research(
            query=query,
            product_name_ja=product_name_ja,
            product_name_en=product_name_en,
            category=category,
        )
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise HTTPException(status_code=429, detail="少し待ってから再試行してください（eBay レート制限）")
        raise HTTPException(
            status_code=502,
            detail=f"eBayのデータ取得に失敗しました。しばらく待って再試行してください: {exc}",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"eBayのデータ取得に失敗しました。しばらく待って再試行してください: {exc}",
        )

    return result


@app.get("/api/health")
async def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Serve frontend static files
# ---------------------------------------------------------------------------

if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
