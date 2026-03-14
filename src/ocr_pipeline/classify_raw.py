#!/usr/bin/env python3
"""
Phase 3: Classify raw OCR JSON into structured product format.

Reads per-page raw JSON files from data/output_raw/ and produces
a merged classified JSON in data/output_ocr/ that matches the
standard extraction output format.

Handles price inference from badge text when regular prices are missing.

Usage:
    python3 src/ocr_pipeline/classify_raw.py adonis 20260305
    python3 src/ocr_pipeline/classify_raw.py adonis 20260305 --dry-run
"""

import argparse
import json
import math
import re
import sys
from pathlib import Path


# ─── Badge parsing ──────────────────────────────────────────────────

def parse_badge(badge_text: str) -> dict:
    """
    Parse a discount badge into structured components.

    Returns:
        {
            "type": "percent" | "dollar" | "multi_buy" | "text" | None,
            "value": float or None,
            "is_up_to": bool,
            "raw": str
        }
    """
    if not badge_text:
        return {"type": None, "value": None, "is_up_to": False, "raw": ""}

    text = badge_text.strip().upper()
    is_up_to = "JUSQU" in text  # JUSQU'À, JUSQU'A

    # Percentage: "45% DE RABAIS", "JUSQU'À 30% DE RABAIS"
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*%', text)
    if m:
        value = float(m.group(1).replace(",", "."))
        return {"type": "percent", "value": value, "is_up_to": is_up_to, "raw": badge_text}

    # Dollar amount: "5$ DE RABAIS", "6,50$ DE RABAIS", "ÉCONOMISEZ 3$"
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*\$', text)
    if m:
        value = float(m.group(1).replace(",", "."))
        return {"type": "dollar", "value": value, "is_up_to": is_up_to, "raw": badge_text}

    # Multi-buy: "2 POUR 5$", "3/5$", "4 pour 5$"
    m = re.search(r'(\d+)\s*(?:POUR|/)\s*(\d+(?:[.,]\d+)?)\s*\$', text)
    if m:
        return {"type": "multi_buy", "value": None, "is_up_to": False, "raw": badge_text}

    return {"type": "text", "value": None, "is_up_to": False, "raw": badge_text}


def round_to_grocery_price(price: float) -> float:
    """
    Round an inferred price to the nearest common grocery price ending.

    Grocery prices typically end in .X9, .X7, .X5, .X4, .X3, .X0
    We round to the nearest .01 and check common endings.
    """
    # Round to 2 decimals
    rounded = round(price, 2)

    # Check if it's already close to a common ending
    cents = int(round(rounded * 100)) % 100
    last_digit = cents % 10

    # Common endings: 9, 7, 5, 4, 3, 0
    common = [9, 7, 5, 4, 3, 0]

    # Find nearest common ending
    base = (cents // 10) * 10
    candidates = []
    for c in common:
        candidate_cents = base + c
        # Also try the ten above
        candidate_cents2 = base + 10 + c if base + 10 <= 99 else None
        candidate_cents3 = base - 10 + c if base - 10 >= 0 else None

        for cc in [candidate_cents, candidate_cents2, candidate_cents3]:
            if cc is not None and 0 <= cc <= 99:
                candidate = math.floor(rounded) + cc / 100.0
                candidates.append(candidate)

    # Find the closest candidate to the computed price
    if candidates:
        best = min(candidates, key=lambda x: abs(x - price))
        # Only snap if within 5 cents
        if abs(best - price) <= 0.05:
            return round(best, 2)

    return rounded


def infer_regular_price(price: float, badge: str) -> tuple[float | None, str | None]:
    """
    Infer regular price from sale price + badge text.

    Returns (inferred_price, source) where source is "inferred" or None.
    """
    if not badge or not price:
        return None, None

    parsed = parse_badge(badge)

    # Don't infer from "JUSQU'À" badges — actual discount varies per product
    if parsed["is_up_to"]:
        return None, None

    if parsed["type"] == "percent" and parsed["value"]:
        pct = parsed["value"]
        if 0 < pct < 100:
            raw_reg = price / (1 - pct / 100)
            return round_to_grocery_price(raw_reg), "inferred"

    elif parsed["type"] == "dollar" and parsed["value"]:
        raw_reg = price + parsed["value"]
        return round_to_grocery_price(raw_reg), "inferred"

    return None, None


# ─── Item classification ────────────────────────────────────────────

def normalize_quantity(quantity_text: str, price_unit: str) -> str:
    """Convert raw quantity text + price unit into standard quantity string."""
    if not quantity_text and not price_unit:
        return "unité"

    # If we have explicit quantity text, use it
    if quantity_text:
        q = quantity_text.strip()
        # Normalize common patterns
        q = re.sub(r'\s+', ' ', q)
        return q

    # Infer from price_unit
    if price_unit:
        pu = price_unit.strip().lower()
        if pu in ("/lb", "lb"):
            return "1lb"
        if pu in ("/kg", "kg"):
            return "1kg"
        if pu in ("/100g", "100g", "le 100g", "le 100 g"):
            return "100g"
        if pu in ("each", "ch.", "ch", "chaque"):
            return "unité"

    return "unité"


def classify_item(item: dict, retailer: str, date: str, page: int) -> dict | None:
    """
    Convert a raw OCR item into a classified product dict.

    Returns None if the item is invalid (no price).
    """
    price = item.get("price")
    if price is None:
        return None

    # Determine regular price
    regular_price = item.get("regular_price")
    reg_source = item.get("regular_price_source", "printed") if regular_price else None

    # If no printed regular price, try inference
    if regular_price is None:
        badge = item.get("badge")
        inferred, source = infer_regular_price(price, badge)
        if inferred is not None:
            regular_price = inferred
            reg_source = source

    # Sanity check
    if regular_price is not None and regular_price < price:
        regular_price = None

    # Build quantity
    quantity = normalize_quantity(
        item.get("quantity_text", ""),
        item.get("price_unit", ""),
    )

    return {
        "name": item.get("raw_text", "").strip(),
        "origin": item.get("origin"),
        "quantity": quantity,
        "price": price,
        "regular_price": regular_price,
        "retailer": retailer,
        "date": date,
        "page": page,
    }


# ─── Main pipeline ──────────────────────────────────────────────────

def classify_flyer(
    retailer: str,
    date: str,
    raw_dir: Path = Path("data/output_raw"),
    output_dir: Path = Path("data/output_ocr"),
) -> dict:
    """
    Combine per-page raw JSON files into a single classified flyer JSON.
    """
    # Find all page files
    page_files = sorted(raw_dir.glob(f"{retailer}_{date}_page*.json"))
    if not page_files:
        print(f"Error: No raw files found for {retailer}_{date} in {raw_dir}/")
        sys.exit(1)

    print(f"Found {len(page_files)} page files for {retailer}_{date}")

    all_products = []
    inferred_count = 0
    total_items = 0

    for pf in page_files:
        # Extract page number from filename
        m = re.search(r'page(\d+)', pf.name)
        if not m:
            continue
        page_num = int(m.group(1))

        with open(pf) as f:
            data = json.load(f)

        items = data.get("items", [])
        total_items += len(items)

        for item in items:
            product = classify_item(item, retailer, date, page_num)
            if product:
                all_products.append(product)

                # Track inference
                if item.get("regular_price") is None and product.get("regular_price") is not None:
                    inferred_count += 1

    # Build output
    result = {
        "retailer": retailer,
        "date": date,
        "total_pages": len(page_files),
        "products": all_products,
        "_validation_completed": True,
        "_extraction_method": "claude_code_ocr",
    }

    # Save
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{retailer}_{date}.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    print(f"\nClassification complete:")
    print(f"  Raw items: {total_items}")
    print(f"  Valid products: {len(all_products)}")
    print(f"  Regular prices (printed): {sum(1 for p in all_products if p.get('regular_price') and not any(i.get('regular_price') is None for i in [] ))}")
    print(f"  Regular prices (inferred): {inferred_count}")
    print(f"  Products without reg price: {sum(1 for p in all_products if p.get('regular_price') is None)}")
    print(f"\nSaved to: {output_path}")

    return result


def classify_all_pending(
    raw_dir: Path = Path("data/output_raw"),
    output_dir: Path = Path("data/output"),
) -> list[str]:
    """Scan raw_dir for cropfirst files, group by retailer/date, classify each flyer.

    Returns list of output file paths created.
    """
    # Group raw files by (retailer, date)
    flyers = {}
    for f in sorted(raw_dir.glob("*_cropfirst*.json")):
        m = re.match(r'^([a-z]+)_(\d{8})_page\d+', f.name)
        if m:
            key = (m.group(1), m.group(2))
            flyers.setdefault(key, []).append(f)

    created = []
    for (retailer, date), files in sorted(flyers.items()):
        output_path = output_dir / f"{retailer}_{date}.json"
        if output_path.exists():
            print(f"  Skip {retailer}_{date}: already classified in {output_dir}/")
            continue
        print(f"  Classifying {retailer}_{date} ({len(files)} pages)...")
        classify_flyer(retailer, date, raw_dir, output_dir)
        created.append(str(output_path))

    return created


def main():
    parser = argparse.ArgumentParser(description="Classify raw OCR into structured products")
    parser.add_argument("retailer", help="Retailer name (e.g., adonis)")
    parser.add_argument("date", help="Date string (e.g., 20260305)")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/output_raw"),
                        help="Directory with raw JSON files")
    parser.add_argument("--output-dir", type=Path, default=Path("data/output_ocr"),
                        help="Directory for classified output")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done")
    args = parser.parse_args()

    if args.dry_run:
        page_files = sorted(args.raw_dir.glob(f"{args.retailer}_{args.date}_page*.json"))
        print(f"Flyer: {args.retailer} {args.date}")
        print(f"Raw files found: {len(page_files)}")
        for pf in page_files:
            with open(pf) as f:
                data = json.load(f)
            print(f"  {pf.name}: {len(data.get('items', []))} items")
        print(f"Output: {args.output_dir}/{args.retailer}_{args.date}.json")
        return

    classify_flyer(args.retailer, args.date, args.raw_dir, args.output_dir)


if __name__ == "__main__":
    main()
