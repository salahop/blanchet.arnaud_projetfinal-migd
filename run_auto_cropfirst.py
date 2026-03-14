#!/usr/bin/env python3
"""Automated CropFirst extraction via `claude -p` (non-interactive CLI).

Uses the same Claude Code runtime, tools, and extraction protocol as manual
CropFirst extraction — just automated via subprocess calls. Runs on the Max
plan at $0 cost per page.

IMPORTANT: Must be run from a SEPARATE terminal, not inside Claude Code.

Usage:
    cd "/Users/arnaudblanchet/Desktop/École/MIGD/Session 7/TravailFinal/projetfinal-migd"
    source .venv/bin/activate

    # Test with one page
    python3 run_auto_cropfirst.py --benchmark --retailer adonis --page 3

    # Full train set benchmark (6 pages)
    python3 run_auto_cropfirst.py --benchmark

    # Use test set instead
    python3 run_auto_cropfirst.py --benchmark --set test

    # Full production extraction
    python3 run_auto_cropfirst.py --full --date 20260312

    # Benchmark only (skip extraction, just compare existing results)
    python3 run_auto_cropfirst.py --benchmark --benchmark-only
"""

import argparse
import json
import logging
import os
import re
import subprocess
import sys
import time
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

# Add project root to path
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from src.ocr_pipeline.prepare_sections import prepare_flyer, parse_pdf_name

log = logging.getLogger("auto_cropfirst")

# ─── Paths ──────────────────────────────────────────────────────────────────

FLYERS_DIR = BASE / "data" / "flyers"
SECTIONS_DIR = BASE / "data" / "ocr_sections"
TRAIN_DIR = BASE / "data" / "train_and_test_data" / "train"
TEST_DIR = BASE / "data" / "train_and_test_data" / "test"
SYSTEM_PROMPT_PATH = BASE / "config" / "cropfirst_extraction_prompt.txt"


# ─── Crop generation ────────────────────────────────────────────────────────

def ensure_crops(retailer, date, page_num):
    """Ensure crop images exist for a page. Generate from PDF if needed."""
    flyer_dir = SECTIONS_DIR / f"{retailer}_{date}"
    crops_dir = flyer_dir / "crops"

    # Check if crops already exist for this page
    expected_crop = crops_dir / f"page{page_num}_r1c1.jpg"
    if expected_crop.exists():
        return True

    # Generate crops from PDF
    pdf_path = FLYERS_DIR / f"{retailer}_{date}.pdf"
    if not pdf_path.exists():
        log.error(f"PDF not found: {pdf_path}")
        return False

    log.info(f"  Generating crops for {retailer}_{date} page {page_num}...")
    prepare_flyer(pdf_path, output_dir=SECTIONS_DIR, page_filter=page_num)
    return expected_crop.exists()


# ─── Prompt building ────────────────────────────────────────────────────────

def build_extraction_prompt(retailer, date, page_num, output_path):
    """Build the user prompt listing all image files for claude -p to read."""
    flyer_dir = SECTIONS_DIR / f"{retailer}_{date}"
    crops_dir = flyer_dir / "crops"

    # Build absolute paths for all 28 images
    crop_files = []
    for r in range(1, 7):
        for c in range(1, 5):
            path = crops_dir / f"page{page_num}_r{r}c{c}.jpg"
            crop_files.append(str(path))

    section_files = []
    for s in range(1, 5):
        path = flyer_dir / f"page{page_num}_s{s:02d}.jpg"
        section_files.append(str(path))

    crops_list = "\n".join(f"- {f}" for f in crop_files)
    sections_list = "\n".join(f"- {f}" for f in section_files)

    return f"""Extrais tous les produits de la page {page_num} de la circulaire {retailer.upper()} ({date}).

Lis ces images avec le Read tool, dans cet ordre:

### 24 Crops (quart de largeur, source primaire d'extraction)
{crops_list}

### 4 Sections de contexte (pleine largeur, pour verification et completer les manques)
{sections_list}

Suis le protocole d'extraction du system prompt.

Ecris le resultat JSON dans: {output_path}

IMPORTANT:
- Lis TOUTES les images listees ci-dessus avant de commencer l'extraction
- Le fichier JSON doit etre COMPLET (tous les produits de la page)
- Utilise les valeurs exactes pour retailer="{retailer}", date="{date}", page={page_num}
"""


# ─── Extraction via claude -p ───────────────────────────────────────────────

def extract_page(retailer, date, page_num, output_path, system_prompt, max_retries=3):
    """Extract one page via claude -p subprocess. Returns (success, item_count)."""
    prompt = build_extraction_prompt(retailer, date, page_num, output_path)

    for attempt in range(max_retries):
        # Remove existing output to avoid stale results
        if output_path.exists():
            output_path.unlink()

        log.info(f"  Attempt {attempt + 1}/{max_retries}")
        t0 = time.time()

        env = os.environ.copy()
        env.pop("CLAUDECODE", None)  # Allow nested invocation

        try:
            result = subprocess.run(
                ["claude", "-p", prompt,
                 "--system-prompt", system_prompt,
                 "--allowedTools", "Read,Write",
                 "--output-format", "text",
                 "--model", "opus"],
                capture_output=True, text=True, timeout=900,  # 15 min
                env=env,
            )

            elapsed = time.time() - t0
            log.info(f"    Completed in {elapsed:.0f}s (exit code {result.returncode})")

            if result.returncode != 0:
                log.warning(f"    stderr: {result.stderr[:500]}")
                continue

        except subprocess.TimeoutExpired:
            log.warning(f"    Timeout after 900s")
            continue
        except FileNotFoundError:
            log.error("    'claude' CLI not found. Is Claude Code installed?")
            return False, 0

        # Validate output file was written by Claude
        if not output_path.exists():
            log.warning(f"    Output file not created by Claude")
            # Try to recover JSON from stdout as fallback
            if result.stdout and '"items"' in result.stdout:
                try:
                    start = result.stdout.find('{')
                    end = result.stdout.rfind('}') + 1
                    if start >= 0 and end > start:
                        data = json.loads(result.stdout[start:end])
                        if "items" in data and len(data["items"]) >= 3:
                            output_path.parent.mkdir(parents=True, exist_ok=True)
                            output_path.write_text(
                                json.dumps(data, indent=2, ensure_ascii=False))
                            log.info(f"    Recovered {len(data['items'])} items from stdout")
                except (json.JSONDecodeError, ValueError):
                    pass

        if output_path.exists():
            try:
                data = json.loads(output_path.read_text())
                items = data.get("items", [])
                if len(items) >= 3:  # Minimum sanity check
                    log.info(f"    SUCCESS: {len(items)} products extracted in {elapsed:.0f}s")
                    return True, len(items)
                else:
                    log.warning(f"    Only {len(items)} items extracted — too few")
            except json.JSONDecodeError:
                log.warning(f"    Invalid JSON in output file")

        if attempt < max_retries - 1:
            log.info(f"    Retrying...")

    return False, 0


# ─── Format conversion ──────────────────────────────────────────────────────

def convert_to_benchmark_format(cropfirst_data):
    """Convert CropFirst output (items/raw_text) to benchmark format (products/name)."""
    products = []
    for item in cropfirst_data.get("items", []):
        product = {
            "name": item.get("raw_text", ""),
            "price": item.get("price"),
            "quantity": item.get("quantity_text"),
            "regular_price": item.get("regular_price"),
            "origin": item.get("origin"),
        }
        if item.get("price_unit"):
            product["price_unit"] = item["price_unit"]
        if item.get("badge"):
            product["badge"] = item["badge"]
        products.append(product)

    return {
        "retailer": cropfirst_data.get("retailer", ""),
        "date": cropfirst_data.get("date", ""),
        "page": cropfirst_data.get("page", 0),
        "extraction_method": "auto_cropfirst_claude_p",
        "products": products,
    }


# ─── Benchmark comparison (self-contained) ──────────────────────────────────
# Duplicates comparison logic from benchmark scripts for self-contained use.

def _strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s)
                   if unicodedata.category(c) != 'Mn')


def _normalize_name(s):
    if s is None:
        return None
    s = s.strip().lower()
    s = s.replace("œ", "oe").replace("æ", "ae")
    s = _strip_accents(s)
    s = re.sub(r'\s+', ' ', s)
    return s


def _name_similarity(a, b):
    return SequenceMatcher(None, _normalize_name(a), _normalize_name(b)).ratio()


def _normalize_origin_set(val):
    val = val.strip().lower().replace("œ", "oe").replace("æ", "ae")
    val = _strip_accents(val)
    parts = re.split(r'\s*,\s*|\s+ou\s+|\s+et\s+', val)
    return set(p.strip().replace("-", " ") for p in parts if p.strip())


def _normalize_origin_words(val):
    val = val.strip().lower().replace("œ", "oe").replace("æ", "ae")
    val = _strip_accents(val).replace("-", " ")
    val = re.sub(r'[,;]', ' ', val)
    words = val.split()
    stopwords = {'ou', 'et', 'de', 'du', 'des', 'd', 'l', 'le', 'la', 'les'}
    return set(w for w in words if w not in stopwords)


def _normalize_quantity(val):
    val = val.strip().lower().replace("œ", "oe").replace("æ", "ae")
    val = _strip_accents(val)
    val = re.sub(r'^(sac|sachet)\s+', '', val)
    val = val.replace(",", ".")
    val = re.sub(r'\s+a\s+', '-', val)
    val = val.replace(" ", "")
    val = re.sub(r'unites?', 'un', val)
    val = re.sub(r'unite', 'un', val)
    val = val.replace("un.", "un")
    val = re.sub(r'\.+$', '', val)
    val = val.replace("/", "-")
    val = re.sub(r'(\d)x(\d)', r'\1-\2', val)
    if val == "1un":
        val = "un"
    return val


FRESH_FRUIT_VEG_KEYWORDS = [
    'pomme', 'orange', 'banane', 'raisin', 'fraise', 'framboise', 'bleuet', 'cerise',
    'poire', 'pêche', 'nectarine', 'abricot', 'prune', 'mangue', 'ananas', 'melon',
    'cantaloup', 'pastèque', 'kiwi', 'citron', 'lime', 'limette', 'pamplemousse',
    'clémentine', 'mandarine', 'avocat', 'grenade', 'figue', 'datte', 'litchi',
    'papaye', 'goyave', 'mûre', 'groseille', 'tangelo',
    'tomate', 'concombre', 'laitue', 'salade', 'épinard', 'chou', 'brocoli',
    'chou-fleur', 'carotte', 'céleri', 'poivron', 'piment', 'oignon', 'ail',
    'échalote', 'poireau', 'asperge', 'haricot', 'pois', 'maïs', 'pomme de terre',
    'patate', 'aubergine', 'courgette', 'courge', 'citrouille', 'radis', 'navet',
    'betterave', 'fenouil', 'artichaut', 'champignon', 'persil', 'coriandre',
    'basilic', 'menthe', 'aneth', 'thym', 'romarin', 'estragon', 'ciboulette',
    'gourgane', 'fève', 'herbe', 'panais',
]


def _is_fresh_produce(product_name):
    name_lower = _normalize_name(product_name)
    for kw in FRESH_FRUIT_VEG_KEYWORDS:
        kw_norm = _strip_accents(kw.lower().replace("œ", "oe"))
        if re.search(r'\b' + re.escape(kw_norm) + r'[es]?\b', name_lower):
            return True
    return False


def _match_products(gt_products, ext_products):
    used_ext = set()
    matches = []
    for gt in gt_products:
        best_score = 0
        best_idx = -1
        for i, ext in enumerate(ext_products):
            if i in used_ext:
                continue
            score = _name_similarity(gt["name"], ext["name"])
            if score > best_score:
                best_score = score
                best_idx = i
        if best_score >= 0.6 and best_idx >= 0:
            matches.append((gt, ext_products[best_idx]))
            used_ext.add(best_idx)
        else:
            matches.append((gt, None))
    unmatched = [ext_products[i] for i in range(len(ext_products)) if i not in used_ext]
    return matches, unmatched


def _compare_price(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    return abs(float(gt_val) - float(ext_val)) < 0.02


def _compare_origin(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    if _normalize_origin_set(gt_val) == _normalize_origin_set(ext_val):
        return True
    return _normalize_origin_words(gt_val) == _normalize_origin_words(ext_val)


def _parse_qty_range(val):
    m = re.match(r'^(\d+\.?\d*)(\w*)-(\d+\.?\d*)(\w*)$', val)
    if m:
        unit = m.group(4) or m.group(2)
        return float(m.group(1)), float(m.group(3)), unit
    m = re.match(r'^(\d+\.?\d*)(\w+)$', val)
    if m:
        return float(m.group(1)), float(m.group(1)), m.group(2)
    return None


def _compare_quantity(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    g = _normalize_quantity(gt_val)
    e = _normalize_quantity(ext_val)
    if g == e:
        return True
    if g == "un" and re.match(r'\d', e):
        return True
    if " ou " in ext_val.lower() and " ou " not in gt_val.lower():
        return True
    gt_parsed = _parse_qty_range(g)
    ext_parsed = _parse_qty_range(e)
    if gt_parsed and ext_parsed:
        gt_min, gt_max, gt_unit = gt_parsed
        ext_min, ext_max, ext_unit = ext_parsed
        if gt_unit == ext_unit:
            if gt_min == ext_min and gt_max == ext_max:
                return True
            if gt_min == gt_max and ext_min <= gt_min <= ext_max:
                return True
            def close(a, b):
                if a == 0 and b == 0:
                    return True
                return abs(a - b) / max(a, b) < 0.05
            if close(gt_min, ext_min) and close(gt_max, ext_max):
                return True
    return False


def _compute_rpf(correct, gt_total, ext_total):
    recall = correct / gt_total * 100 if gt_total > 0 else None
    precision = correct / ext_total * 100 if ext_total > 0 else None
    if recall is not None and precision is not None and (recall + precision) > 0:
        fscore = 2 * recall * precision / (recall + precision)
    else:
        fscore = None
    return recall, precision, fscore


def _fmt(val):
    return f"{val:.1f}%" if val is not None else "N/A"


def _make_empty_counts():
    return {
        "names": {"matched": 0, "gt_total": 0, "ext_total": 0},
        "origin": {"correct": 0, "gt_with": 0, "ext_with": 0, "false_positive": 0},
        "quantity": {"correct": 0, "gt_with": 0, "ext_with": 0},
        "price": {"correct": 0, "gt_with": 0, "ext_with": 0},
        "regular_price": {"correct": 0, "gt_with": 0, "ext_with": 0},
    }


def run_benchmark(results_dir, data_set="train"):
    """Run benchmark comparison against ground truth. Returns global counts."""
    if data_set == "train":
        set_dir = TRAIN_DIR
        set_file = TRAIN_DIR / "train_set.json"
    else:
        set_dir = TEST_DIR
        set_file = TEST_DIR / "test_set.json"

    gt_dir = set_dir / "ground_truth"

    with open(set_file) as f:
        data_config = json.load(f)

    gc = _make_empty_counts()
    page_results = []

    for page in data_config["pages"]:
        retailer = page["retailer"]
        date = page["date"]
        page_num = page["page"]

        gt_path = gt_dir / f"{retailer}_{date}_page{page_num}_gt.json"
        res_path = Path(results_dir) / f"{retailer}_{date}_page{page_num}.json"

        if not gt_path.exists():
            print(f"  SKIP: No GT for {retailer} page {page_num}")
            continue
        if not res_path.exists():
            print(f"  SKIP: No result for {retailer} page {page_num}")
            continue

        with open(gt_path) as f:
            gt_products = json.load(f)["products"]
        with open(res_path) as f:
            ext_data = json.load(f)
            ext_products = ext_data.get("products", ext_data.get("items", []))
            # Normalize field names from cropfirst format
            for p in ext_products:
                if "raw_text" in p and "name" not in p:
                    p["name"] = p["raw_text"]
                if "quantity_text" in p and "quantity" not in p:
                    p["quantity"] = p["quantity_text"]

        matches, unmatched_ext = _match_products(gt_products, ext_products)

        name_matches = 0
        page_errors = []
        page_counts = {attr: {"correct": 0, "gt_with": 0, "ext_with": 0}
                       for attr in ("origin", "quantity", "price", "regular_price")}

        for gt, ext in matches:
            gc["names"]["gt_total"] += 1

            if ext is None:
                page_errors.append(f"  MISSING: '{gt['name']}'")
                if gt.get("origin") and _is_fresh_produce(gt["name"]):
                    gc["origin"]["gt_with"] += 1
                    page_counts["origin"]["gt_with"] += 1
                for attr in ("quantity", "price", "regular_price"):
                    if gt.get(attr) is not None:
                        gc[attr]["gt_with"] += 1
                        page_counts[attr]["gt_with"] += 1
                continue

            name_matches += 1
            gc["names"]["matched"] += 1

            # Origin (produce only)
            gt_origin = gt.get("origin")
            ext_origin = ext.get("origin")
            is_produce = _is_fresh_produce(gt["name"])
            if gt_origin and is_produce:
                gc["origin"]["gt_with"] += 1
                page_counts["origin"]["gt_with"] += 1
            if ext_origin and is_produce:
                gc["origin"]["ext_with"] += 1
                page_counts["origin"]["ext_with"] += 1
            if gt_origin and is_produce:
                if _compare_origin(gt_origin, ext_origin):
                    gc["origin"]["correct"] += 1
                    page_counts["origin"]["correct"] += 1
                else:
                    page_errors.append(
                        f"  Origin: '{gt['name']}' GT='{gt_origin}' EXT='{ext_origin}'")
            elif not gt_origin and ext_origin:
                gc["origin"]["false_positive"] += 1

            # Quantity, Price, Regular Price
            for attr, compare_fn, label in [
                ("quantity", _compare_quantity, "Qty"),
                ("price", _compare_price, "Price"),
                ("regular_price", _compare_price, "RegPrice"),
            ]:
                gt_val = gt.get(attr)
                ext_val = ext.get(attr)
                if gt_val is not None:
                    gc[attr]["gt_with"] += 1
                    page_counts[attr]["gt_with"] += 1
                if ext_val is not None:
                    gc[attr]["ext_with"] += 1
                    page_counts[attr]["ext_with"] += 1
                if gt_val is not None:
                    if compare_fn(gt_val, ext_val):
                        gc[attr]["correct"] += 1
                        page_counts[attr]["correct"] += 1
                    else:
                        page_errors.append(
                            f"  {label}: '{gt['name']}' GT={gt_val} EXT={ext_val}")

        gc["names"]["ext_total"] += len(ext_products)

        for ext in unmatched_ext:
            page_errors.append(
                f"  EXTRA: '{ext.get('name', ext.get('raw_text', '?'))}'")
            if ext.get("origin") and _is_fresh_produce(ext.get("name", ext.get("raw_text", ""))):
                gc["origin"]["ext_with"] += 1
            for attr in ("quantity", "price", "regular_price"):
                if ext.get(attr) is not None:
                    gc[attr]["ext_with"] += 1

        page_results.append({
            "page": f"{retailer}_{date}_page{page_num}",
            "retailer": retailer,
            "gt_count": len(gt_products),
            "ext_count": len(ext_products),
            "name_matches": name_matches,
            "counts": page_counts,
            "errors": page_errors,
        })

    # ── Print results ──
    print("\n" + "=" * 60)
    print("AUTO CROPFIRST BENCHMARK RESULTS")
    print(f"Data set: {data_set} ({len(page_results)} pages)")
    print("=" * 60)

    total_gt = sum(p["gt_count"] for p in page_results)
    total_ext = sum(p["ext_count"] for p in page_results)
    print(f"GT products: {total_gt}, Extracted: {total_ext}")

    print(f"\n{'Attribute':<20} {'Recall':>8} {'Precision':>10} {'F-score':>9}")
    print("-" * 50)

    nr, np_, nf = _compute_rpf(
        gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    print(f"{'Names':<20} {_fmt(nr):>8} {_fmt(np_):>10} {_fmt(nf):>9}")

    for attr, label in [("origin", "Origins"), ("quantity", "Quantities"),
                        ("price", "Sale Prices"), ("regular_price", "Reg. Prices")]:
        r, p, f = _compute_rpf(gc[attr]["correct"], gc[attr]["gt_with"], gc[attr]["ext_with"])
        print(f"{label:<20} {_fmt(r):>8} {_fmt(p):>10} {_fmt(f):>9}")

    # Per-page summary
    print(f"\n{'Page':<35} {'GT':>4} {'EXT':>5} {'Match':>6} {'Recall':>8}")
    print("-" * 62)
    for p in page_results:
        recall = p["name_matches"] / p["gt_count"] * 100 if p["gt_count"] > 0 else 0
        print(f"{p['page']:<35} {p['gt_count']:>4} {p['ext_count']:>5} "
              f"{p['name_matches']:>6} {recall:>7.1f}%")

    # ── Generate markdown report ──
    report_lines = _generate_report(gc, page_results, data_set, data_config)
    report_dir = TRAIN_DIR if data_set == "train" else TEST_DIR
    report_path = report_dir / "ACCURACY_REPORT_CROPFIRST_AUTO.md"
    report_path.write_text("\n".join(report_lines))
    print(f"\nReport: {report_path}")

    return gc


def _generate_report(gc, page_results, data_set, data_config):
    """Generate markdown accuracy report."""
    lines = []
    lines.append("# Auto CropFirst (claude -p) — Accuracy Report")
    lines.append("")
    lines.append("**Method**: Automated CropFirst via `claude -p` (Claude Code CLI)")
    lines.append("**Model**: Claude Opus 4.6 (via Max plan, $0 cost)")
    lines.append(f"**Data set**: {data_config['name']}")
    lines.append(f"**Pages evaluated**: {len(page_results)}")
    total_gt = sum(p['gt_count'] for p in page_results)
    total_ext = sum(p['ext_count'] for p in page_results)
    lines.append(f"**Total GT products**: {total_gt}")
    lines.append(f"**Total extracted products**: {total_ext}")
    lines.append("")

    lines.append("## Overall Metrics")
    lines.append("")
    lines.append("| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |")
    lines.append("|-----------|---------|----------|-----------|--------|-----------|---------|")

    nr, np_, nf = _compute_rpf(gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    lines.append(f"| **Names** | {gc['names']['matched']} | {gc['names']['gt_total']} | "
                 f"{gc['names']['ext_total']} | **{_fmt(nr)}** | **{_fmt(np_)}** | **{_fmt(nf)}** |")

    for attr, label in [("origin", "Origins (produce)"), ("quantity", "Quantities"),
                        ("price", "Sale Prices"), ("regular_price", "Regular Prices")]:
        r, p, f = _compute_rpf(gc[attr]["correct"], gc[attr]["gt_with"], gc[attr]["ext_with"])
        lines.append(f"| **{label}** | {gc[attr]['correct']} | {gc[attr]['gt_with']} | "
                     f"{gc[attr]['ext_with']} | **{_fmt(r)}** | **{_fmt(p)}** | **{_fmt(f)}** |")

    lines.append("")
    lines.append(f"> Origin false positives: {gc['origin']['false_positive']}")
    lines.append("")

    # Per-page
    lines.append("## Per-Page Results")
    lines.append("")
    for p in page_results:
        lines.append(f"### {p['page']}")
        lines.append("")
        lines.append(f"GT: {p['gt_count']}, Extracted: {p['ext_count']}, Matched: {p['name_matches']}")
        lines.append("")
        lines.append("| Attribute | Recall | Precision | F-score |")
        lines.append("|-----------|--------|-----------|---------|")

        nr, np_, nf = _compute_rpf(p["name_matches"], p["gt_count"], p["ext_count"])
        lines.append(f"| Names | {_fmt(nr)} | {_fmt(np_)} | {_fmt(nf)} |")

        for attr, label in [("origin", "Origins"), ("quantity", "Quantities"),
                            ("price", "Prices"), ("regular_price", "Reg. Prices")]:
            pc = p["counts"]
            r, pv, f = _compute_rpf(pc[attr]["correct"], pc[attr]["gt_with"], pc[attr]["ext_with"])
            lines.append(f"| {label} | {_fmt(r)} | {_fmt(pv)} | {_fmt(f)} |")

        lines.append("")

        if p["errors"]:
            lines.append("Errors:")
            lines.append("```")
            for err in p["errors"]:
                lines.append(err)
            lines.append("```")
            lines.append("")

    return lines


# ─── Modes ──────────────────────────────────────────────────────────────────

def run_benchmark_mode(args, system_prompt):
    """Extract benchmark pages and compare with GT."""
    if args.set == "train":
        set_dir = TRAIN_DIR
        set_file = TRAIN_DIR / "train_set.json"
    else:
        set_dir = TEST_DIR
        set_file = TEST_DIR / "test_set.json"

    results_dir = set_dir / "results_cropfirst_auto"
    results_dir.mkdir(exist_ok=True)

    with open(set_file) as f:
        data_config = json.load(f)

    pages = data_config["pages"]

    # Apply filters
    if args.retailer:
        pages = [p for p in pages if p["retailer"] == args.retailer]
    if args.page:
        pages = [p for p in pages if p["page"] == args.page]

    if args.benchmark_only:
        print("Benchmark-only mode — skipping extraction")
        run_benchmark(str(results_dir), args.set)
        return

    print(f"Auto CropFirst Extraction — {args.set} set")
    print(f"Pages to extract: {len(pages)}")
    print(f"Results dir: {results_dir}")
    print()

    total_t0 = time.time()
    success_count = 0
    total_products = 0

    for i, page in enumerate(pages):
        retailer = page["retailer"]
        date = page["date"]
        page_num = page["page"]

        output_path = results_dir / f"{retailer}_{date}_page{page_num}.json"

        if output_path.exists() and not args.force:
            log.info(f"[{i+1}/{len(pages)}] {retailer} page {page_num} — exists, skipping")
            try:
                data = json.loads(output_path.read_text())
                items = data.get("items", data.get("products", []))
                success_count += 1
                total_products += len(items)
            except (json.JSONDecodeError, KeyError):
                pass
            continue

        log.info(f"[{i+1}/{len(pages)}] Extracting {retailer}_{date} page {page_num}")

        # Ensure crops exist
        if not ensure_crops(retailer, date, page_num):
            log.error(f"  Failed to generate crops — skipping")
            continue

        # Run extraction — Claude writes raw output to a temp path
        raw_output_path = results_dir / f".{retailer}_{date}_page{page_num}_raw.json"

        success, count = extract_page(
            retailer, date, page_num, raw_output_path,
            system_prompt, max_retries=args.max_retries
        )

        if success:
            # Convert to benchmark format
            raw_data = json.loads(raw_output_path.read_text())
            benchmark_data = convert_to_benchmark_format(raw_data)
            output_path.write_text(
                json.dumps(benchmark_data, indent=2, ensure_ascii=False))

            success_count += 1
            total_products += count
            log.info(f"  Saved: {output_path.name} ({count} products)")
        else:
            log.error(f"  FAILED after {args.max_retries} attempts")

    elapsed = time.time() - total_t0
    print(f"\nExtraction: {success_count}/{len(pages)} pages, "
          f"{total_products} products, {elapsed:.0f}s")

    # Run benchmark comparison
    if success_count > 0:
        run_benchmark(str(results_dir), args.set)


def run_full_mode(args, system_prompt):
    """Extract all pages for a given date."""
    if not args.date:
        print("ERROR: --full requires --date YYYYMMDD")
        sys.exit(1)

    date = args.date
    results_dir = BASE / "data" / "output_raw"
    results_dir.mkdir(exist_ok=True)

    # Find all PDFs for this date
    pdfs = sorted(FLYERS_DIR.glob(f"*_{date}.pdf"))
    if args.retailer:
        pdfs = [p for p in pdfs if p.stem.startswith(args.retailer)]

    if not pdfs:
        print(f"No PDFs found for date {date}")
        sys.exit(1)

    pages_to_extract = []
    for pdf in pdfs:
        retailer, pdf_date = parse_pdf_name(pdf)
        # Get total pages
        manifest_path = SECTIONS_DIR / f"{retailer}_{date}" / "manifest.json"
        if manifest_path.exists():
            with open(manifest_path) as f:
                manifest = json.load(f)
            total_pages = manifest["total_pages"]
        else:
            from pdf2image import pdfinfo_from_path
            total_pages = pdfinfo_from_path(str(pdf))["Pages"]

        for page_num in range(1, total_pages + 1):
            if args.page and page_num != args.page:
                continue

            output_path = results_dir / f"{retailer}_{date}_page{page_num}_cropfirst_auto.json"
            if output_path.exists() and not args.force:
                continue

            pages_to_extract.append({
                "retailer": retailer,
                "date": date,
                "page": page_num,
                "output": output_path,
            })

    print(f"Full extraction — {date}")
    print(f"PDFs: {len(pdfs)}")
    print(f"Pages to extract: {len(pages_to_extract)}")

    if not pages_to_extract:
        print("Nothing to extract.")
        return

    total_t0 = time.time()
    success = 0

    for i, task in enumerate(pages_to_extract):
        retailer = task["retailer"]
        page_num = task["page"]
        output_path = task["output"]

        log.info(f"[{i+1}/{len(pages_to_extract)}] {retailer} page {page_num}")

        if not ensure_crops(retailer, date, page_num):
            log.error(f"  Failed to generate crops — skipping")
            continue

        ok, count = extract_page(
            retailer, date, page_num, output_path,
            system_prompt, max_retries=args.max_retries
        )
        if ok:
            success += 1

    elapsed = time.time() - total_t0
    print(f"\nDone: {success}/{len(pages_to_extract)} pages in {elapsed:.0f}s")


# ─── Main ───────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Automated CropFirst extraction via claude -p",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="IMPORTANT: Run from a SEPARATE terminal, not inside Claude Code.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--benchmark", action="store_true",
                      help="Extract benchmark pages and compare with GT")
    mode.add_argument("--full", action="store_true",
                      help="Extract all pages for a date (use with --date)")

    parser.add_argument("--date", type=str, help="Flyer date (YYYYMMDD)")
    parser.add_argument("--retailer", type=str, help="Filter to one retailer")
    parser.add_argument("--page", type=int, help="Filter to one page number")
    parser.add_argument("--set", choices=["train", "test"], default="train",
                        help="Data set for benchmark (default: train)")
    parser.add_argument("--force", action="store_true",
                        help="Re-extract even if output exists")
    parser.add_argument("--max-retries", type=int, default=3,
                        help="Max retries per page (default: 3)")
    parser.add_argument("--benchmark-only", action="store_true",
                        help="Skip extraction, just run benchmark on existing results")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    # Check we're not running inside Claude Code
    if os.environ.get("CLAUDECODE"):
        print("ERROR: Cannot run inside Claude Code (nested sessions not supported).")
        print("Run this script from a SEPARATE terminal.")
        sys.exit(1)

    # Load system prompt
    if not SYSTEM_PROMPT_PATH.exists():
        print(f"ERROR: System prompt not found: {SYSTEM_PROMPT_PATH}")
        sys.exit(1)
    system_prompt = SYSTEM_PROMPT_PATH.read_text()

    if args.benchmark:
        run_benchmark_mode(args, system_prompt)
    elif args.full:
        run_full_mode(args, system_prompt)


if __name__ == "__main__":
    main()
