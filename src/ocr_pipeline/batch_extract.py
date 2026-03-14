#!/usr/bin/env python3
"""
Anthropic Batch API extraction module for crop-first flyer OCR.

Handles:
  - Image encoding with pre-resize to Anthropic's target resolution
  - Token counting via the free /v1/messages/count_tokens endpoint
  - Batch request building (1 request per page, 28 images each)
  - Batch submission, polling, and result parsing
  - Prompt caching on system prompt

Usage:
    from src.ocr_pipeline.batch_extract import (
        build_page_messages, count_page_tokens, estimate_batch_cost,
        submit_batch, poll_batch, parse_batch_results,
    )
"""

import base64
import json
import logging
import re
import time
from io import BytesIO
from pathlib import Path

from PIL import Image

log = logging.getLogger(__name__)

# Anthropic auto-resizes images to max 1568px per side, max 1.15 megapixels.
# Pre-resizing to match saves upload bandwidth without quality loss.
MAX_SIDE = 1568
MAX_PIXELS = 1_150_000

# Opus 4.6 pricing (Batch API = 50% of standard)
BATCH_PRICING = {
    "input_per_mtok": 2.50,
    "output_per_mtok": 12.50,
    "cache_write_per_mtok": 3.125,
    "cache_read_per_mtok": 0.25,
}


# ─── Image encoding ─────────────────────────────────────────────────────────

def encode_image_for_api(image_path: Path) -> dict:
    """Read image, resize to Anthropic's target resolution, return API content block.

    Pre-resizes to ~1.15MP / max 1568px to minimize upload size while matching
    Anthropic's internal resize (identical quality).

    Returns:
        dict: Anthropic API image content block with base64 source.
    """
    img = Image.open(image_path)
    if img.mode != "RGB":
        img = img.convert("RGB")

    w, h = img.size
    pixels = w * h

    # Resize if needed: fit within MAX_SIDE and MAX_PIXELS
    if w > MAX_SIDE or h > MAX_SIDE or pixels > MAX_PIXELS:
        scale_side = min(MAX_SIDE / w, MAX_SIDE / h)
        scale_pixels = (MAX_PIXELS / pixels) ** 0.5
        scale = min(scale_side, scale_pixels)
        new_w = int(w * scale)
        new_h = int(h * scale)
        img = img.resize((new_w, new_h), resample=Image.LANCZOS)

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/jpeg",
            "data": b64,
        },
    }


# ─── Message building ───────────────────────────────────────────────────────

def build_page_messages(
    manifest: dict,
    page_num: int,
    flyer_dir: Path,
    retailer: str,
    date: str,
) -> list[dict]:
    """Build the user messages for a single page extraction.

    Includes all 24 crops + 4 sections as labeled inline images.

    Args:
        manifest: Parsed manifest.json dict.
        page_num: 1-based page number.
        flyer_dir: Path to the flyer's ocr_sections directory.
        retailer: Retailer name.
        date: Date string (YYYYMMDD).

    Returns:
        list: Single user message with image content blocks.
    """
    page_key = str(page_num)
    if page_key not in manifest["pages"]:
        raise ValueError(f"Page {page_num} not found in manifest (pages: {list(manifest['pages'].keys())})")

    page_data = manifest["pages"][page_key]
    content = []

    # Header text
    content.append({
        "type": "text",
        "text": f"Page {page_num} de la circulaire {retailer.upper()} ({date}). "
                f"24 crops + 4 sections de contexte ci-dessous.",
    })

    # 24 crops (r1c1 ... r6c4)
    for crop in page_data["crops"]:
        crop_path = flyer_dir / crop["file"]
        label = crop["file"].split("/")[-1].replace(".jpg", "").replace(f"page{page_num}_", "")
        content.append({"type": "text", "text": f"[{label}]"})
        content.append(encode_image_for_api(crop_path))

    # 4 context sections (s01 ... s04)
    for section in page_data["sections"]:
        section_path = flyer_dir / section["file"]
        label = section["file"].replace(".jpg", "").replace(f"page{page_num}_", "")
        content.append({"type": "text", "text": f"[{label}]"})
        content.append(encode_image_for_api(section_path))

    # Footer instruction
    content.append({
        "type": "text",
        "text": "Extrais TOUS les produits. Reponds UNIQUEMENT avec le JSON.",
    })

    return [{"role": "user", "content": content}]


# ─── Token counting (FREE) ──────────────────────────────────────────────────

def count_page_tokens(
    client,
    model: str,
    system_prompt: str,
    messages: list[dict],
) -> int:
    """Call the token counting endpoint for a single page request.

    This endpoint is FREE — no cost to call.

    Returns:
        int: Total input token count.
    """
    result = client.messages.count_tokens(
        model=model,
        system=[{
            "type": "text",
            "text": system_prompt,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=messages,
    )
    return result.input_tokens


def estimate_batch_cost(
    client,
    model: str,
    system_prompt: str,
    pages: list[dict],
    flyer_dirs: dict[str, Path],
    manifests: dict[str, dict],
    output_tokens_est: int = 3000,
) -> dict:
    """Estimate batch cost by counting tokens for a sample of pages.

    Samples 1 page per retailer to get representative token counts,
    then extrapolates to all pages.

    Args:
        pages: List of page dicts with retailer, date, page keys.
        flyer_dirs: {retailer_date: Path} mapping to ocr_sections dirs.
        manifests: {retailer_date: manifest_dict} mapping.
        output_tokens_est: Estimated output tokens per page.

    Returns:
        dict with total_input_tokens, total_output_tokens_est,
        cost_estimate, per_page_avg, sampled_pages.
    """
    # Sample 1 page per retailer
    seen_retailers = set()
    sample_pages = []
    for p in pages:
        if p["retailer"] not in seen_retailers:
            seen_retailers.add(p["retailer"])
            sample_pages.append(p)

    token_counts = []
    for p in sample_pages:
        key = f"{p['retailer']}_{p['date']}"
        flyer_dir = flyer_dirs[key]
        manifest = manifests[key]
        messages = build_page_messages(manifest, p["page"], flyer_dir, p["retailer"], p["date"])
        tokens = count_page_tokens(client, model, system_prompt, messages)
        token_counts.append(tokens)
        log.info(f"  Token count for {key} page {p['page']}: {tokens:,}")

    avg_tokens = sum(token_counts) / len(token_counts)
    total_input = int(avg_tokens * len(pages))
    total_output = output_tokens_est * len(pages)

    # Cost calculation (Batch API pricing)
    input_cost = total_input / 1_000_000 * BATCH_PRICING["input_per_mtok"]
    output_cost = total_output / 1_000_000 * BATCH_PRICING["output_per_mtok"]
    # Cache: first request writes, rest read (small savings on system prompt)
    cache_write = 1500 / 1_000_000 * BATCH_PRICING["cache_write_per_mtok"]
    cache_read = 1500 * (len(pages) - 1) / 1_000_000 * BATCH_PRICING["cache_read_per_mtok"]

    return {
        "sampled_pages": len(sample_pages),
        "avg_input_tokens": int(avg_tokens),
        "total_pages": len(pages),
        "total_input_tokens": total_input,
        "total_output_tokens_est": total_output,
        "input_cost": round(input_cost, 2),
        "output_cost": round(output_cost, 2),
        "cache_cost": round(cache_write + cache_read, 4),
        "total_cost": round(input_cost + output_cost + cache_write + cache_read, 2),
    }


# ─── Batch request building ─────────────────────────────────────────────────

def build_batch_requests(
    pages: list[dict],
    model: str,
    system_prompt: str,
    flyer_dirs: dict[str, Path],
    manifests: dict[str, dict],
    max_tokens: int = 32000,
    thinking_budget: int = 25000,
) -> list[dict]:
    """Build all Anthropic batch requests for the given pages.

    Each request is one page extraction with all 28 images.
    Extended thinking is enabled to replicate Claude Code's reasoning
    (the model reasons through each crop before generating JSON).

    Args:
        pages: List of page dicts with retailer, date, page keys.
        model: Anthropic model ID.
        system_prompt: The extraction system prompt.
        flyer_dirs: {retailer_date: Path} mapping.
        manifests: {retailer_date: manifest_dict} mapping.
        max_tokens: Max output tokens per request (includes thinking).
        thinking_budget: Token budget for extended thinking.

    Returns:
        list of batch request dicts ready for client.messages.batches.create().
    """
    requests = []
    for p in pages:
        key = f"{p['retailer']}_{p['date']}"
        flyer_dir = flyer_dirs[key]
        manifest = manifests[key]

        messages = build_page_messages(
            manifest, p["page"], flyer_dir, p["retailer"], p["date"]
        )

        custom_id = f"{p['retailer']}_{p['date']}_page{p['page']}"

        requests.append({
            "custom_id": custom_id,
            "params": {
                "model": model,
                "max_tokens": max_tokens,
                "thinking": {
                    "type": "enabled",
                    "budget_tokens": thinking_budget,
                },
                "system": [{
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }],
                "messages": messages,
            },
        })

    return requests


# ─── Batch submission & polling ──────────────────────────────────────────────

def submit_batch(client, requests: list[dict]) -> str:
    """Submit a batch of requests to the Anthropic Batch API.

    Returns:
        str: The batch ID for polling.
    """
    log.info(f"Submitting batch with {len(requests)} requests...")
    batch = client.messages.batches.create(requests=requests)
    log.info(f"Batch created: id={batch.id}, status={batch.processing_status}")
    return batch.id


def poll_batch(
    client,
    batch_id: str,
    check_interval: int = 60,
    timeout: int = 7200,
) -> dict:
    """Poll until batch completes or timeout.

    Args:
        client: Anthropic client.
        batch_id: Batch ID to poll.
        check_interval: Seconds between polls.
        timeout: Max seconds to wait.

    Returns:
        dict: Final batch status with processing_status, request_counts, etc.
    """
    start = time.time()
    while True:
        batch = client.messages.batches.retrieve(batch_id)
        status = batch.processing_status
        counts = batch.request_counts

        elapsed = int(time.time() - start)
        log.info(
            f"  [{elapsed}s] Batch {batch_id}: {status} "
            f"(succeeded={counts.succeeded}, errored={counts.errored}, "
            f"processing={counts.processing}, canceled={counts.canceled})"
        )

        if status == "ended":
            return {
                "id": batch.id,
                "processing_status": status,
                "succeeded": counts.succeeded,
                "errored": counts.errored,
                "canceled": counts.canceled,
                "expired": counts.expired,
            }

        if time.time() - start > timeout:
            log.error(f"Batch {batch_id} timed out after {timeout}s")
            return {
                "id": batch.id,
                "processing_status": "timeout",
                "succeeded": counts.succeeded,
                "errored": counts.errored,
            }

        time.sleep(check_interval)


# ─── Result parsing ──────────────────────────────────────────────────────────

def _extract_json_from_text(text: str) -> dict | None:
    """Extract JSON object from model response text.

    Handles both raw JSON and JSON wrapped in markdown code blocks.
    """
    # Try direct parse first
    text = text.strip()
    if text.startswith("{"):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

    # Try extracting from markdown code block
    m = re.search(r"```(?:json)?\s*\n?(.*?)```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Last resort: find the outermost { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass

    return None


def parse_batch_results(
    client,
    batch_id: str,
    output_dir: Path,
    suffix: str = "cropfirst_batch",
) -> list[Path]:
    """Stream batch results, parse each into raw JSON files.

    Each result is saved as {custom_id}_{suffix}.json in output_dir.

    Args:
        client: Anthropic client.
        batch_id: Completed batch ID.
        output_dir: Directory to save results.
        suffix: Filename suffix for output files.

    Returns:
        list[Path]: Paths to created files.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    created = []
    errors = []

    for result in client.messages.batches.results(batch_id):
        custom_id = result.custom_id

        if result.result.type == "errored":
            error_msg = str(result.result.error)
            log.error(f"  {custom_id}: API error — {error_msg}")
            errors.append((custom_id, error_msg))
            continue

        if result.result.type != "succeeded":
            log.warning(f"  {custom_id}: unexpected result type '{result.result.type}'")
            continue

        # Extract text from the response
        message = result.result.message
        text_parts = [block.text for block in message.content if block.type == "text"]
        full_text = "\n".join(text_parts)

        # Parse JSON from model output
        data = _extract_json_from_text(full_text)
        if data is None:
            log.error(f"  {custom_id}: could not parse JSON from response")
            log.debug(f"  Response text: {full_text[:500]}")
            errors.append((custom_id, "JSON parse error"))
            continue

        # Save raw file
        output_path = output_dir / f"{custom_id}_{suffix}.json"
        with open(output_path, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        items_count = len(data.get("items", []))
        log.info(f"  {custom_id}: {items_count} items extracted")
        created.append(output_path)

    if errors:
        log.warning(f"  {len(errors)} errors in batch results")

    return created


def _clean_product_name(name: str) -> str:
    """Clean batch-extracted product names for benchmark comparison.

    The batch model tends to include parenthetical sizes, bilingual text,
    and extra descriptors that the manual cropfirst extraction omits.
    """
    if not name:
        return name

    # Remove parenthetical content: "(650 à 908 g)", "(6 ou 12)", "(16 po)"
    name = re.sub(r'\s*\([^)]*\)', '', name)

    # Remove bilingual "ou/or" and everything after it when it contains English
    # e.g., "Calibre gros/Large size, 12" → remove
    name = re.sub(r',?\s*Calibre\s+\w+/\w+.*$', '', name, flags=re.IGNORECASE)

    # Remove "ou/or" bilingual patterns (keep French "ou" without "/or")
    name = re.sub(r'\s+ou/or\s+.*$', '', name)

    # Remove trailing descriptors
    for suffix in [
        "certaines variétés", "choix varié", "choix variés",
        "format familial", "Format familial",
    ]:
        name = name.replace(suffix, "")

    # Remove trailing size info after product name (e.g., ", 12" at end)
    name = re.sub(r',\s*\d+\s*$', '', name)

    # Remove "N pour N$" pricing text from names
    name = re.sub(r'\s*\d+\s+pour\s+\d+[\.,]?\d*\s*\$', '', name)

    # Clean up whitespace
    name = re.sub(r'\s+', ' ', name).strip().rstrip(',').strip()

    return name


def parse_batch_results_to_benchmark(
    client,
    batch_id: str,
    output_dir: Path,
) -> list[Path]:
    """Stream batch results and convert to benchmark-compatible format.

    Output format matches results_cropfirst/*.json:
    {"products": [{"name": ..., "origin": ..., "quantity": ..., "price": ..., "regular_price": ...}]}

    Args:
        client: Anthropic client.
        batch_id: Completed batch ID.
        output_dir: Directory to save results.

    Returns:
        list[Path]: Paths to created files.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    created = []

    for result in client.messages.batches.results(batch_id):
        custom_id = result.custom_id

        if result.result.type != "succeeded":
            log.error(f"  {custom_id}: result type '{result.result.type}'")
            continue

        message = result.result.message
        text_parts = [block.text for block in message.content if block.type == "text"]
        full_text = "\n".join(text_parts)

        data = _extract_json_from_text(full_text)
        if data is None:
            log.error(f"  {custom_id}: could not parse JSON")
            continue

        # Convert from raw cropfirst format to benchmark format
        products = []
        for item in data.get("items", []):
            quantity = item.get("quantity_text")
            price_unit = item.get("price_unit")
            price = item.get("price")
            regular_price = item.get("regular_price")

            # Fix 1: Map price_unit to quantity when quantity_text is missing
            # Adonis/Metro show per-lb prices — the model puts "/lb" in price_unit
            # but leaves quantity_text null. The benchmark expects "1lb" as quantity.
            if not quantity and price_unit:
                unit_map = {"/lb": "1lb", "/kg": "1kg", "/100g": "100g"}
                quantity = unit_map.get(price_unit)

            # Fix 2: Detect /kg regular prices when sale price is /lb
            # Adonis flyers show both /lb and /kg — the model sometimes reads
            # the /kg regular price. Detect via ratio: if reg_price > 2x price
            # and price_unit is /lb, convert /kg → /lb.
            if (price_unit == "/lb" and price and regular_price
                    and regular_price > price * 2.0):
                converted = round(regular_price / 2.20462, 2)
                # Sanity check: converted should be 1.0-3.0x the sale price
                if 0.8 * price <= converted <= 3.5 * price:
                    regular_price = converted

            # Fix 3: Clean product names for benchmark comparison
            # The batch model often includes parenthetical sizes, bilingual
            # "ou/or" text, and "certaines variétés" that the manual extraction
            # doesn't include. Strip these for better fuzzy matching.
            name = _clean_product_name(item.get("raw_text", ""))

            products.append({
                "name": name,
                "origin": item.get("origin"),
                "quantity": quantity,
                "price": price,
                "regular_price": regular_price,
            })

        # Save in benchmark format
        output_path = output_dir / f"{custom_id}.json"
        with open(output_path, "w") as f:
            json.dump({"products": products}, f, indent=2, ensure_ascii=False)

        log.info(f"  {custom_id}: {len(products)} products (benchmark format)")
        created.append(output_path)

    return created
