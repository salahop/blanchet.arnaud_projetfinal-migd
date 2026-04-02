#!/usr/bin/env python3
"""
Weekly pipeline orchestrator — chains download, extraction, normalization, and DB load
with quality gates, retry logic, cost tracking, and email notifications.

Usage:
    python3 run_weekly_pipeline.py                # Full pipeline run
    python3 run_weekly_pipeline.py --dry-run      # Show what would run
    python3 run_weekly_pipeline.py --step download # Run a single step
    python3 run_weekly_pipeline.py --skip-notify   # Skip email notification
    python3 run_weekly_pipeline.py --skip-smoke    # Skip smoke tests
    python3 run_weekly_pipeline.py --test-notify   # Send test notification and exit
"""

import argparse
import json
import logging
import os
import sys
import time
import threading
import concurrent.futures
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

# ── Project paths ────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

FLYERS_DIR = PROJECT_ROOT / "data" / "flyers"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
NORMALIZED_DIR = PROJECT_ROOT / "data" / "normalized_output"
CONFIG_PATH = PROJECT_ROOT / "config" / "pipeline_config.yaml"
LOG_DIR = PROJECT_ROOT / "logs"

logger = logging.getLogger("pipeline")


# ── Data classes ─────────────────────────────────────────────

@dataclass
class StepResult:
    step_name: str
    status: str = "pending"       # success, warning, failure
    metrics: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    duration_seconds: float = 0.0
    api_cost_usd: float = 0.0
    attempt: int = 1


class CostTracker:
    def __init__(self, budget):
        self.budget = budget
        self.entries = []

    @property
    def total(self):
        return sum(e["amount"] for e in self.entries)

    def add(self, step, amount, is_retry=False):
        self.entries.append({"step": step, "amount": amount, "is_retry": is_retry})
        if self.total > self.budget:
            logger.warning(f"COST ALERT: ${self.total:.2f} exceeds budget ${self.budget:.2f}")

    def exceeds_budget(self):
        return self.total > self.budget


# ── Config ───────────────────────────────────────────────────

def load_config():
    if not CONFIG_PATH.exists():
        logger.error(f"Config not found: {CONFIG_PATH}")
        sys.exit(3)
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


# ── Logging ──────────────────────────────────────────────────

def setup_logging():
    LOG_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOG_DIR / f"pipeline_{timestamp}.log"

    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)-8s] %(name)s: %(message)s"
    ))

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"
    ))

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(file_handler)
    root.addHandler(console_handler)

    return log_file


# ── Retry wrapper ────────────────────────────────────────────

def run_with_retry(step_name, step_fn, config, cost_tracker):
    retry_cfg = config["retry"][step_name]
    max_attempts = retry_cfg["max_attempts"]
    delay = retry_cfg["delay_seconds"]
    cost_per_retry = retry_cfg["cost_per_retry"]

    for attempt in range(1, max_attempts + 1):
        result = step_fn(config, attempt)
        result.attempt = attempt

        if result.status != "failure":
            return result

        if attempt < max_attempts:
            if cost_per_retry > 0:
                cost_tracker.add(step_name, cost_per_retry, is_retry=True)
                if cost_tracker.exceeds_budget():
                    result.errors.append(
                        f"Cost budget exceeded: ${cost_tracker.total:.2f}/${cost_tracker.budget:.2f}"
                    )
                    logger.error(f"Cost budget exceeded — aborting retries for {step_name}")
                    return result
                logger.warning(
                    f"Retrying {step_name} (attempt {attempt + 1}/{max_attempts}) "
                    f"— est. cost: ${cost_per_retry:.2f}"
                )
            else:
                logger.warning(f"Retrying {step_name} (attempt {attempt + 1}/{max_attempts})")

            time.sleep(delay)

    return result


# ── Step 1: Download ─────────────────────────────────────────

def step_download(config, attempt):
    from src.download_flyers import (
        AdonisDownloader, MaxiDownloader, IgaDownloader,
        MetroDownloader, SupercDownloader, ProvigoDownloader,
        _wait_for_network,
    )
    from src.pipeline.quality_gates import validate_download

    logger.info(f"=== STEP 1: DOWNLOAD (attempt {attempt}) ===")
    t0 = time.time()

    # Wait for network (handles Mac wake-from-sleep in Airflow scenario)
    import requests as _req
    _s = _req.Session()
    _s.headers.update({'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'})
    _wait_for_network(_s)

    downloaders = {
        "adonis": AdonisDownloader,
        "maxi": MaxiDownloader,
        "iga": IgaDownloader,
        "metro": MetroDownloader,
        "superc": SupercDownloader,
        "provigo": ProvigoDownloader,
    }

    results = []
    for name, cls in downloaders.items():
        try:
            dl = cls()
            r = dl.download()
            if r is None:
                r = {"retailer": name, "files_created": [], "success": False, "error": "returned None"}
            results.append(r)
        except Exception as e:
            logger.error(f"Download {name} crashed: {e}")
            results.append({"retailer": name, "files_created": [], "success": False, "error": str(e)})

    duration = time.time() - t0
    status, warnings, errors = validate_download(results, config)

    total_files = sum(len(r.get("files_created", [])) for r in results)
    succeeded = [r["retailer"] for r in results if r["success"]]

    metrics = {
        "new_files": total_files,
        "retailers_succeeded": succeeded,
        "retailers_failed": [r["retailer"] for r in results if not r["success"]],
    }

    return StepResult(
        step_name="download", status=status, metrics=metrics,
        errors=errors, warnings=warnings, duration_seconds=duration,
        api_cost_usd=0.0,
    )


# ── Step 2: Extraction ───────────────────────────────────────

def step_extraction(config, attempt):
    from run_batch_extraction import (
        scan_flyers, extract_page, merge_page_files,
        progress, progress_lock, flyer_page_tracker, flyer_page_tracker_lock,
        FLYERS_DIR as EXT_FLYERS_DIR, OUTPUT_DIR as EXT_OUTPUT_DIR,
    )
    from src.pipeline.quality_gates import validate_extraction

    logger.info(f"=== STEP 2: EXTRACTION (attempt {attempt}) ===")
    t0 = time.time()

    EXT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Reset module-level globals
    with progress_lock:
        progress.update({
            "completed_flyers": 0, "total_flyers": 0,
            "completed_pages": 0, "total_pages": 0,
            "failed": [], "start_time": time.time(),
        })
    with flyer_page_tracker_lock:
        flyer_page_tracker.clear()

    # Scan for work
    work_items = scan_flyers(EXT_FLYERS_DIR, EXT_OUTPUT_DIR)
    items_with_work = [w for w in work_items if w["missing_pages"]]

    if not items_with_work:
        logger.info("Extraction: all flyers already extracted")
        return StepResult(
            step_name="extraction", status="success",
            metrics={"pages_extracted": 0, "message": "All up to date"},
            duration_seconds=time.time() - t0,
        )

    # Build page-level tasks
    page_items = []
    for item in items_with_work:
        flyer_id = f"{item['retailer']}_{item['date']}"
        with flyer_page_tracker_lock:
            flyer_page_tracker[flyer_id] = {
                "total": len(item["missing_pages"]),
                "done": set(),
                "total_pages_in_pdf": item["total_pages"],
            }
        for page in item["missing_pages"]:
            page_items.append({
                "pdf_path": item["pdf_path"],
                "retailer": item["retailer"],
                "date": item["date"],
                "page": page,
                "total_pages": item["total_pages"],
            })

    total_pages = len(page_items)
    with progress_lock:
        progress["total_pages"] = total_pages
        progress["total_flyers"] = len(items_with_work)

    concurrency = config["retry"]["extraction"].get("concurrency", 8)
    est_cost = total_pages * config["cost"]["extraction_per_page_usd"]

    logger.info(f"Extracting {total_pages} pages at concurrency {concurrency} (est. ${est_cost:.2f})")

    # Execute
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = {executor.submit(extract_page, pi, EXT_OUTPUT_DIR): pi for pi in page_items}
        for future in concurrent.futures.as_completed(futures):
            try:
                results.append(future.result())
            except Exception as e:
                pi = futures[future]
                results.append({
                    "page": f"{pi['retailer']}_{pi['date']}_page{pi['page']}",
                    "success": False, "error": str(e),
                })

    successful = [r for r in results if r.get("success")]
    failed = [r for r in results if not r.get("success")]

    # Count products per retailer from output files
    products_per_retailer = {}
    for item in items_with_work:
        retailer = item["retailer"]
        date = item["date"]
        merged_path = EXT_OUTPUT_DIR / f"{retailer}_{date}.json"
        if merged_path.exists():
            try:
                data = json.loads(merged_path.read_text())
                products_per_retailer[retailer] = len(data.get("products", []))
            except Exception:
                pass

    duration = time.time() - t0
    metrics = {
        "pages_extracted": len(successful),
        "pages_failed": len(failed),
        "total_pages": total_pages,
        "products_per_retailer": products_per_retailer,
        "estimated_cost_usd": est_cost,
    }

    status, warnings, errors = validate_extraction(metrics, config)

    return StepResult(
        step_name="extraction", status=status, metrics=metrics,
        errors=errors, warnings=warnings, duration_seconds=duration,
        api_cost_usd=est_cost,
    )


# ── Step 3: Normalization ────────────────────────────────────

def step_normalization(config, attempt):
    from normalize_outputs import scan_files, normalize_file, reprocess_local
    from src.pipeline.quality_gates import (
        validate_normalization, count_unit_price_coverage,
    )

    logger.info(f"=== STEP 3: NORMALIZATION (attempt {attempt}) ===")
    t0 = time.time()

    NORMALIZED_DIR.mkdir(parents=True, exist_ok=True)

    # Phase 1: LLM normalization of new files
    work = scan_files(OUTPUT_DIR, NORMALIZED_DIR)

    total_products = 0
    total_splits = 0
    total_api_calls = 0
    files_failed = 0

    if work:
        est_cost = len(work) * config["cost"]["normalization_per_file_usd"]
        logger.info(f"Normalizing {len(work)} file(s) (est. ${est_cost:.2f})")

        for input_path, output_path in work:
            try:
                n_products, n_splits, n_calls = normalize_file(input_path, output_path)
                total_products += n_products
                total_splits += n_splits
                total_api_calls += n_calls
            except Exception as e:
                logger.error(f"Failed to normalize {input_path.name}: {e}")
                files_failed += 1
    else:
        est_cost = 0.0
        logger.info("Normalization: all files already normalized")

    # Phase 2: Local reprocessing (always run, free)
    try:
        logger.info("Running local reprocessing...")
        reprocess_local()
    except Exception as e:
        logger.error(f"Local reprocessing failed: {e}")

    # Phase 3: Quality evaluation
    precision = None
    try:
        from scripts.evaluate_normalization import evaluate_normalization
        eval_results = evaluate_normalization(str(NORMALIZED_DIR), verbose=False)
        precision = eval_results.get("precision_estimate")
    except Exception as e:
        logger.warning(f"Evaluation failed (non-blocking): {e}")

    # Unit price coverage
    total_all, with_unit = count_unit_price_coverage()
    coverage = with_unit / total_all if total_all > 0 else 0

    duration = time.time() - t0
    metrics = {
        "files_normalized": len(work),
        "files_failed": files_failed,
        "products": total_products,
        "splits": total_splits,
        "api_calls": total_api_calls,
        "precision_estimate": precision,
        "unit_price_coverage": coverage,
    }

    status, warnings, errors = validate_normalization(metrics, config)

    return StepResult(
        step_name="normalization", status=status, metrics=metrics,
        errors=errors, warnings=warnings, duration_seconds=duration,
        api_cost_usd=est_cost,
    )


# ── Step 4: DB Load ──────────────────────────────────────────

def step_db_load(config, attempt):
    from src.load_db import get_connection, get_production_connection, create_schema, load_products, load_economic_indicators
    from src.pipeline.quality_gates import validate_db_load, count_normalized_products

    logger.info(f"=== STEP 4: DB LOAD (attempt {attempt}) ===")
    t0 = time.time()

    conn = None
    try:
        conn = get_connection()
        create_schema(conn)

        n_products, n_new, n_updated = load_products(conn)
        n_indicators = load_economic_indicators(conn)

        # Verify totals
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM fact_price")
            total_rows = cur.fetchone()[0]
            cur.execute("SELECT COUNT(DISTINCT r.name) FROM dim_retailer r "
                        "JOIN fact_price f ON f.retailer_id = r.retailer_id")
            n_retailers = cur.fetchone()[0]

        expected_total = count_normalized_products()
        divergence = abs(total_rows - expected_total) / expected_total if expected_total > 0 else 0

        duration = time.time() - t0
        metrics = {
            "products_loaded": n_products,
            "new_files": n_new,
            "updated_files": n_updated,
            "total_fact_rows": total_rows,
            "expected_total": expected_total,
            "row_divergence": divergence,
            "retailers_in_db": n_retailers,
            "indicators_loaded": n_indicators,
        }

        status, warnings, errors = validate_db_load(metrics, config)

        # Also load into production DB if configured
        prod_conn = get_production_connection()
        if prod_conn:
            try:
                logger.info("Loading into PRODUCTION database...")
                create_schema(prod_conn)
                p_products, p_new, p_updated = load_products(prod_conn)
                p_indicators = load_economic_indicators(prod_conn)
                logger.info(f"  Production: {p_products} products ({p_new} new, {p_updated} updated), {p_indicators} indicators")
            except Exception as e:
                logger.error(f"Production load failed: {e}")
                warnings.append(f"Production load failed: {e}")
            finally:
                prod_conn.close()
        else:
            logger.info("No PRODUCTION_DATABASE_URL set — skipping production load.")

        return StepResult(
            step_name="db_load", status=status, metrics=metrics,
            errors=errors, warnings=warnings, duration_seconds=duration,
        )
    except Exception as e:
        return StepResult(
            step_name="db_load", status="failure",
            errors=[str(e)], duration_seconds=time.time() - t0,
        )
    finally:
        if conn:
            conn.close()


# ── Step 5: Smoke Tests ──────────────────────────────────────

def step_smoke_tests(config, attempt=1):
    from src.pipeline.smoke_tests import run_smoke_tests, run_unit_tests

    logger.info("=== STEP 5: SMOKE TESTS ===")
    t0 = time.time()

    # HTTP endpoint tests
    http_status, http_metrics, http_warnings, http_errors = run_smoke_tests(config)

    # Unit tests
    test_status, test_metrics, test_warnings, test_errors = run_unit_tests()

    duration = time.time() - t0
    all_warnings = http_warnings + test_warnings
    all_errors = http_errors + test_errors

    metrics = {
        "http_tests": http_metrics,
        "unit_tests": test_metrics,
    }

    # Worst status wins
    if "failure" in (http_status, test_status):
        status = "warning"  # Smoke tests are informational
    elif "warning" in (http_status, test_status):
        status = "warning"
    else:
        status = "success"

    return StepResult(
        step_name="smoke_tests", status=status, metrics=metrics,
        errors=all_errors, warnings=all_warnings, duration_seconds=duration,
    )


# ── Main pipeline ────────────────────────────────────────────

def run_pipeline(config, args):
    started_at = datetime.now()
    cost_tracker = CostTracker(config["cost"]["weekly_budget_usd"])
    steps = []

    step_fns = {
        "download": step_download,
        "extraction": step_extraction,
        "normalization": step_normalization,
        "db_load": step_db_load,
    }

    # If running a single step
    if args.step:
        if args.step == "smoke_tests":
            result = step_smoke_tests(config)
            steps.append(_step_to_dict(result))
        elif args.step in step_fns:
            result = run_with_retry(args.step, step_fns[args.step], config, cost_tracker)
            steps.append(_step_to_dict(result))
        else:
            logger.error(f"Unknown step: {args.step}")
            sys.exit(3)
    else:
        # Full pipeline
        for step_name, step_fn in step_fns.items():
            result = run_with_retry(step_name, step_fn, config, cost_tracker)
            cost_tracker.add(step_name, result.api_cost_usd)
            steps.append(_step_to_dict(result))

            _print_step_summary(result)

            if result.status == "failure":
                logger.error(f"Pipeline stopped: {step_name} failed")
                break

        # Smoke tests (no retry, only if pipeline didn't fail)
        if not args.skip_smoke and (not steps or steps[-1]["status"] != "failure"):
            result = step_smoke_tests(config)
            steps.append(_step_to_dict(result))
            _print_step_summary(result)

    # Build final result
    overall = _compute_overall_status(steps)
    pipeline_result = {
        "started_at": started_at,
        "finished_at": datetime.now(),
        "steps": steps,
        "total_cost_usd": cost_tracker.total,
        "total_duration": (datetime.now() - started_at).total_seconds(),
        "overall_status": overall,
    }

    _print_final_summary(pipeline_result)

    # Notify
    if not args.skip_notify:
        try:
            from src.pipeline.notifications import send_pipeline_notification
            send_pipeline_notification(pipeline_result, config)
        except Exception as e:
            logger.error(f"Notification failed: {e}")

    # Exit code
    exit_codes = {"success": 0, "warning": 1, "partial": 1, "failure": 2}
    return exit_codes.get(overall, 2)


def _step_to_dict(result):
    return {
        "step_name": result.step_name,
        "status": result.status,
        "metrics": result.metrics,
        "errors": result.errors,
        "warnings": result.warnings,
        "duration_seconds": result.duration_seconds,
        "api_cost_usd": result.api_cost_usd,
        "attempt": result.attempt,
    }


def _compute_overall_status(steps):
    statuses = [s["status"] for s in steps]
    if "failure" in statuses:
        return "failure"
    if "warning" in statuses:
        return "warning"
    return "success"


def _print_step_summary(result):
    icon = {"success": "[OK]", "warning": "[WARN]", "failure": "[FAIL]"}.get(result.status, "[??]")
    cost = f" (${result.api_cost_usd:.2f})" if result.api_cost_usd > 0 else ""
    attempt = f" attempt {result.attempt}" if result.attempt > 1 else ""
    logger.info(f"  {icon} {result.step_name}: {result.duration_seconds:.0f}s{cost}{attempt}")
    for e in result.errors:
        logger.error(f"    ERROR: {e}")
    for w in result.warnings:
        logger.warning(f"    WARN: {w}")


def _print_final_summary(result):
    print()
    print("=" * 60)
    print("  PIPELINE SUMMARY")
    print("=" * 60)
    print(f"  Status: {result['overall_status'].upper()}")
    print(f"  Duration: {result['total_duration']:.0f}s")
    print(f"  Total cost: ${result['total_cost_usd']:.2f}")
    print()
    print(f"  {'Step':<20s} {'Status':<10s} {'Duration':<10s} {'Cost':<8s}")
    print(f"  {'-'*48}")
    for step in result["steps"]:
        duration = f"{step['duration_seconds']:.0f}s"
        cost = f"${step['api_cost_usd']:.2f}"
        print(f"  {step['step_name']:<20s} {step['status']:<10s} {duration:<10s} {cost:<8s}")
    print("=" * 60)


# ── Dry run ──────────────────────────────────────────────────

def dry_run(config):
    print("=" * 60)
    print("  PIPELINE DRY RUN")
    print("=" * 60)
    print()

    print(f"  Extraction provider: {config.get('extraction_provider', 'openai')}")
    print(f"  Expected retailers: {config['retailers']['expected']}")
    print(f"  Weekly budget: ${config['cost']['weekly_budget_usd']:.2f}")
    print()

    # Check existing flyers
    existing_pdfs = set(f.name for f in FLYERS_DIR.glob("*.pdf"))
    print(f"  Existing flyers: {len(existing_pdfs)}")

    # Check what would be extracted
    total_pages = 0
    items_with_work = []
    try:
        from run_batch_extraction import scan_flyers
        work_items = scan_flyers(FLYERS_DIR, OUTPUT_DIR)
        items_with_work = [w for w in work_items if w["missing_pages"]]
        total_pages = sum(len(w["missing_pages"]) for w in items_with_work)
        print(f"  Flyers needing extraction: {len(items_with_work)} ({total_pages} pages)")
    except ImportError as e:
        print(f"  Extraction scan skipped (missing dependency: {e})")

    # Check what would be normalized
    norm_work = []
    try:
        from normalize_outputs import scan_files
        norm_work = scan_files(OUTPUT_DIR, NORMALIZED_DIR)
        print(f"  Files needing normalization: {len(norm_work)}")
    except ImportError as e:
        print(f"  Normalization scan skipped (missing dependency: {e})")

    # Estimate cost
    ext_cost = total_pages * config["cost"]["extraction_per_page_usd"]
    norm_cost = len(norm_work) * config["cost"]["normalization_per_file_usd"]
    print(f"\n  Estimated cost: ${ext_cost + norm_cost:.2f} "
          f"(extraction: ${ext_cost:.2f}, normalization: ${norm_cost:.2f})")
    print()
    print("  No changes made (dry run).")


# ── CLI ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Weekly pipeline orchestrator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dry-run", action="store_true", help="Show what would run without executing")
    parser.add_argument("--step", choices=["download", "extraction", "normalization", "db_load", "smoke_tests"],
                        help="Run a single step")
    parser.add_argument("--skip-notify", action="store_true", help="Skip email notification")
    parser.add_argument("--skip-smoke", action="store_true", help="Skip smoke tests")
    parser.add_argument("--test-notify", action="store_true", help="Send test notification and exit")
    args = parser.parse_args()

    log_file = setup_logging()
    config = load_config()

    logger.info(f"Log file: {log_file}")

    if args.dry_run:
        dry_run(config)
        sys.exit(0)

    if args.test_notify:
        from src.pipeline.notifications import send_pipeline_notification
        test_result = {
            "started_at": datetime.now(),
            "finished_at": datetime.now(),
            "steps": [{"step_name": "test", "status": "success", "metrics": {},
                       "errors": [], "warnings": [], "duration_seconds": 0,
                       "api_cost_usd": 0, "attempt": 1}],
            "total_cost_usd": 0,
            "total_duration": 0,
            "overall_status": "success",
        }
        send_pipeline_notification(test_result, config)
        sys.exit(0)

    exit_code = run_pipeline(config, args)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
