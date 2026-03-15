#!/usr/bin/env python3
"""Extract a single page using the full 6-step pipeline and save to results_improved.

Uses dual DPI: 300 DPI for steps 1,2,4 (large text) and 500 DPI for steps 3,5,6 (small text).
Section bounds from step 1 (300 DPI) are scaled to 500 DPI coordinates for hires steps.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from PIL import Image
Image.MAX_IMAGE_PIXELS = None

from pdf2image import convert_from_path

# Import extraction steps
from src.extraction.step1_extract_names import extract_names
from src.extraction.step2_extract_origins import extract_origins
from src.extraction.step3_extract_quantities import extract_quantities
from src.extraction.step4_extract_prices import extract_prices
from src.extraction.step5_extract_regular_prices import extract_regular_prices
from src.extraction.step6_validate import validate_extraction


def _scale_bounds(data, scale):
    """Scale _section_bounds in all products by the given factor."""
    for p in data.get('products', []):
        if '_section_bounds' in p:
            b = p['_section_bounds']
            p['_section_bounds_original'] = dict(b)
            b['top'] = int(b['top'] * scale)
            b['bottom'] = int(b['bottom'] * scale)
            if 'left' in b:
                b['left'] = int(b['left'] * scale)
            if 'right' in b:
                b['right'] = int(b['right'] * scale)


def _restore_bounds(data):
    """Restore original _section_bounds after hires step."""
    for p in data.get('products', []):
        if '_section_bounds_original' in p:
            p['_section_bounds'] = p.pop('_section_bounds_original')


def extract_single_page(retailer: str, date: str, page: int):
    """Run full 6-step extraction on a single page with dual DPI."""
    base = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    pdf_path = base / f"data/flyers/{retailer}_{date}.pdf"
    output_dir = base / "data/train_and_test_data/test/results_improved"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{retailer}_{date}_page{page}.json"

    print(f"Extracting {retailer}_{date} page {page} (dual DPI: 300+500)...")
    print(f"Output: {output_path}")
    print()

    # Convert PDF page at both resolutions
    print("Converting PDF at 300 DPI (steps 1,2,4)...")
    images_300 = convert_from_path(pdf_path, dpi=300, fmt='jpeg', first_page=page, last_page=page)
    page_300 = images_300[0]
    print(f"  300 DPI: {page_300.width}x{page_300.height}")

    print("Converting PDF at 500 DPI (steps 3,5,6)...")
    images_500 = convert_from_path(pdf_path, dpi=500, fmt='jpeg', first_page=page, last_page=page)
    page_500 = images_500[0]
    print(f"  500 DPI: {page_500.width}x{page_500.height}")

    # Scale factor for converting 300 DPI bounds to 500 DPI
    scale = page_500.height / page_300.height
    print(f"  Scale factor: {scale:.4f}")
    print()

    # Initialize data
    data = {"retailer": retailer, "date": date, "page": page, "products": []}

    # Step 1: Extract names (300 DPI — names are large text)
    print("=" * 60)
    print("STEP 1: Extract product names (300 DPI)")
    print("=" * 60)
    data = extract_names(page_300, data, debug=False, provider="openai")
    print(f"  -> {len(data['products'])} products found")
    print()

    # Step 2: Extract origins (300 DPI — origins are large text)
    print("=" * 60)
    print("STEP 2: Extract origins (300 DPI)")
    print("=" * 60)
    data = extract_origins(page_300, data, debug=False, provider="openai")
    print()

    # Step 3: Extract quantities (300 DPI — same as baseline, 500 DPI caused digit confusion)
    print("=" * 60)
    print("STEP 3: Extract quantities (300 DPI)")
    print("=" * 60)
    data = extract_quantities(page_300, data, debug=False, provider="openai")
    print()

    # Step 4: Extract sale prices (300 DPI — sale prices are large/visible)
    print("=" * 60)
    print("STEP 4: Extract sale prices (300 DPI)")
    print("=" * 60)
    data = extract_prices(page_300, data, debug=False, provider="openai")
    print()

    # Step 5: Extract regular prices (500 DPI + half-width — tiny crossed-out text)
    _scale_bounds(data, scale)
    print("=" * 60)
    print("STEP 5: Extract regular prices (500 DPI, half-width)")
    print("=" * 60)
    data = extract_regular_prices(page_500, data, debug=False, provider="openai")
    _restore_bounds(data)
    print()

    # Step 6: Validate (500 DPI — re-extraction tasks need high resolution)
    _scale_bounds(data, scale)
    print("=" * 60)
    print("STEP 6: Validation (500 DPI)")
    print("=" * 60)
    data = validate_extraction(page_500, data, debug=True, provider="openai")
    _restore_bounds(data)
    print()

    # Save
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"\nSaved to {output_path}")
    print(f"Total products: {len(data['products'])}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--retailer", default="adonis")
    parser.add_argument("--date", default="20260212")
    parser.add_argument("--page", type=int, default=3)
    args = parser.parse_args()

    extract_single_page(args.retailer, args.date, args.page)
