#!/usr/bin/env python3
"""
Batch extraction script - runs extraction for all available flyers.

Features:
- Scans data/flyers/ for all PDFs
- Checks which pages are already extracted and complete
- Extracts only missing pages
- Controlled parallelism to avoid 429 rate limit errors
- Progress tracking and resumption support

Usage:
    # Dry run - show what would be extracted
    python3 run_batch_extraction.py --dry-run

    # Clean all outputs and extract everything (2 concurrent flyers)
    python3 run_batch_extraction.py --clean

    # Extract missing outputs only (default concurrency: 2)
    python3 run_batch_extraction.py

    # Higher concurrency (careful with rate limits)
    python3 run_batch_extraction.py --concurrency 3

    # Extract a specific retailer only
    python3 run_batch_extraction.py --retailer metro

    # Extract a specific date only
    python3 run_batch_extraction.py --date 20260212
"""

import argparse
import json
import os
import re
import shutil
import sys
import time
import threading
import concurrent.futures
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from src.extraction.orchestrator import OrchestratorConfig, ExtractionOrchestrator

# Constants
FLYERS_DIR = Path("data/flyers")
OUTPUT_DIR = Path("data/output")
RETAILERS = {"adonis", "iga", "maxi", "metro", "provigo", "superc"}
PDF_PATTERN = re.compile(r'^([a-z]+)_(\d{8})\.pdf$')

# Thread-safe progress tracking
progress_lock = threading.Lock()
progress = {
    'completed_flyers': 0,
    'total_flyers': 0,
    'completed_pages': 0,
    'total_pages': 0,
    'failed': [],
    'start_time': None,
}

# Track per-flyer page completion for merging
flyer_page_tracker_lock = threading.Lock()
flyer_page_tracker = {}  # flyer_id -> {'total': N, 'done': set(), 'total_pages_in_pdf': M}


def parse_pdf_filename(filename):
    """Parse retailer and date from PDF filename."""
    match = PDF_PATTERN.match(filename)
    if match:
        return match.group(1), match.group(2)
    return None, None


def get_pdf_page_count(pdf_path):
    """Get the number of pages in a PDF without converting all pages to images."""
    try:
        from pdf2image import pdfinfo_from_path
        info = pdfinfo_from_path(str(pdf_path))
        return info['Pages']
    except Exception:
        # Fallback: use PyPDF2 or convert at low DPI
        try:
            from pdf2image import convert_from_path
            images = convert_from_path(str(pdf_path), dpi=36, fmt='jpeg', first_page=1, last_page=1)
            # pdfinfo should work; if it doesn't, try full count at low DPI
            images = convert_from_path(str(pdf_path), dpi=36, fmt='jpeg')
            return len(images)
        except Exception as e:
            print(f"  Warning: cannot count pages for {pdf_path.name}: {e}")
            return 0


def is_page_completed(retailer, date, page, output_dir):
    """Check if a specific page output exists and is complete.

    A page is complete when _validation_completed is True and it has products.
    Individual products may legitimately be missing optional fields (origin, price).
    """
    output_path = output_dir / f"{retailer}_{date}_page{page}.json"
    if not output_path.exists():
        return False
    try:
        data = json.loads(output_path.read_text())
        products = data.get('products', [])
        if not products:
            return False
        if not data.get('_validation_completed'):
            return False
        return True
    except Exception:
        return False


def scan_flyers(flyers_dir, output_dir, retailer_filter=None, date_filter=None):
    """Scan all flyers and determine which pages need extraction."""
    work_items = []

    pdf_files = sorted(flyers_dir.glob("*.pdf"))
    print(f"Found {len(pdf_files)} PDF files in {flyers_dir}")
    print()

    for pdf_file in pdf_files:
        retailer, date = parse_pdf_filename(pdf_file.name)
        if not retailer or retailer not in RETAILERS:
            continue

        # Apply filters
        if retailer_filter and retailer != retailer_filter:
            continue
        if date_filter and date != date_filter:
            continue

        page_count = get_pdf_page_count(pdf_file)
        if page_count == 0:
            continue

        # Skip if merged file already exists with all pages
        if is_flyer_merged(retailer, date, output_dir):
            work_items.append({
                'pdf_path': pdf_file,
                'retailer': retailer,
                'date': date,
                'total_pages': page_count,
                'missing_pages': [],
                'completed_pages': list(range(1, page_count + 1)),
            })
            continue

        # Check which pages still need extraction (per-page files or incomplete merge)
        # If there's an incomplete merged file, figure out which pages are missing
        merged_path = output_dir / f"{retailer}_{date}.json"
        pages_in_merge = set()
        if merged_path.exists():
            try:
                data = json.loads(merged_path.read_text())
                pages_in_merge = set(p.get('page') for p in data.get('products', []) if p.get('page'))
            except Exception:
                pass

        missing_pages = []
        completed_pages = []
        for page in range(1, page_count + 1):
            if page in pages_in_merge or is_page_completed(retailer, date, page, output_dir):
                completed_pages.append(page)
            else:
                missing_pages.append(page)

        work_items.append({
            'pdf_path': pdf_file,
            'retailer': retailer,
            'date': date,
            'total_pages': page_count,
            'missing_pages': missing_pages,
            'completed_pages': completed_pages,
        })

    return work_items


def merge_page_files(retailer, date, total_pages, output_dir):
    """Merge per-page JSON files into a single flyer JSON file.

    Combines all {retailer}_{date}_page{N}.json into {retailer}_{date}.json
    and removes the per-page files. Refuses to merge if any pages are missing.
    """
    merged_products = []
    merged_path = output_dir / f"{retailer}_{date}.json"
    missing_pages = []

    # If a partial merged file exists, pull existing products from it
    existing_pages = set()
    if merged_path.exists():
        try:
            existing_data = json.loads(merged_path.read_text())
            for p in existing_data.get('products', []):
                existing_pages.add(p.get('page'))
            # Keep existing products — we'll add newly extracted pages below
            merged_products.extend(existing_data.get('products', []))
        except Exception:
            pass

    for page in range(1, total_pages + 1):
        if page in existing_pages:
            continue  # Already have this page from the existing merged file
        page_path = output_dir / f"{retailer}_{date}_page{page}.json"
        if page_path.exists():
            try:
                data = json.loads(page_path.read_text())
                products = data.get('products', [])
                merged_products.extend(products)
            except Exception as e:
                print(f"  Warning: could not read {page_path.name}: {e}")
                missing_pages.append(page)
        else:
            missing_pages.append(page)

    if missing_pages:
        print(f"  !! MERGE BLOCKED: {retailer}_{date} is missing page files for pages {missing_pages}")
        return False

    if not merged_products:
        return False

    # Write merged file
    merged_data = {
        "retailer": retailer,
        "date": date,
        "total_pages": total_pages,
        "products": merged_products,
        "_validation_completed": True
    }
    merged_path.write_text(json.dumps(merged_data, indent=2, ensure_ascii=False))

    # Remove per-page files (glob-based to catch any stragglers)
    import glob as _glob
    page_pattern = str(output_dir / f"{retailer}_{date}_page*.json")
    for page_file in _glob.glob(page_pattern):
        try:
            Path(page_file).unlink()
        except OSError:
            pass  # Best-effort cleanup

    print(f"  Merged {total_pages} pages -> {merged_path.name} ({len(merged_products)} products)")
    return True


def is_flyer_merged(retailer, date, output_dir):
    """Check if a merged flyer file already exists and has ALL pages.

    Validates that every page from 1..total_pages has at least one product
    in the merged file. This prevents incomplete merges (from aborted runs)
    from being treated as complete.
    """
    merged_path = output_dir / f"{retailer}_{date}.json"
    if not merged_path.exists():
        return False
    try:
        data = json.loads(merged_path.read_text())
        if not data.get('_validation_completed') or not data.get('products'):
            return False
        total_pages = data.get('total_pages', 0)
        if total_pages == 0:
            return False
        # Check that every page has at least one product
        pages_present = set(p.get('page') for p in data['products'] if p.get('page'))
        for page in range(1, total_pages + 1):
            if page not in pages_present:
                print(f"  Warning: {retailer}_{date}.json is missing page {page} — will re-extract")
                return False
        return True
    except Exception:
        return False


def extract_page(page_item, output_dir, debug=False):
    """Extract a single page from a flyer. Merges the flyer when all pages are done."""
    pdf_path = page_item['pdf_path']
    retailer = page_item['retailer']
    date = page_item['date']
    page = page_item['page']
    total_pages = page_item['total_pages']
    flyer_id = f"{retailer}_{date}"
    page_id = f"{flyer_id}_page{page}"

    print(f"\n  >> START: {page_id}")

    config = OrchestratorConfig(
        pdf_path=pdf_path,
        retailer=retailer,
        date=date,
        pages=[page],
        output_dir=output_dir,
        max_retries=3,
        retry_delay=5,
        debug=debug
    )

    orchestrator = ExtractionOrchestrator(config)

    try:
        results = orchestrator.run()
        success = len(results) > 0

        with progress_lock:
            progress['completed_pages'] += 1
            done_pages = progress['completed_pages']
            total_p = progress['total_pages']
            elapsed = time.time() - progress['start_time']
            rate = done_pages / (elapsed / 60) if elapsed > 0 else 0

        print(f"  << DONE: {page_id} [{done_pages}/{total_p} pages | {rate:.1f} p/min]")

        # Track flyer completion and merge when all pages are done
        should_merge = False
        with flyer_page_tracker_lock:
            if flyer_id in flyer_page_tracker:
                flyer_page_tracker[flyer_id]['done'].add(page)
                if len(flyer_page_tracker[flyer_id]['done']) == flyer_page_tracker[flyer_id]['total']:
                    should_merge = True

        if should_merge:
            merge_page_files(retailer, date, total_pages, output_dir)
            with progress_lock:
                progress['completed_flyers'] += 1
                done_f = progress['completed_flyers']
                total_f = progress['total_flyers']
            print(f"  ** MERGED: {flyer_id} [{done_f}/{total_f} flyers]")

        return {
            'page': page_id,
            'success': success,
            'error': None
        }

    except KeyboardInterrupt:
        raise
    except Exception as e:
        with progress_lock:
            progress['completed_pages'] += 1
            progress['failed'].append(page_id)

        print(f"  !! FAILED: {page_id} — {e}")
        return {
            'page': page_id,
            'success': False,
            'error': str(e)
        }


def main():
    parser = argparse.ArgumentParser(
        description='Batch extraction for all flyers',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --dry-run                  # Show what would be extracted
  %(prog)s --clean                    # Delete outputs, extract everything
  %(prog)s --concurrency 3            # 3 flyers in parallel
  %(prog)s --retailer metro           # Only extract Metro flyers
  %(prog)s --date 20260212            # Only extract flyers from this date
        """
    )

    parser.add_argument(
        '--concurrency', type=int, default=4,
        help='Number of pages to process in parallel (default: 4). '
             'Higher values risk 429 rate limits.'
    )
    parser.add_argument(
        '--debug', action='store_true',
        help='Enable debug mode for all extractions'
    )
    parser.add_argument(
        '--dry-run', action='store_true',
        help='Show what would be extracted without doing it'
    )
    parser.add_argument(
        '--clean', action='store_true',
        help='Delete all existing outputs before starting'
    )
    parser.add_argument(
        '--retailer', type=str, choices=sorted(RETAILERS),
        help='Only process flyers for this retailer'
    )
    parser.add_argument(
        '--date', type=str,
        help='Only process flyers for this date (YYYYMMDD)'
    )

    args = parser.parse_args()

    print("=" * 60)
    print("  BATCH EXTRACTION")
    print("=" * 60)
    print()

    # Clean if requested
    if args.clean:
        if OUTPUT_DIR.exists():
            file_count = len(list(OUTPUT_DIR.glob("*.json")))
            print(f"Deleting {file_count} existing output files in {OUTPUT_DIR}...")
            for f in OUTPUT_DIR.glob("*.json"):
                f.unlink()
            print("Done.\n")
        else:
            print(f"No output directory found at {OUTPUT_DIR}\n")

    # Ensure output directory exists
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Scan flyers
    print("Scanning flyers...")
    work_items = scan_flyers(FLYERS_DIR, OUTPUT_DIR, args.retailer, args.date)

    # Separate items with work from fully completed ones
    items_with_work = [w for w in work_items if w['missing_pages']]
    items_complete = [w for w in work_items if not w['missing_pages']]

    # Summary
    total_pages_to_extract = sum(len(w['missing_pages']) for w in items_with_work)
    total_pages_done = sum(len(w['completed_pages']) for w in work_items)
    total_pages_all = sum(w['total_pages'] for w in work_items)

    print(f"\nFlyers found: {len(work_items)}")
    print(f"Already complete: {len(items_complete)} flyers")
    print(f"Need extraction: {len(items_with_work)} flyers")
    print(f"Pages: {total_pages_done} done / {total_pages_all} total ({total_pages_to_extract} to extract)")
    print(f"Concurrency: {args.concurrency} pages in parallel")
    print()

    if not items_with_work:
        print("Nothing to extract. All flyers are complete!")
        return

    # Display work queue
    print("Work queue:")
    print("-" * 60)
    for item in items_with_work:
        missing = len(item['missing_pages'])
        total = item['total_pages']
        done = len(item['completed_pages'])
        print(f"  {item['retailer']}_{item['date']}: {missing} pages to extract ({done}/{total} done)")
    print("-" * 60)
    print()

    if args.dry_run:
        print("Dry run complete. Use without --dry-run to start extraction.")
        return

    # Flatten into individual page work items
    page_items = []
    for item in items_with_work:
        flyer_id = f"{item['retailer']}_{item['date']}"
        flyer_page_tracker[flyer_id] = {
            'total': len(item['missing_pages']),
            'done': set(),
            'total_pages_in_pdf': item['total_pages'],
        }
        for page in item['missing_pages']:
            page_items.append({
                'pdf_path': item['pdf_path'],
                'retailer': item['retailer'],
                'date': item['date'],
                'page': page,
                'total_pages': item['total_pages'],
            })

    # Estimate time
    est_minutes_per_page = 3  # ~3 minutes per page with all 6 steps
    est_total_minutes = total_pages_to_extract * est_minutes_per_page / args.concurrency
    est_hours = est_total_minutes / 60
    print(f"Estimated time: ~{est_hours:.1f} hours ({total_pages_to_extract} pages x ~{est_minutes_per_page}min / {args.concurrency} concurrent)")
    print()

    # Initialize progress
    progress['total_flyers'] = len(items_with_work)
    progress['total_pages'] = total_pages_to_extract
    progress['start_time'] = time.time()

    # Process with page-level parallelism
    results = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as executor:
            future_to_page = {
                executor.submit(extract_page, page_item, OUTPUT_DIR, args.debug): page_item
                for page_item in page_items
            }

            for future in concurrent.futures.as_completed(future_to_page):
                page_item = future_to_page[future]
                try:
                    result = future.result()
                    results.append(result)
                except KeyboardInterrupt:
                    raise
                except Exception as e:
                    page_id = f"{page_item['retailer']}_{page_item['date']}_page{page_item['page']}"
                    results.append({
                        'page': page_id,
                        'success': False,
                        'error': str(e)
                    })

    except KeyboardInterrupt:
        print("\n\nInterrupted by user. Partial results saved.")
        print("Re-run the script to resume from where it left off.\n")

    # Final summary
    elapsed = time.time() - progress['start_time']
    elapsed_min = elapsed / 60

    print()
    print("=" * 60)
    print("  BATCH EXTRACTION COMPLETE")
    print("=" * 60)
    print()
    print(f"  Time: {elapsed_min:.1f} minutes ({elapsed_min/60:.1f} hours)")

    successful = [r for r in results if r.get('success')]
    failed = [r for r in results if not r.get('success')]

    print(f"  Pages completed: {len(successful)}/{total_pages_to_extract}")
    print(f"  Flyers merged: {progress['completed_flyers']}/{len(items_with_work)}")
    print(f"  Failed: {len(failed)}")

    if failed:
        print()
        print("  Failed pages:")
        for f in failed:
            print(f"    - {f['page']}: {f.get('error', 'unknown')}")

    if len(successful) > 0 and elapsed > 0:
        print(f"\n  Rate: {len(successful) / elapsed_min:.1f} pages/min")

    print()


if __name__ == "__main__":
    main()
