#!/usr/bin/env python3
"""
Crop-First extraction pipeline using Claude Code CLI.

Automated alternative to the GPT-5.2 extraction pipeline.
Uses `claude -p` (pipe mode) to extract products from quarter-width crop images.
Free with Claude Code Max plan.

Phases:
    --prepare   : Download flyers + generate crop images
    --extract   : Automated extraction via claude -p (one page at a time)
    --finalize  : Classify raw JSON + normalize + load DB
    --full      : All three phases sequentially

Usage:
    python run_cropfirst_pipeline.py --prepare
    python run_cropfirst_pipeline.py --extract --retailer adonis
    python run_cropfirst_pipeline.py --extract --delay 60
    python run_cropfirst_pipeline.py --finalize
    python run_cropfirst_pipeline.py --full
    python run_cropfirst_pipeline.py --full --retailer metro
"""

import argparse
import json
import logging
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

# ─── Directories ────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent
FLYERS_DIR = PROJECT_ROOT / "data" / "flyers"
SECTIONS_DIR = PROJECT_ROOT / "data" / "ocr_sections"
RAW_DIR = PROJECT_ROOT / "data" / "output_raw"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
PROMPT_FILE = PROJECT_ROOT / "config" / "cropfirst_extraction_prompt.txt"
LOG_FILE = PROJECT_ROOT / "data" / "cropfirst_pipeline.log"

RETAILERS = ["adonis", "iga", "maxi", "metro", "provigo", "superc"]

# ─── Logging ─────────────────────────────────────────────────────────

def setup_logging():
    """Configure logging to both console and file."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(LOG_FILE, mode="a"),
        ],
    )
    return logging.getLogger("cropfirst")

log = setup_logging()


# ─── Utility functions ──────────────────────────────────────────────

def get_latest_date(retailer_filter: str = None) -> str:
    """Find the most recent flyer date across all (or filtered) retailers."""
    dates = set()
    for pdf in FLYERS_DIR.glob("*.pdf"):
        parts = pdf.stem.split("_")
        if len(parts) == 2:
            retailer, date = parts
            if retailer_filter and retailer != retailer_filter:
                continue
            dates.add(date)
    return max(dates) if dates else None


def get_flyers_for_date(date: str, retailer_filter: str = None) -> list[dict]:
    """Get all flyer PDFs for a specific date."""
    flyers = []
    for retailer in RETAILERS:
        if retailer_filter and retailer != retailer_filter:
            continue
        pdf = FLYERS_DIR / f"{retailer}_{date}.pdf"
        if pdf.exists():
            flyers.append({"retailer": retailer, "date": date, "pdf_path": pdf})
    return flyers


def get_pending_extractions(date: str, retailer_filter: str = None) -> list[dict]:
    """Get list of (retailer, date, page) tuples that need extraction."""
    pending = []
    for flyer in get_flyers_for_date(date, retailer_filter):
        retailer = flyer["retailer"]
        manifest_path = SECTIONS_DIR / f"{retailer}_{date}" / "manifest.json"
        if not manifest_path.exists():
            continue
        with open(manifest_path) as f:
            manifest = json.load(f)
        for page_str in sorted(manifest.get("pages", {}).keys(), key=int):
            page_num = int(page_str)
            # Check if raw extraction already exists
            raw_pattern = f"{retailer}_{date}_page{page_num}_cropfirst*.json"
            existing = list(RAW_DIR.glob(raw_pattern))
            if not existing:
                pending.append({
                    "retailer": retailer,
                    "date": date,
                    "page": page_num,
                    "manifest": manifest,
                })
    return pending


def build_page_prompt(retailer: str, date: str, page_num: int, manifest: dict) -> str:
    """Build the per-page extraction prompt with image paths."""
    flyer_dir = SECTIONS_DIR / f"{retailer}_{date}"
    page_info = manifest["pages"].get(str(page_num), {})

    # Build crop file list
    crops = page_info.get("crops", [])
    crop_lines = []
    for c in sorted(crops, key=lambda x: (x["row"], x["col"])):
        crop_path = flyer_dir / c["file"]
        crop_lines.append(f"- {crop_path}")

    # Build section file list
    sections = page_info.get("sections", [])
    section_lines = []
    for s in sections:
        section_path = flyer_dir / s["file"]
        section_lines.append(f"- {section_path}")

    # Output path
    output_path = RAW_DIR / f"{retailer}_{date}_page{page_num}_cropfirst_2pass.json"

    prompt = f"""Extrais tous les produits de la page {page_num} de la circulaire {retailer} du {date}.

Images des crops (lis-les TOUTES avec le Read tool, dans l'ordre r1c1 a r6c4):
{chr(10).join(crop_lines)}

Sections de contexte (pour verification du decompte et gaps de prix):
{chr(10).join(section_lines)}

IMPORTANT: Remplace RETAILER par "{retailer}", DATE par "{date}", PAGE_NUM par {page_num} dans le JSON de sortie.

Ecris le resultat dans:
{output_path}"""

    return prompt


# ─── Phase 1: Prepare ──────────────────────────────────────────────

def phase_prepare(date: str, retailer_filter: str = None, force: bool = False):
    """Download flyers and generate crop images. Skips retailers with existing crops."""
    log.info("=" * 60)
    log.info("PHASE 1: PREPARE (download + generate crops)")
    log.info("=" * 60)

    # Step 1: Download flyers for this week
    log.info("Downloading flyers...")
    try:
        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "src" / "download_flyers.py")],
            capture_output=True, text=True, timeout=300,
            cwd=str(PROJECT_ROOT),
        )
        if result.returncode == 0:
            log.info("  Download complete.")
        else:
            log.warning(f"  Download warning (exit {result.returncode})")
    except Exception as e:
        log.warning(f"  Download error: {e}. Continuing with existing PDFs...")

    # Re-detect date after download (new PDFs may have appeared)
    actual_date = date or get_latest_date(retailer_filter)
    if not actual_date:
        log.error("No flyer PDFs found.")
        return None
    log.info(f"Target date: {actual_date}")

    # Step 2: Generate crops (skip if manifest already exists)
    log.info("Generating crop images...")
    flyers = get_flyers_for_date(actual_date, retailer_filter)
    if not flyers:
        log.warning(f"  No flyers found for {actual_date}")
        return actual_date

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    for flyer in flyers:
        retailer = flyer["retailer"]
        pdf_path = flyer["pdf_path"]
        manifest_path = SECTIONS_DIR / f"{retailer}_{actual_date}" / "manifest.json"

        # Skip if crops already generated (manifest exists)
        if manifest_path.exists() and not force:
            log.info(f"  Skip {retailer}: crops already generated")
            continue

        log.info(f"  Generating crops for {retailer}_{actual_date}...")
        try:
            from src.ocr_pipeline.prepare_sections import prepare_flyer
            prepare_flyer(pdf_path, output_dir=SECTIONS_DIR, force=force)
        except Exception as e:
            log.error(f"  ERROR generating crops for {retailer}: {e}")

    # Summary
    pending = get_pending_extractions(actual_date, retailer_filter)
    log.info(f"Prepare complete: {len(pending)} pages ready for extraction")
    return actual_date


# ─── Phase 2: Extract ──────────────────────────────────────────────

def phase_extract(
    date: str,
    retailer_filter: str = None,
    delay: int = 45,
    max_retries: int = 3,
    model: str = "opus",
    max_turns: int = 35,
    dry_run: bool = False,
):
    """Automated extraction via claude -p CLI with hang detection."""
    log.info("=" * 60)
    log.info("PHASE 2: EXTRACT (automated via claude -p)")
    log.info("=" * 60)

    if not PROMPT_FILE.exists():
        log.error(f"System prompt file not found: {PROMPT_FILE}")
        return

    pending = get_pending_extractions(date, retailer_filter)
    if not pending:
        log.info("  No pending pages to extract.")
        return

    log.info(f"  Pages to extract: {len(pending)}")
    log.info(f"  Model: {model}, Delay: {delay}s, Max retries: {max_retries}")

    if dry_run:
        for p in pending:
            log.info(f"    {p['retailer']}_{p['date']} page {p['page']}")
        return

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    extracted = 0
    failed = 0
    current_retailer = None

    for i, page_info in enumerate(pending):
        retailer = page_info["retailer"]
        page_date = page_info["date"]
        page_num = page_info["page"]
        manifest = page_info["manifest"]

        # Visual separator between retailers
        if retailer != current_retailer:
            current_retailer = retailer
            log.info(f"\n--- {retailer.upper()} ---")

        prompt = build_page_prompt(retailer, page_date, page_num, manifest)
        output_file = RAW_DIR / f"{retailer}_{page_date}_page{page_num}_cropfirst_2pass.json"

        log.info(f"  [{i+1}/{len(pending)}] {retailer} page {page_num}...")

        success = False
        for attempt in range(1, max_retries + 1):
            t0 = time.time()
            ok = run_claude_extraction(prompt, model=model, max_turns=max_turns)
            elapsed = time.time() - t0

            if ok and output_file.exists():
                # Validate the output file
                try:
                    with open(output_file) as f:
                        data = json.load(f)
                    items = data.get("items", [])
                    log.info(f"    OK ({len(items)} items, {elapsed:.0f}s)")
                    success = True
                    break
                except (json.JSONDecodeError, KeyError) as e:
                    log.warning(f"    Invalid JSON ({e}), retrying...")
                    output_file.unlink(missing_ok=True)
            else:
                log.warning(f"    Attempt {attempt}/{max_retries} failed ({elapsed:.0f}s)")

            if attempt < max_retries:
                wait = min(delay * attempt, 120)
                log.info(f"    Retrying in {wait}s...")
                time.sleep(wait)

        if success:
            extracted += 1
        else:
            log.error(f"    FAILED after {max_retries} attempts")
            failed += 1

        # Rate limit pacing (skip after last page)
        if i < len(pending) - 1:
            log.info(f"    Waiting {delay}s...")
            time.sleep(delay)

    log.info(f"\nExtraction complete: {extracted} OK, {failed} failed out of {len(pending)}")


def run_claude_extraction(prompt: str, model: str = "opus", max_turns: int = 35) -> bool:
    """Call claude -p with the extraction prompt. Returns True if exit code 0."""
    cmd = [
        "claude", "-p",
        "--model", model,
        "--max-turns", str(max_turns),
        "--allowedTools", "Read,Write",
        "--append-system-prompt-file", str(PROMPT_FILE),
        "--dangerously-skip-permissions",
        "--no-session-persistence",
        "--setting-sources", "user",  # Skip CLAUDE.md to avoid token bloat
    ]

    # Clean environment: remove Claude Code IPC vars
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("CLAUDE") or key.startswith("CLAUDECODE"):
            env.pop(key)
    # Extraction needs high output token limit (24 crops + JSON output)
    env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = "128000"

    try:
        result = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            timeout=600,  # 10 min max per page
            cwd=str(PROJECT_ROOT),
            env=env,
        )
        if result.returncode != 0:
            err = result.stderr.strip() if result.stderr else "no stderr"
            log.warning(f"    claude exit {result.returncode}: {err[:150]}")
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        log.warning("    Timeout (600s) — killing")
        return False
    except FileNotFoundError:
        log.error("'claude' CLI not found. Install Claude Code first.")
        sys.exit(1)
    except Exception as e:
        log.error(f"    Unexpected error: {e}")
        return False


# ─── Phase 3: Finalize ─────────────────────────────────────────────

def phase_finalize(date: str, retailer_filter: str = None):
    """Classify raw extractions, normalize, and load DB."""
    log.info("=" * 60)
    log.info("PHASE 3: FINALIZE (classify + normalize + load DB)")
    log.info("=" * 60)

    # Step 1: Classify raw JSON files
    log.info("Classifying raw extractions...")
    from src.ocr_pipeline.classify_raw import classify_all_pending
    created = classify_all_pending(raw_dir=RAW_DIR, output_dir=OUTPUT_DIR)
    if created:
        log.info(f"  Created {len(created)} output files")
        for f in created:
            log.info(f"    {f}")
    else:
        log.info("  No new files to classify (all already done)")

    # Step 2: Normalize
    log.info("Normalizing...")
    norm_cmd = [sys.executable, str(PROJECT_ROOT / "normalize_outputs.py")]
    if retailer_filter:
        norm_cmd += ["--retailer", retailer_filter]
    try:
        result = subprocess.run(
            norm_cmd, capture_output=True, text=True, timeout=600,
            cwd=str(PROJECT_ROOT),
        )
        if result.returncode == 0:
            for line in result.stdout.split("\n"):
                if any(kw in line.lower() for kw in ["normalized", "products", "skip", "error"]):
                    log.info(f"  {line.strip()}")
        else:
            log.warning(f"  Normalization warning (exit {result.returncode})")
            if result.stderr:
                log.warning(f"  {result.stderr[:300]}")
    except Exception as e:
        log.error(f"  Normalization error: {e}")

    # Step 3: Load DB
    log.info("Loading database...")
    try:
        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "src" / "load_db.py")],
            capture_output=True, text=True, timeout=300,
            cwd=str(PROJECT_ROOT),
        )
        if result.returncode == 0:
            for line in result.stdout.split("\n"):
                if any(kw in line.lower() for kw in ["loaded", "skip", "insert", "products", "error"]):
                    log.info(f"  {line.strip()}")
        else:
            log.warning(f"  DB load warning (exit {result.returncode})")
            if result.stderr:
                log.warning(f"  {result.stderr[:300]}")
    except Exception as e:
        log.error(f"  DB load error: {e}")

    log.info("Finalize complete.")


# ─── Main ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Crop-First extraction pipeline using Claude Code CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --prepare                    Generate crops for latest week
  %(prog)s --extract --retailer adonis  Extract one retailer
  %(prog)s --extract --delay 60         Slower pacing for rate limits
  %(prog)s --finalize                   Classify + normalize + load DB
  %(prog)s --full                       Complete pipeline
  %(prog)s --full --retailer metro      Single retailer, full pipeline
        """,
    )

    # Phase selection
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--prepare", action="store_true", help="Phase 1: download + generate crops")
    phase.add_argument("--extract", action="store_true", help="Phase 2: extract via claude -p")
    phase.add_argument("--finalize", action="store_true", help="Phase 3: classify + normalize + load")
    phase.add_argument("--full", action="store_true", help="All three phases")

    # Filters
    parser.add_argument("--retailer", help="Process only this retailer")
    parser.add_argument("--date", help="Target date (default: latest available)")

    # Extract options
    parser.add_argument("--delay", type=int, default=45,
                        help="Seconds between pages for rate limiting (default: 45)")
    parser.add_argument("--model", default="opus", choices=["opus", "sonnet", "haiku"],
                        help="Claude model for extraction (default: opus)")
    parser.add_argument("--max-turns", type=int, default=35,
                        help="Max agentic turns per page (default: 35)")
    parser.add_argument("--max-retries", type=int, default=3,
                        help="Max retries per failed page (default: 3)")

    # Other
    parser.add_argument("--force", action="store_true", help="Force regeneration of crops")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done")

    args = parser.parse_args()

    # Determine target date
    date = args.date or get_latest_date(args.retailer)

    t0 = time.time()

    if args.prepare or args.full:
        date = phase_prepare(date, args.retailer, args.force)
        if not date:
            sys.exit(1)

    if args.extract or args.full:
        if not date:
            date = get_latest_date(args.retailer)
        if not date:
            log.error("No date available for extraction")
            sys.exit(1)
        phase_extract(
            date, args.retailer,
            delay=args.delay,
            max_retries=args.max_retries,
            model=args.model,
            max_turns=args.max_turns,
            dry_run=args.dry_run,
        )

    if args.finalize or args.full:
        if not date:
            date = get_latest_date(args.retailer)
        phase_finalize(date, args.retailer)

    elapsed = time.time() - t0
    log.info(f"\nTotal time: {elapsed / 60:.1f} minutes")


if __name__ == "__main__":
    main()
