#!/usr/bin/env python3
"""
Crop-First extraction pipeline using Anthropic Batch API.

Uses Claude Opus 4.6 via the Batch API (50% cost discount) with prompt caching.
Replacement for the unreliable `claude -p` subprocess approach.

Phases:
    --estimate    : Count tokens + estimate cost (FREE, no extraction)
    --prepare     : Generate crop images from PDF flyers
    --extract     : Submit batch + poll + save results
    --finalize    : classify_raw + normalize + load DB
    --full        : All phases sequentially (prepare → extract → finalize)
    --benchmark   : Extract 14 GT test pages, compare accuracy vs cropfirst baseline

Usage:
    python run_batch_cropfirst.py --estimate --date 20260312
    python run_batch_cropfirst.py --estimate --benchmark
    python run_batch_cropfirst.py --benchmark
    python run_batch_cropfirst.py --full --date 20260312
    python run_batch_cropfirst.py --extract --date 20260312 --retailer adonis
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

# Load .env before importing anthropic (needs ANTHROPIC_API_KEY)
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / ".env")

import anthropic

# ─── Paths ───────────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent
FLYERS_DIR = PROJECT_ROOT / "data" / "flyers"
SECTIONS_DIR = PROJECT_ROOT / "data" / "ocr_sections"
RAW_DIR = PROJECT_ROOT / "data" / "output_raw"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
PROMPT_FILE = PROJECT_ROOT / "config" / "cropfirst_batch_prompt.txt"
LOG_FILE = PROJECT_ROOT / "data" / "batch_cropfirst.log"

TEST_DIR = PROJECT_ROOT / "data" / "train_and_test_data" / "test"
TEST_SET_PATH = TEST_DIR / "test_set.json"
BENCHMARK_RESULTS_DIR = TEST_DIR / "results_cropfirst_batch"
BENCHMARK_REPORT_PATH = TEST_DIR / "ACCURACY_REPORT_CROPFIRST_BATCH.md"

MODEL = "claude-opus-4-6"
RETAILERS = ["adonis", "iga", "maxi", "metro", "provigo", "superc"]

# ─── Logging ─────────────────────────────────────────────────────────────────

log = logging.getLogger("batch_cropfirst")


def setup_logging():
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(LOG_FILE, mode="a"),
        ],
    )


# ─── Helpers ─────────────────────────────────────────────────────────────────

def load_system_prompt() -> str:
    with open(PROMPT_FILE) as f:
        return f.read()


def find_flyer_pages(date: str, retailer: str = None) -> list[dict]:
    """Find all pages for flyers matching the given date and optional retailer."""
    pages = []
    retailers = [retailer] if retailer else RETAILERS

    for r in retailers:
        pdf_path = FLYERS_DIR / f"{r}_{date}.pdf"
        if not pdf_path.exists():
            log.warning(f"  PDF not found: {pdf_path.name}")
            continue

        flyer_dir = SECTIONS_DIR / f"{r}_{date}"
        manifest_path = flyer_dir / "manifest.json"
        if not manifest_path.exists():
            log.warning(f"  Manifest not found: {manifest_path}")
            continue

        with open(manifest_path) as f:
            manifest = json.load(f)

        for page_num in manifest["pages"]:
            pages.append({
                "retailer": r,
                "date": date,
                "page": int(page_num),
                "flyer_dir": flyer_dir,
                "manifest": manifest,
            })

    return pages


def _prepare_test_set_crops():
    """Ensure crop images exist for all test set pages.

    Regenerates crops from PDFs if specific page crops are missing.
    Uses page_filter to only generate the needed pages.
    """
    with open(TEST_SET_PATH) as f:
        test_set = json.load(f)

    # Group pages by flyer
    from collections import defaultdict
    flyer_pages = defaultdict(list)
    for p in test_set["pages"]:
        flyer_pages[(p["retailer"], p["date"])].append(p["page"])

    sys.path.insert(0, str(PROJECT_ROOT))
    from src.ocr_pipeline.prepare_sections import prepare_flyer

    for (retailer, date), pages_needed in sorted(flyer_pages.items()):
        flyer_dir = SECTIONS_DIR / f"{retailer}_{date}"
        crops_dir = flyer_dir / "crops"

        # Check which specific pages are missing
        missing_pages = []
        for page_num in pages_needed:
            crop_file = crops_dir / f"page{page_num}_r1c1.jpg"
            if not crop_file.exists():
                missing_pages.append(page_num)

        if not missing_pages:
            log.info(f"  Crops exist: {retailer}_{date} (pages {pages_needed})")
            continue

        pdf_path = FLYERS_DIR / f"{retailer}_{date}.pdf"
        if not pdf_path.exists():
            log.error(f"  PDF not found: {pdf_path.name}")
            continue

        log.info(f"  Generating crops for {retailer}_{date} pages {missing_pages}...")
        for page_num in missing_pages:
            prepare_flyer(pdf_path, output_dir=SECTIONS_DIR, page_filter=page_num)


def load_test_set_pages() -> list[dict]:
    """Load the 14 test set pages for benchmarking."""
    with open(TEST_SET_PATH) as f:
        test_set = json.load(f)

    pages = []
    for p in test_set["pages"]:
        r, date, page_num = p["retailer"], p["date"], p["page"]
        flyer_dir = SECTIONS_DIR / f"{r}_{date}"
        manifest_path = flyer_dir / "manifest.json"

        if not manifest_path.exists():
            log.warning(f"  Manifest missing for {r}_{date} — need to run --prepare first")
            continue

        with open(manifest_path) as f:
            manifest = json.load(f)

        pages.append({
            "retailer": r,
            "date": date,
            "page": page_num,
            "flyer_dir": flyer_dir,
            "manifest": manifest,
        })

    return pages


def get_flyer_dirs_and_manifests(pages: list[dict]) -> tuple[dict, dict]:
    """Extract unique flyer_dirs and manifests from pages list."""
    flyer_dirs = {}
    manifests = {}
    for p in pages:
        key = f"{p['retailer']}_{p['date']}"
        flyer_dirs[key] = p["flyer_dir"]
        manifests[key] = p["manifest"]
    return flyer_dirs, manifests


# ─── Phase: Prepare ─────────────────────────────────────────────────────────

def phase_prepare(date: str, retailer: str = None):
    """Generate crop images from PDF flyers."""
    log.info("=" * 60)
    log.info("PHASE: PREPARE (generate crops)")
    log.info("=" * 60)

    sys.path.insert(0, str(PROJECT_ROOT))
    from src.ocr_pipeline.prepare_sections import prepare_flyer

    retailers = [retailer] if retailer else RETAILERS
    for r in retailers:
        pdf_path = FLYERS_DIR / f"{r}_{date}.pdf"
        if not pdf_path.exists():
            log.warning(f"  Skip {r}_{date}: PDF not found")
            continue

        flyer_dir = SECTIONS_DIR / f"{r}_{date}"
        manifest_path = flyer_dir / "manifest.json"
        if manifest_path.exists():
            log.info(f"  Skip {r}_{date}: crops already exist")
            continue

        log.info(f"  Preparing {r}_{date}...")
        prepare_flyer(pdf_path, output_dir=SECTIONS_DIR)
        log.info(f"  Done: {r}_{date}")


# ─── Phase: Estimate ─────────────────────────────────────────────────────────

def phase_estimate(pages: list[dict]):
    """Count tokens and estimate cost (FREE)."""
    log.info("=" * 60)
    log.info("PHASE: ESTIMATE (token counting — FREE)")
    log.info("=" * 60)

    from src.ocr_pipeline.batch_extract import estimate_batch_cost

    client = anthropic.Anthropic()
    system_prompt = load_system_prompt()
    flyer_dirs, manifests = get_flyer_dirs_and_manifests(pages)

    estimate = estimate_batch_cost(
        client, MODEL, system_prompt, pages, flyer_dirs, manifests,
    )

    log.info("")
    log.info("Cost Estimate (Batch API):")
    log.info(f"  Pages:              {estimate['total_pages']}")
    log.info(f"  Sampled pages:      {estimate['sampled_pages']}")
    log.info(f"  Avg input tokens:   {estimate['avg_input_tokens']:,}")
    log.info(f"  Total input tokens: {estimate['total_input_tokens']:,}")
    log.info(f"  Est output tokens:  {estimate['total_output_tokens_est']:,}")
    log.info(f"  Input cost:         ${estimate['input_cost']:.2f}")
    log.info(f"  Output cost:        ${estimate['output_cost']:.2f}")
    log.info(f"  Cache cost:         ${estimate['cache_cost']:.4f}")
    log.info(f"  TOTAL:              ${estimate['total_cost']:.2f}")
    log.info("")

    return estimate


# ─── Phase: Extract ──────────────────────────────────────────────────────────

def phase_extract(pages: list[dict], output_dir: Path = RAW_DIR, suffix: str = "cropfirst_batch"):
    """Submit batch, poll for completion, parse and save results."""
    log.info("=" * 60)
    log.info("PHASE: EXTRACT (Batch API)")
    log.info("=" * 60)

    from src.ocr_pipeline.batch_extract import (
        build_batch_requests, submit_batch, poll_batch, parse_batch_results,
    )

    # Filter out already-extracted pages
    pending = []
    for p in pages:
        output_path = output_dir / f"{p['retailer']}_{p['date']}_page{p['page']}_{suffix}.json"
        if output_path.exists():
            log.info(f"  Skip {output_path.name}: already extracted")
        else:
            pending.append(p)

    if not pending:
        log.info("  All pages already extracted — nothing to do")
        return []

    log.info(f"  {len(pending)} pages to extract")

    client = anthropic.Anthropic()
    system_prompt = load_system_prompt()
    flyer_dirs, manifests = get_flyer_dirs_and_manifests(pending)

    # Build and submit batch
    requests = build_batch_requests(
        pending, MODEL, system_prompt, flyer_dirs, manifests,
    )
    batch_id = submit_batch(client, requests)

    # Poll until done
    log.info(f"  Polling batch {batch_id}...")
    status = poll_batch(client, batch_id, check_interval=60)

    if status["processing_status"] != "ended":
        log.error(f"  Batch did not complete: {status}")
        return []

    log.info(f"  Batch completed: {status['succeeded']} succeeded, {status['errored']} errored")

    # Parse results
    created = parse_batch_results(client, batch_id, output_dir, suffix=suffix)
    log.info(f"  Saved {len(created)} result files to {output_dir}/")

    return created


# ─── Phase: Extract for Benchmark ───────────────────────────────────────────

def phase_extract_benchmark(pages: list[dict], resume_batch_id: str = None):
    """Extract test pages and save in benchmark-compatible format."""
    log.info("=" * 60)
    log.info("PHASE: EXTRACT BENCHMARK (14 test pages)")
    log.info("=" * 60)

    from src.ocr_pipeline.batch_extract import (
        build_batch_requests, submit_batch, poll_batch,
        parse_batch_results_to_benchmark,
    )

    client = anthropic.Anthropic()

    if resume_batch_id:
        # Resume from existing batch
        batch_id = resume_batch_id
        log.info(f"  Resuming from batch {batch_id}")
    else:
        # Filter already-extracted
        pending = []
        for p in pages:
            output_path = BENCHMARK_RESULTS_DIR / f"{p['retailer']}_{p['date']}_page{p['page']}.json"
            if output_path.exists():
                log.info(f"  Skip {output_path.name}: already extracted")
            else:
                pending.append(p)

        if not pending:
            log.info("  All benchmark pages already extracted")
            return

        log.info(f"  {len(pending)} pages to extract")

        system_prompt = load_system_prompt()
        flyer_dirs, manifests = get_flyer_dirs_and_manifests(pending)

        requests = build_batch_requests(
            pending, MODEL, system_prompt, flyer_dirs, manifests,
        )
        batch_id = submit_batch(client, requests)

    # Save batch ID for resume
    batch_id_file = PROJECT_ROOT / "data" / "last_benchmark_batch_id.txt"
    batch_id_file.write_text(batch_id)
    log.info(f"  Batch ID saved to {batch_id_file}")

    log.info(f"  Polling batch {batch_id}...")
    status = poll_batch(client, batch_id, check_interval=30)

    if status["processing_status"] != "ended":
        log.error(f"  Batch did not complete: {status}")
        log.error(f"  Resume later with: python run_batch_cropfirst.py --benchmark --batch-id {batch_id}")
        return

    log.info(f"  Batch completed: {status['succeeded']} succeeded, {status['errored']} errored")

    created = parse_batch_results_to_benchmark(client, batch_id, BENCHMARK_RESULTS_DIR)
    log.info(f"  Saved {len(created)} benchmark result files")


# ─── Phase: Benchmark ───────────────────────────────────────────────────────

def phase_benchmark():
    """Run accuracy comparison against ground truth."""
    log.info("=" * 60)
    log.info("PHASE: BENCHMARK (accuracy comparison)")
    log.info("=" * 60)

    # Import the benchmark module and run with our results dir
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    import benchmark_accuracy_cropfirst as bm

    # Override the results dir to point to batch results
    original_results_dir = bm.RESULTS_DIR
    bm.RESULTS_DIR = str(BENCHMARK_RESULTS_DIR)

    # Run comparison
    global_counts, page_stats, retailer_stats = bm.run_comparison()

    if not page_stats:
        log.error("  No pages to evaluate — extract first")
        return

    # Generate report
    report = bm.generate_report(global_counts, page_stats, retailer_stats)

    # Patch the report header to identify it as Batch API
    report = report.replace(
        "**Model**: Claude Code (Opus 4.6 vision, zero-cost via Max plan)",
        "**Model**: Claude Opus 4.6 via Batch API ($2.50/MTok input, $12.50/MTok output)",
    )

    with open(BENCHMARK_REPORT_PATH, "w") as f:
        f.write(report)

    log.info(f"  Report saved to {BENCHMARK_REPORT_PATH}")

    # Restore original
    bm.RESULTS_DIR = original_results_dir

    # Print comparison vs existing cropfirst
    gc = global_counts
    gc_gpt, _ = bm.evaluate_gpt52()

    # Load existing cropfirst results for comparison
    existing_report = TEST_DIR / "ACCURACY_REPORT_CROPFIRST.md"
    existing_metrics = _parse_accuracy_report(existing_report)

    print()
    print("=" * 70)
    print("BATCH API vs MANUAL CROPFIRST (Recall)")
    print("=" * 70)
    print(f"{'Attribute':<20} {'Batch API':>12} {'Manual CF':>12} {'Delta':>10}")
    print("-" * 55)

    nr, _, _ = bm.compute_rpf(gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    cf_nr = existing_metrics.get("names_recall")
    print(f"{'Names':<20} {bm.fmt(nr):>12} {bm.fmt(cf_nr):>12} {_delta(nr, cf_nr):>10}")

    for attr, label in [("origin", "Origins"), ("quantity", "Quantities"),
                        ("price", "Sale Prices"), ("regular_price", "Reg. Prices")]:
        r, _, _ = bm.compute_rpf(gc[attr]["correct"], gc[attr]["gt_with"], gc[attr]["ext_with"])
        cf_r = existing_metrics.get(f"{attr}_recall")
        print(f"{label:<20} {bm.fmt(r):>12} {bm.fmt(cf_r):>12} {_delta(r, cf_r):>10}")

    print()


def _delta(a, b):
    if a is None or b is None:
        return ""
    d = a - b
    return f"{'+' if d >= 0 else ''}{d:.1f}pp"


def _parse_accuracy_report(report_path: Path) -> dict:
    """Parse key metrics from an existing ACCURACY_REPORT_CROPFIRST.md."""
    metrics = {}
    if not report_path.exists():
        return metrics

    with open(report_path) as f:
        text = f.read()

    import re
    # Parse the overall metrics table
    attr_map = {
        "Product Names": "names",
        "Origins (produce)": "origin",
        "Quantities": "quantity",
        "Sale Prices": "price",
        "Regular Prices": "regular_price",
    }

    for line in text.split("\n"):
        for label, key in attr_map.items():
            if f"**{label}**" in line:
                # Extract recall (6th field in the pipe-delimited table)
                parts = [p.strip() for p in line.split("|")]
                for p in parts:
                    m = re.match(r'\*\*(\d+\.\d+)%\*\*', p)
                    if m and f"{key}_recall" not in metrics:
                        metrics[f"{key}_recall"] = float(m.group(1))
                        break

    return metrics


# ─── Phase: Finalize ─────────────────────────────────────────────────────────

def phase_finalize(date: str, retailer: str = None):
    """Classify raw JSON + normalize + load DB."""
    log.info("=" * 60)
    log.info("PHASE: FINALIZE (classify + normalize + load DB)")
    log.info("=" * 60)

    sys.path.insert(0, str(PROJECT_ROOT))

    # Step 1: Classify raw → standard format
    from src.ocr_pipeline.classify_raw import classify_all_pending
    log.info("  Classifying raw files...")
    created = classify_all_pending(raw_dir=RAW_DIR, output_dir=OUTPUT_DIR)
    if created:
        log.info(f"  Created {len(created)} classified files")
    else:
        log.info("  No new files to classify")

    # Step 2: Normalize
    log.info("  Running normalization...")
    os.system(f"cd '{PROJECT_ROOT}' && python3 normalize_outputs.py")

    # Step 3: Load DB
    log.info("  Loading database...")
    os.system(f"cd '{PROJECT_ROOT}' && python3 src/load_db.py")

    log.info("  Finalize complete")


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Crop-First extraction via Anthropic Batch API",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Phase selection
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--estimate", action="store_true", help="Count tokens + estimate cost (FREE)")
    group.add_argument("--prepare", action="store_true", help="Generate crop images from PDFs")
    group.add_argument("--extract", action="store_true", help="Submit batch + poll + save results")
    group.add_argument("--finalize", action="store_true", help="classify_raw + normalize + load DB")
    group.add_argument("--full", action="store_true", help="All phases: prepare → extract → finalize")
    group.add_argument("--benchmark", action="store_true", help="Extract 14 GT test pages + accuracy comparison")

    # Filters
    parser.add_argument("--date", help="Flyer date (YYYYMMDD), e.g. 20260312")
    parser.add_argument("--retailer", help="Single retailer to process")
    parser.add_argument("--force", action="store_true", help="Re-extract even if results exist")
    parser.add_argument("--batch-id", help="Resume from existing batch ID (skip submission)")

    args = parser.parse_args()

    setup_logging()

    # Benchmark mode
    if args.benchmark:
        log.info("BENCHMARK MODE: 14 test pages vs ground truth")

        if args.force:
            import shutil
            if BENCHMARK_RESULTS_DIR.exists():
                shutil.rmtree(BENCHMARK_RESULTS_DIR)
                log.info("  Cleared existing benchmark results")

        # Ensure crops exist for test set flyers
        _prepare_test_set_crops()

        pages = load_test_set_pages()
        if not pages:
            log.error("No test pages found")
            sys.exit(1)

        log.info(f"  {len(pages)} test pages loaded")

        # Estimate cost (skip if resuming)
        if not args.batch_id:
            phase_estimate(pages)

        # Extract
        phase_extract_benchmark(pages, resume_batch_id=args.batch_id)

        # Run benchmark comparison
        phase_benchmark()
        return

    # Production modes require --date
    if not args.date and not args.benchmark:
        if args.estimate or args.prepare or args.extract or args.full:
            parser.error("--date is required for this mode")

    if args.estimate:
        pages = find_flyer_pages(args.date, args.retailer)
        if not pages:
            log.error(f"No pages found for date={args.date}")
            sys.exit(1)
        phase_estimate(pages)

    elif args.prepare:
        phase_prepare(args.date, args.retailer)

    elif args.extract:
        pages = find_flyer_pages(args.date, args.retailer)
        if not pages:
            log.error(f"No pages found for date={args.date}")
            sys.exit(1)
        phase_extract(pages)

    elif args.finalize:
        phase_finalize(args.date, args.retailer)

    elif args.full:
        phase_prepare(args.date, args.retailer)
        pages = find_flyer_pages(args.date, args.retailer)
        if not pages:
            log.error(f"No pages found after prepare")
            sys.exit(1)
        phase_estimate(pages)
        phase_extract(pages)
        phase_finalize(args.date, args.retailer)


if __name__ == "__main__":
    main()
