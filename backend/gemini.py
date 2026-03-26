import os
import re
import json
import httpx
from typing import Optional

GEMINI_API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.0-flash:generateContent"
)

PROMPT = """Analyze this product image and return JSON only:
{
  "product_name_ja": "商品名（日本語）",
  "product_name_en": "Product name in English",
  "brand": "Brand name",
  "model_number": "Model number if visible",
  "category": "electronics/game/toy/book/clothing/bag/other",
  "ebay_search_query": "Optimized eBay search query in English",
  "condition_estimate": "Like New/Good/Acceptable"
}
Do not include any text outside JSON."""


def _extract_json(text: str) -> dict:
    """Try to extract JSON from text even if surrounded by markdown code fences."""
    # Strip markdown fences
    text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
    text = re.sub(r"```\s*$", "", text.strip(), flags=re.MULTILINE)
    # Find first {...} block
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError("No JSON object found in Gemini response")


async def analyze_image(image_base64: str, mime_type: str = "image/jpeg") -> dict:
    """Send image to Gemini Vision and return parsed product info."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": PROMPT},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": image_base64,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 512,
        },
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            GEMINI_API_URL,
            params={"key": api_key},
            json=payload,
        )
        resp.raise_for_status()

    data = resp.json()
    try:
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        raise ValueError(f"Unexpected Gemini response structure: {data}") from exc

    return _extract_json(raw_text)
