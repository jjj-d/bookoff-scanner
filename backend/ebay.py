import os
import base64
import httpx
from typing import Optional

from .cache import token_cache, fx_cache

EBAY_AUTH_URL = "https://api.ebay.com/identity/v1/oauth2/token"
EBAY_BROWSE_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
EBAY_INSIGHTS_URL = (
    "https://api.ebay.com/buy/marketplace_insights/v1_beta/item_sales/search"
)
FX_URL = "https://open.er-api.com/v6/latest/USD"

# Shipping presets by category (USD)
SHIPPING_PRESETS: dict[str, float] = {
    "electronics": 25.0,
    "game": 15.0,
    "book": 10.0,
    "bag": 20.0,
    "clothing": 15.0,
    "toy": 15.0,
    "other": 20.0,
}

EBAY_FEE_RATE = 0.1325  # 13.25%


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

async def _get_token(client: httpx.AsyncClient) -> str:
    cached = token_cache.get("ebay_token")
    if cached:
        return cached

    client_id = os.getenv("EBAY_CLIENT_ID", "")
    client_secret = os.getenv("EBAY_CLIENT_SECRET", "")
    credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()

    resp = await client.post(
        EBAY_AUTH_URL,
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "client_credentials",
            "scope": "https://api.ebay.com/oauth/api_scope",
        },
        timeout=10.0,
    )
    resp.raise_for_status()
    body = resp.json()
    token = body["access_token"]
    expires_in = int(body.get("expires_in", 7200)) - 60  # safety margin
    token_cache.set("ebay_token", token, expires_in)
    return token


# ---------------------------------------------------------------------------
# FX rate
# ---------------------------------------------------------------------------

async def _get_usd_to_jpy(client: httpx.AsyncClient) -> float:
    cached = fx_cache.get("usd_jpy")
    if cached:
        return cached

    try:
        resp = await client.get(FX_URL, timeout=10.0)
        resp.raise_for_status()
        rate = float(resp.json()["rates"]["JPY"])
    except Exception:
        rate = 150.0  # fallback

    fx_cache.set("usd_jpy", rate, 3600)
    return rate


# ---------------------------------------------------------------------------
# Browse API helpers
# ---------------------------------------------------------------------------

def _parse_price(item: dict) -> Optional[float]:
    try:
        return float(item["price"]["value"])
    except (KeyError, TypeError, ValueError):
        return None


async def _fetch_active_listings(
    client: httpx.AsyncClient, token: str, query: str
) -> dict:
    params = {
        "q": query,
        "filter": "buyingOptions:{FIXED_PRICE},deliveryCountry:US,itemLocationCountry:JP",
        "sort": "-price",
        "limit": "50",
        "fieldgroups": "EXTENDED",
    }
    resp = await client.get(
        EBAY_BROWSE_URL,
        headers={"Authorization": f"Bearer {token}"},
        params=params,
        timeout=10.0,
    )
    resp.raise_for_status()
    data = resp.json()
    items = data.get("itemSummaries", [])
    prices = [p for item in items if (p := _parse_price(item)) is not None]
    if not prices:
        return {"count": 0, "avg_usd": None}
    return {
        "count": len(prices),
        "avg_usd": round(sum(prices) / len(prices), 2),
    }


# ---------------------------------------------------------------------------
# Marketplace Insights (sold items)
# ---------------------------------------------------------------------------

async def _fetch_sold_items(
    client: httpx.AsyncClient, token: str, query: str
) -> Optional[dict]:
    """Try Marketplace Insights API; return None if unavailable (403/404)."""
    params = {
        "q": query,
        "filter": "lastSoldDate:[2025-01-01T00:00:00Z..]",
        "limit": "50",
    }
    try:
        resp = await client.get(
            EBAY_INSIGHTS_URL,
            headers={"Authorization": f"Bearer {token}"},
            params=params,
            timeout=10.0,
        )
        if resp.status_code in (403, 404):
            return None
        resp.raise_for_status()
    except httpx.HTTPStatusError:
        return None

    data = resp.json()
    items = data.get("itemSales", [])
    prices = [p for item in items if (p := _parse_price(item)) is not None]
    if not prices:
        return {"count": 0, "avg_usd": None, "min_usd": None, "max_usd": None}
    return {
        "count": len(prices),
        "avg_usd": round(sum(prices) / len(prices), 2),
        "min_usd": round(min(prices), 2),
        "max_usd": round(max(prices), 2),
    }


async def _fetch_sold_via_browse(
    client: httpx.AsyncClient, token: str, query: str
) -> dict:
    """Fallback: Browse API with soldItems filter."""
    params = {
        "q": query,
        "filter": "buyingOptions:{FIXED_PRICE},itemLocationCountry:JP",
        "sort": "-price",
        "limit": "50",
    }
    try:
        resp = await client.get(
            EBAY_BROWSE_URL,
            headers={"Authorization": f"Bearer {token}"},
            params=params,
            timeout=10.0,
        )
        resp.raise_for_status()
    except Exception:
        return {"count": 0, "avg_usd": None, "min_usd": None, "max_usd": None}

    data = resp.json()
    items = data.get("itemSummaries", [])
    prices = [p for item in items if (p := _parse_price(item)) is not None]
    if not prices:
        return {"count": 0, "avg_usd": None, "min_usd": None, "max_usd": None}
    return {
        "count": len(prices),
        "avg_usd": round(sum(prices) / len(prices), 2),
        "min_usd": round(min(prices), 2),
        "max_usd": round(max(prices), 2),
    }


# ---------------------------------------------------------------------------
# Demand classification
# ---------------------------------------------------------------------------

def _classify_demand(sold_count: int) -> tuple[str, str]:
    if sold_count >= 30:
        return "高", f"直近30日で{sold_count}件落札"
    if sold_count >= 10:
        return "中", f"直近30日で{sold_count}件落札"
    if sold_count == 0:
        return "低", "落札実績が見つかりませんでした"
    return "低", f"直近30日で{sold_count}件落札（少ない）"


# ---------------------------------------------------------------------------
# Main research function
# ---------------------------------------------------------------------------

async def research(
    query: str,
    product_name_ja: str,
    product_name_en: str,
    category: str = "other",
) -> dict:
    async with httpx.AsyncClient() as client:
        token = await _get_token(client)
        usd_to_jpy = await _get_usd_to_jpy(client)

        # Run active listings fetch
        active = await _fetch_active_listings(client, token, query)

        # Try sold items (Insights API → Browse fallback)
        sold = await _fetch_sold_items(client, token, query)
        if sold is None:
            sold = await _fetch_sold_via_browse(client, token, query)

    # Add JPY conversion
    if sold.get("avg_usd") is not None:
        sold["avg_jpy"] = round(sold["avg_usd"] * usd_to_jpy)
    else:
        sold["avg_jpy"] = None

    demand_label, demand_reason = _classify_demand(sold["count"])

    shipping_usd = SHIPPING_PRESETS.get(category, 20.0)

    return {
        "product_name_ja": product_name_ja,
        "product_name_en": product_name_en,
        "ebay_query": query,
        "sold": sold,
        "active_listings": active,
        "demand": demand_label,
        "demand_reason": demand_reason,
        "meta": {
            "usd_to_jpy": usd_to_jpy,
            "ebay_fee_rate": EBAY_FEE_RATE,
            "shipping_usd": shipping_usd,
            "category": category,
        },
    }
