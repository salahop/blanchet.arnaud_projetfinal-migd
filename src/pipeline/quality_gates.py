"""Quality gate validation functions for each pipeline step."""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
FLYERS_DIR = PROJECT_ROOT / "data" / "flyers"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
NORMALIZED_DIR = PROJECT_ROOT / "data" / "normalized_output"


def validate_download(download_results, config):
    """Validate download step results.
    Returns (status, warnings, errors)."""
    gate = config["quality_gates"]["download"]
    expected = set(config["retailers"]["expected"])
    min_required = config["retailers"]["min_required"]

    warnings = []
    errors = []

    succeeded = set()
    for r in download_results:
        if r["success"]:
            succeeded.add(r["retailer"])
        elif r.get("error"):
            errors.append(f"{r['retailer']}: {r['error']}")

    # Check file sizes for newly created files
    for r in download_results:
        for fname in r.get("files_created", []):
            fpath = FLYERS_DIR / fname
            if fpath.exists():
                size_kb = fpath.stat().st_size / 1024
                if size_kb < gate["min_file_size_kb"]:
                    errors.append(f"{fname}: suspiciously small ({size_kb:.0f} KB)")
                elif size_kb > gate.get("max_file_size_kb", 50000):
                    warnings.append(f"{fname}: unusually large ({size_kb:.0f} KB)")

    # Check completeness
    missing = expected - succeeded
    if missing:
        if len(succeeded) >= min_required:
            warnings.append(f"Missing retailers: {missing}")
        else:
            errors.append(f"Too few retailers: {len(succeeded)}/{len(expected)}")

    # No new files at all
    total_files = sum(len(r.get("files_created", [])) for r in download_results)
    if total_files == 0:
        has_any_file = any(r.get("files_created") for r in download_results)
        if not has_any_file:
            warnings.append("No new flyers downloaded (may already exist or not yet published)")

    if errors:
        status = "failure" if len(succeeded) < min_required else "warning"
    elif warnings:
        status = "warning"
    else:
        status = "success"

    return status, warnings, errors


def validate_extraction(extraction_metrics, config):
    """Validate extraction step results.
    Returns (status, warnings, errors)."""
    gate = config["quality_gates"]["extraction"]
    warnings = []
    errors = []

    failed_pages = extraction_metrics.get("pages_failed", 0)
    if failed_pages > 2:
        errors.append(f"{failed_pages} pages failed extraction")
    elif failed_pages > 0:
        warnings.append(f"{failed_pages} page(s) failed")

    products_per_retailer = extraction_metrics.get("products_per_retailer", {})
    for retailer, count in products_per_retailer.items():
        if count < gate["min_products_per_retailer"]:
            errors.append(f"{retailer}: only {count} products (min: {gate['min_products_per_retailer']})")
        elif count < gate["expected_range"][0]:
            warnings.append(f"{retailer}: {count} products (below typical {gate['expected_range'][0]}-{gate['expected_range'][1]})")
        elif count > gate["max_products_per_retailer"]:
            warnings.append(f"{retailer}: {count} products (above max)")

    status = "failure" if errors else ("warning" if warnings else "success")
    return status, warnings, errors


def validate_normalization(norm_metrics, config):
    """Validate normalization step results.
    Returns (status, warnings, errors)."""
    gate = config["quality_gates"]["normalization"]
    warnings = []
    errors = []

    precision = norm_metrics.get("precision_estimate")
    if precision is not None and precision < gate["min_precision_estimate"]:
        warnings.append(f"Precision {precision:.1%} below threshold {gate['min_precision_estimate']:.1%}")

    coverage = norm_metrics.get("unit_price_coverage")
    if coverage is not None and coverage < gate["min_unit_price_coverage"]:
        warnings.append(f"Unit price coverage {coverage:.1%} below {gate['min_unit_price_coverage']:.1%}")

    empty_pct = norm_metrics.get("empty_names_pct", 0)
    if empty_pct > gate.get("max_empty_names_pct", 0.02):
        warnings.append(f"Empty names: {empty_pct:.1%} (threshold: {gate['max_empty_names_pct']:.1%})")

    if norm_metrics.get("files_failed", 0) > 0:
        errors.append(f"{norm_metrics['files_failed']} file(s) failed normalization")

    status = "failure" if errors else ("warning" if warnings else "success")
    return status, warnings, errors


def validate_db_load(db_metrics, config):
    """Validate DB load step results.
    Returns (status, warnings, errors)."""
    gate = config["quality_gates"]["db_load"]
    warnings = []
    errors = []

    rows = db_metrics.get("products_loaded", 0)
    if rows == 0 and db_metrics.get("new_files", 0) > 0:
        errors.append("No rows loaded despite new files")

    divergence = db_metrics.get("row_divergence")
    if divergence is not None and divergence > gate["max_row_count_divergence"]:
        warnings.append(
            f"Row count divergence {divergence:.1%}: "
            f"DB has {db_metrics.get('total_fact_rows')}, "
            f"normalized has {db_metrics.get('expected_total')}"
        )

    status = "failure" if errors else ("warning" if warnings else "success")
    return status, warnings, errors


def count_normalized_products():
    """Count total products across all normalized files."""
    total = 0
    for f in NORMALIZED_DIR.glob("*_normalized.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            total += len(data.get("products", []))
        except Exception:
            pass
    return total


def count_unit_price_coverage():
    """Count total products and those with unit prices across all normalized files."""
    total = 0
    with_unit = 0
    for f in NORMALIZED_DIR.glob("*_normalized.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            for p in data.get("products", []):
                total += 1
                if p.get("unit_price") is not None:
                    with_unit += 1
        except Exception:
            pass
    return total, with_unit
