#!/usr/bin/env python3
"""Extract all test set pages using the improved dual-DPI pipeline.

Saves results to data/train_and_test_data/test/results_improved/.
Skips pages that already have results (use --force to re-extract).
"""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from PIL import Image
Image.MAX_IMAGE_PIXELS = None

from pdf2image import convert_from_path

from src.extraction.step1_extract_names import extract_names
from src.extraction.step2_extract_origins import extract_origins
from src.extraction.step3_extract_quantities import extract_quantities
from src.extraction.step4_extract_prices import extract_prices
from src.extraction.step5_extract_regular_prices import extract_regular_prices
from src.extraction.step6_validate import validate_extraction


def _scale_bounds(data, scale):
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
    for p in data.get('products', []):
        if '_section_bounds_original' in p:
            p['_section_bounds'] = p.pop('_section_bounds_original')


def extract_page(retailer, date, page, pdf_path, output_path):
    print(f"\n{'#' * 70}")
    print(f"# Extracting {retailer}_{date} page {page} (dual DPI: 300+500)")
    print(f"{'#' * 70}\n")

    images_300 = convert_from_path(pdf_path, dpi=300, fmt='jpeg', first_page=page, last_page=page)
    page_300 = images_300[0]
    images_500 = convert_from_path(pdf_path, dpi=500, fmt='jpeg', first_page=page, last_page=page)
    page_500 = images_500[0]

    scale = page_500.height / page_300.height
    print(f"  300 DPI: {page_300.width}x{page_300.height}, 500 DPI: {page_500.width}x{page_500.height}, scale: {scale:.4f}")

    data = {"retailer": retailer, "date": date, "page": page, "products": []}

    # Step 1: Names (300 DPI)
    data = extract_names(page_300, data, debug=False, provider="openai")
    print(f"  Step 1: {len(data['products'])} products")

    # Step 2: Origins (300 DPI)
    data = extract_origins(page_300, data, debug=False, provider="openai")

    # Step 3: Quantities (300 DPI — same as baseline, 500 DPI caused digit confusion)
    data = extract_quantities(page_300, data, debug=False, provider="openai")

    # Step 4: Sale prices (300 DPI)
    data = extract_prices(page_300, data, debug=False, provider="openai")

    # Step 5: Regular prices (500 DPI, half-width)
    _scale_bounds(data, scale)
    data = extract_regular_prices(page_500, data, debug=False, provider="openai")
    _restore_bounds(data)

    # Step 6: Validation (500 DPI)
    _scale_bounds(data, scale)
    data = validate_extraction(page_500, data, debug=False, provider="openai")
    _restore_bounds(data)

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"  -> {len(data['products'])} products saved to {output_path.name}")
    return len(data['products'])


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Re-extract existing results")
    args = parser.parse_args()

    base = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    test_set_path = base / "data/train_and_test_data/test/test_set.json"
    output_dir = base / "data/train_and_test_data/test/results_improved"
    output_dir.mkdir(parents=True, exist_ok=True)

    with open(test_set_path) as f:
        test_set = json.load(f)

    pages = test_set['pages']
    total = len(pages)
    skipped = 0
    extracted = 0
    total_products = 0
    start_time = time.time()

    for i, p in enumerate(pages):
        retailer = p['retailer']
        date = p['date']
        page = p['page']
        pdf_path = base / p['pdf']
        output_path = output_dir / f"{retailer}_{date}_page{page}.json"

        if output_path.exists() and not args.force:
            with open(output_path) as f:
                existing = json.load(f)
            n = len(existing.get('products', []))
            print(f"[{i+1}/{total}] SKIP {retailer}_{date} p{page} ({n} products already extracted)")
            skipped += 1
            total_products += n
            continue

        print(f"[{i+1}/{total}] Extracting {retailer}_{date} page {page}...")
        page_start = time.time()
        n = extract_page(retailer, date, page, str(pdf_path), output_path)
        elapsed = time.time() - page_start
        print(f"  Done in {elapsed:.1f}s")
        extracted += 1
        total_products += n

    elapsed_total = time.time() - start_time
    print(f"\n{'=' * 70}")
    print(f"DONE: {extracted} extracted, {skipped} skipped, {total_products} total products")
    print(f"Time: {elapsed_total:.1f}s ({elapsed_total/60:.1f} min)")


if __name__ == "__main__":
    main()
