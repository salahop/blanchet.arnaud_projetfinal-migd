#!/usr/bin/env python3
"""
Page-type classifier and anomaly detection for grocery flyer extraction.

Classifies flyer pages as product listings vs promotional/infographic pages
before the 6-step extraction pipeline runs. Skips non-product pages to save
API calls and prevent hallucinations.

Also detects anomalous product counts after Step 1 extraction.
"""

import base64
import json
import os
import re
from io import BytesIO

from PIL import Image


# Historical median product counts per retailer (from 692 pages of extraction data)
RETAILER_MEDIAN_PRODUCTS = {
    "adonis": 22,
    "iga": 25,
    "maxi": 19,
    "metro": 29,
    "provigo": 16,
    "superc": 21,
}

# Hard ceiling for product count per page
MAX_PRODUCTS_PER_PAGE = 50

CLASSIFICATION_PROMPT = """Analyze this grocery flyer page. Classify it as one of:

A) "product_listing" — A page showing specific products with prices, quantities, and product names.
   These pages have individual product photos, price tags, and detailed product information.

B) "promotional" — A page that is NOT a product listing. This includes:
   - Recipe pages
   - Loyalty program / rewards pages
   - Contest announcements
   - Generic category showcases (e.g., a page showing "our meat department" without specific products/prices)
   - Store information, hours, policies
   - Infographics about nutrition, tips, or general categories

Respond ONLY in JSON:
{"page_type": "product_listing" or "promotional", "confidence": 0.0 to 1.0, "reason": "brief explanation in 10 words or less"}"""


def _encode_low_res(image, max_size=512, quality=60):
    """Encode image at low resolution for cheap classification."""
    if image.mode != "RGB":
        image = image.convert("RGB")

    w, h = image.size
    ratio = min(max_size / w, max_size / h)
    if ratio < 1:
        image = image.resize((int(w * ratio), int(h * ratio)), resample=Image.LANCZOS)

    buf = BytesIO()
    image.save(buf, format="JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def classify_page(image, provider="mistral"):
    """Classify whether a flyer page contains product listings or is promotional.

    Uses a single low-resolution VLM call to minimize cost.

    Args:
        image: PIL Image of the flyer page
        provider: VLM provider to use ("mistral", "openai", "anthropic")

    Returns:
        {"page_type": "product_listing"|"promotional",
         "confidence": float (0.0-1.0),
         "reason": str}
    """
    from src.ocr_llm import LLMOCRExtractor

    vlm = LLMOCRExtractor(provider=provider)
    base64_image = _encode_low_res(image)

    try:
        result = vlm._call_llm(base64_image, CLASSIFICATION_PROMPT, max_tokens=100, temperature=0.1)
    except Exception as e:
        print(f"  Page classifier error: {e}")
        # On error, default to product_listing (don't skip pages)
        return {"page_type": "product_listing", "confidence": 0.0, "reason": "classifier error"}

    if isinstance(result, str):
        try:
            clean = result.replace("```json", "").replace("```", "").strip()
            result = json.loads(clean)
        except json.JSONDecodeError:
            return {"page_type": "product_listing", "confidence": 0.0, "reason": "parse error"}

    if not isinstance(result, dict):
        return {"page_type": "product_listing", "confidence": 0.0, "reason": "invalid response"}

    page_type = result.get("page_type", "product_listing")
    confidence = float(result.get("confidence", 0.0))
    reason = result.get("reason", "")

    # Normalize page_type
    if page_type not in ("product_listing", "promotional"):
        page_type = "product_listing"

    return {"page_type": page_type, "confidence": confidence, "reason": reason}


def detect_anomalies(products, retailer, page_number):
    """Flag anomalous product counts after Step 1 extraction.

    Args:
        products: List of extracted products from Step 1
        retailer: Retailer name (lowercase)
        page_number: Page number

    Returns:
        {"is_anomalous": bool,
         "anomaly_flags": list[str],
         "product_count": int,
         "retailer_median": int}
    """
    product_count = len(products)
    median = RETAILER_MEDIAN_PRODUCTS.get(retailer, 25)
    flags = []

    if product_count > MAX_PRODUCTS_PER_PAGE:
        flags.append("high_product_count")
    elif product_count > 2 * median:
        flags.append("above_2x_median")

    return {
        "is_anomalous": len(flags) > 0,
        "anomaly_flags": flags,
        "product_count": product_count,
        "retailer_median": median,
    }
