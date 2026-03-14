#!/usr/bin/env python3
"""Benchmark Crop-First 2-Pass extraction accuracy on the held-out test set.

Compares manually extracted crop-first results against ground truth
using the same relaxation rules as the GPT-5.2 benchmark.

Usage:
    python3 scripts/benchmark_accuracy_cropfirst.py
"""

import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DIR = os.path.join(BASE, "data", "train_and_test_data", "test")
GT_DIR = os.path.join(TEST_DIR, "ground_truth")
RESULTS_DIR = os.path.join(TEST_DIR, "results_cropfirst")
GPT_RESULTS_DIR = os.path.join(TEST_DIR, "results")
TEST_SET_PATH = os.path.join(TEST_DIR, "test_set.json")

with open(TEST_SET_PATH) as f:
    TEST_SET = json.load(f)


# ─── Normalization helpers (identical to GPT-5.2 benchmark) ──────────────────

def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def normalize_name(s):
    if s is None:
        return None
    s = s.strip().lower()
    s = s.replace("œ", "oe").replace("æ", "ae")
    s = strip_accents(s)
    s = re.sub(r'\s+', ' ', s)
    return s


def name_similarity(a, b):
    return SequenceMatcher(None, normalize_name(a), normalize_name(b)).ratio()


def normalize_origin_set(val):
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    parts = re.split(r'\s*,\s*|\s+ou\s+|\s+et\s+', val)
    return set(p.strip().replace("-", " ") for p in parts if p.strip())


def normalize_origin_words(val):
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    val = val.replace("-", " ")
    val = re.sub(r'[,;]', ' ', val)
    words = val.split()
    stopwords = {'ou', 'et', 'de', 'du', 'des', 'd', 'l', 'le', 'la', 'les'}
    return set(w for w in words if w not in stopwords)


def normalize_quantity(val):
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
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


# ─── Fresh produce detection ────────────────────────────────────────────────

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


def is_fresh_fruit_or_vegetable(product_name):
    name_lower = normalize_name(product_name)
    for kw in FRESH_FRUIT_VEG_KEYWORDS:
        kw_norm = strip_accents(kw.lower().replace("œ", "oe"))
        if re.search(r'\b' + re.escape(kw_norm) + r'[es]?\b', name_lower):
            return True
    return False


# ─── Comparison functions ────────────────────────────────────────────────────

def match_products(gt_products, ext_products):
    used_ext = set()
    matches = []

    for gt in gt_products:
        best_score = 0
        best_idx = -1
        gt_name = gt["name"]

        for i, ext in enumerate(ext_products):
            if i in used_ext:
                continue
            score = name_similarity(gt_name, ext["name"])
            if score > best_score:
                best_score = score
                best_idx = i

        if best_score >= 0.6 and best_idx >= 0:
            matches.append((gt, ext_products[best_idx]))
            used_ext.add(best_idx)
        else:
            matches.append((gt, None))

    unmatched_ext = [ext_products[i] for i in range(len(ext_products)) if i not in used_ext]
    return matches, unmatched_ext


def compare_price(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    return abs(float(gt_val) - float(ext_val)) < 0.02


def compare_origin(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    if normalize_origin_set(gt_val) == normalize_origin_set(ext_val):
        return True
    return normalize_origin_words(gt_val) == normalize_origin_words(ext_val)


def parse_qty_range(val):
    m = re.match(r'^(\d+\.?\d*)(\w*)-(\d+\.?\d*)(\w*)$', val)
    if m:
        unit = m.group(4) or m.group(2)
        return float(m.group(1)), float(m.group(3)), unit
    m = re.match(r'^(\d+\.?\d*)(\w+)$', val)
    if m:
        return float(m.group(1)), float(m.group(1)), m.group(2)
    return None


def compare_quantity(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    g = normalize_quantity(gt_val)
    e = normalize_quantity(ext_val)
    if g == e:
        return True
    if g == "un" and re.match(r'\d', e):
        return True
    if " ou " in ext_val.lower() and " ou " not in gt_val.lower():
        return True

    gt_parsed = parse_qty_range(g)
    ext_parsed = parse_qty_range(e)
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

    range_match = re.match(r'(\d+)-(\d+\.?\d*)-(\d+\.?\d*)(\w+)', e)
    gt_simple = re.match(r'(\d+)-(\d+\.?\d*)(\w+)', g)
    if range_match and gt_simple:
        if (range_match.group(1) == gt_simple.group(1) and
            range_match.group(4) == gt_simple.group(3) and
            float(gt_simple.group(2)) >= float(range_match.group(2)) and
            float(gt_simple.group(2)) <= float(range_match.group(3))):
            return True
    return False


# ─── Main comparison logic ───────────────────────────────────────────────────

def make_empty_counts():
    return {
        "names": {"matched": 0, "gt_total": 0, "ext_total": 0},
        "origin": {"correct": 0, "gt_with": 0, "ext_with": 0, "false_positive": 0},
        "quantity": {"correct": 0, "gt_with": 0, "ext_with": 0},
        "price": {"correct": 0, "gt_with": 0, "ext_with": 0},
        "regular_price": {"correct": 0, "gt_with": 0, "ext_with": 0},
    }


def run_comparison():
    page_stats = []
    global_counts = make_empty_counts()
    retailer_stats = defaultdict(make_empty_counts)

    for page in TEST_SET["pages"]:
        retailer = page["retailer"]
        date = page["date"]
        page_num = page["page"]
        gt_name = f"{retailer}_{date}_page{page_num}_gt.json"
        res_name = f"{retailer}_{date}_page{page_num}.json"
        gt_path = os.path.join(GT_DIR, gt_name)
        res_path = os.path.join(RESULTS_DIR, res_name)

        if not os.path.exists(gt_path):
            print(f"WARNING: Missing ground truth file {gt_name}")
            continue
        if not os.path.exists(res_path):
            print(f"WARNING: Missing extraction result {res_name} — skipping")
            continue

        with open(gt_path) as f:
            gt_products = json.load(f)["products"]
        with open(res_path) as f:
            ext_data = json.load(f)
            ext_products = ext_data.get("products", ext_data.get("items", []))
            # Normalize field names if using cropfirst format
            for p in ext_products:
                if "raw_text" in p and "name" not in p:
                    p["name"] = p["raw_text"]
                if "quantity_text" in p and "quantity" not in p:
                    p["quantity"] = p["quantity_text"]

        matches, unmatched_ext = match_products(gt_products, ext_products)

        page_errors = []
        page_name_matches = 0
        page_counts = {attr: {"correct": 0, "gt_with": 0, "ext_with": 0}
                       for attr in ("origin", "quantity", "price", "regular_price")}

        for gt, ext in matches:
            global_counts["names"]["gt_total"] += 1
            retailer_stats[retailer]["names"]["gt_total"] += 1

            if ext is None:
                page_errors.append(f"  MISSING product: '{gt['name']}'")
                if gt.get("origin") is not None and is_fresh_fruit_or_vegetable(gt["name"]):
                    global_counts["origin"]["gt_with"] += 1
                    retailer_stats[retailer]["origin"]["gt_with"] += 1
                    page_counts["origin"]["gt_with"] += 1
                for attr in ("quantity", "price", "regular_price"):
                    if gt.get(attr) is not None:
                        global_counts[attr]["gt_with"] += 1
                        retailer_stats[retailer][attr]["gt_with"] += 1
                        page_counts[attr]["gt_with"] += 1
                continue

            page_name_matches += 1
            global_counts["names"]["matched"] += 1
            retailer_stats[retailer]["names"]["matched"] += 1

            # ── Origin (fresh produce only) ──
            gt_origin = gt.get("origin")
            ext_origin = ext.get("origin")
            is_produce = is_fresh_fruit_or_vegetable(gt["name"])

            if gt_origin is not None and is_produce:
                global_counts["origin"]["gt_with"] += 1
                retailer_stats[retailer]["origin"]["gt_with"] += 1
                page_counts["origin"]["gt_with"] += 1
            if ext_origin is not None and is_produce:
                global_counts["origin"]["ext_with"] += 1
                retailer_stats[retailer]["origin"]["ext_with"] += 1
                page_counts["origin"]["ext_with"] += 1

            if gt_origin is not None and is_produce:
                if compare_origin(gt_origin, ext_origin):
                    global_counts["origin"]["correct"] += 1
                    retailer_stats[retailer]["origin"]["correct"] += 1
                    page_counts["origin"]["correct"] += 1
                else:
                    page_errors.append(f"  Origin mismatch: '{gt['name']}' GT='{gt_origin}' EXT='{ext_origin}'")
            elif gt_origin is None and ext_origin is not None:
                global_counts["origin"]["false_positive"] += 1

            # ── Quantity, Price, Regular Price ──
            for attr, compare_fn, label in [
                ("quantity", compare_quantity, "Quantity"),
                ("price", compare_price, "Price"),
                ("regular_price", compare_price, "Regular price"),
            ]:
                gt_val = gt.get(attr)
                ext_val = ext.get(attr)

                if gt_val is not None:
                    global_counts[attr]["gt_with"] += 1
                    retailer_stats[retailer][attr]["gt_with"] += 1
                    page_counts[attr]["gt_with"] += 1
                if ext_val is not None:
                    global_counts[attr]["ext_with"] += 1
                    retailer_stats[retailer][attr]["ext_with"] += 1
                    page_counts[attr]["ext_with"] += 1

                if gt_val is not None:
                    if compare_fn(gt_val, ext_val):
                        global_counts[attr]["correct"] += 1
                        retailer_stats[retailer][attr]["correct"] += 1
                        page_counts[attr]["correct"] += 1
                    else:
                        page_errors.append(f"  {label} mismatch: '{gt['name']}' GT={gt_val} EXT={ext_val}")

        global_counts["names"]["ext_total"] += len(ext_products)
        retailer_stats[retailer]["names"]["ext_total"] += len(ext_products)

        for ext in unmatched_ext:
            page_errors.append(f"  EXTRA product: '{ext.get('name', ext.get('raw_text', '?'))}'")
            if ext.get("origin") is not None and is_fresh_fruit_or_vegetable(ext.get("name", ext.get("raw_text", ""))):
                global_counts["origin"]["ext_with"] += 1
                retailer_stats[retailer]["origin"]["ext_with"] += 1
                page_counts["origin"]["ext_with"] += 1
            for attr in ("quantity", "price", "regular_price"):
                if ext.get(attr) is not None:
                    global_counts[attr]["ext_with"] += 1
                    retailer_stats[retailer][attr]["ext_with"] += 1
                    page_counts[attr]["ext_with"] += 1

        page_stats.append({
            "file": f"{retailer}_{date}_page{page_num}",
            "retailer": retailer,
            "gt_count": len(gt_products),
            "ext_count": len(ext_products),
            "name_matches": page_name_matches,
            "counts": page_counts,
            "errors": page_errors,
        })

    return global_counts, page_stats, retailer_stats


# ─── Metric computation ─────────────────────────────────────────────────────

def compute_rpf(correct, gt_total, ext_total):
    recall = correct / gt_total * 100 if gt_total > 0 else None
    precision = correct / ext_total * 100 if ext_total > 0 else None
    if recall is not None and precision is not None and (recall + precision) > 0:
        fscore = 2 * recall * precision / (recall + precision)
    else:
        fscore = None
    return recall, precision, fscore


def fmt(val):
    return f"{val:.1f}%" if val is not None else "N/A"


# ─── GPT-5.2 dynamic evaluation ──────────────────────────────────────────────

def evaluate_gpt52():
    """Run the same evaluation on GPT-5.2 results for direct comparison."""
    gc = make_empty_counts()
    page_stats = []

    for page in TEST_SET["pages"]:
        retailer = page["retailer"]
        date = page["date"]
        page_num = page["page"]
        gt_name = f"{retailer}_{date}_page{page_num}_gt.json"
        res_name = f"{retailer}_{date}_page{page_num}.json"
        gt_path = os.path.join(GT_DIR, gt_name)
        res_path = os.path.join(GPT_RESULTS_DIR, res_name)

        if not os.path.exists(gt_path) or not os.path.exists(res_path):
            continue

        with open(gt_path) as f:
            gt_products = json.load(f)["products"]
        with open(res_path) as f:
            data = json.load(f)
            ext_products = data.get("products", [])

        matches, unmatched_ext = match_products(gt_products, ext_products)
        page_name_matches = 0
        page_counts = {attr: {"correct": 0, "gt_with": 0, "ext_with": 0}
                       for attr in ("origin", "quantity", "price", "regular_price")}

        for gt, ext in matches:
            gc["names"]["gt_total"] += 1
            if ext is None:
                if gt.get("origin") is not None and is_fresh_fruit_or_vegetable(gt["name"]):
                    gc["origin"]["gt_with"] += 1
                    page_counts["origin"]["gt_with"] += 1
                for attr in ("quantity", "price", "regular_price"):
                    if gt.get(attr) is not None:
                        gc[attr]["gt_with"] += 1
                        page_counts[attr]["gt_with"] += 1
                continue

            page_name_matches += 1
            gc["names"]["matched"] += 1

            gt_origin = gt.get("origin")
            ext_origin = ext.get("origin")
            is_produce = is_fresh_fruit_or_vegetable(gt["name"])
            if gt_origin is not None and is_produce:
                gc["origin"]["gt_with"] += 1
                page_counts["origin"]["gt_with"] += 1
            if ext_origin is not None and is_produce:
                gc["origin"]["ext_with"] += 1
                page_counts["origin"]["ext_with"] += 1
            if gt_origin is not None and is_produce:
                if compare_origin(gt_origin, ext_origin):
                    gc["origin"]["correct"] += 1
                    page_counts["origin"]["correct"] += 1

            for attr, compare_fn in [("quantity", compare_quantity), ("price", compare_price), ("regular_price", compare_price)]:
                gt_val = gt.get(attr)
                ext_val = ext.get(attr)
                if gt_val is not None:
                    gc[attr]["gt_with"] += 1
                    page_counts[attr]["gt_with"] += 1
                if ext_val is not None:
                    gc[attr]["ext_with"] += 1
                    page_counts[attr]["ext_with"] += 1
                if gt_val is not None and compare_fn(gt_val, ext_val):
                    gc[attr]["correct"] += 1
                    page_counts[attr]["correct"] += 1

        gc["names"]["ext_total"] += len(ext_products)
        for ext in unmatched_ext:
            if ext.get("origin") is not None and is_fresh_fruit_or_vegetable(ext.get("name", "")):
                gc["origin"]["ext_with"] += 1
            for attr in ("quantity", "price", "regular_price"):
                if ext.get(attr) is not None:
                    gc[attr]["ext_with"] += 1

        page_stats.append({
            "file": f"{retailer}_{date}_page{page_num}",
            "gt_count": len(gt_products),
            "ext_count": len(ext_products),
            "name_matches": page_name_matches,
            "counts": page_counts,
        })

    return gc, page_stats


# ─── Report generation ──────────────────────────────────────────────────────

ATTR_LABELS = [
    ("origin", "Origins (produce)"),
    ("quantity", "Quantities"),
    ("price", "Sale Prices"),
    ("regular_price", "Regular Prices"),
]


def generate_report(global_counts, page_stats, retailer_stats):
    gc = global_counts
    lines = []

    lines.append("# Crop-First 2-Pass — Accuracy Report")
    lines.append("")
    lines.append("**Model**: Claude Code (Opus 4.6 vision, zero-cost via Max plan)")
    lines.append(f"**Test set**: {TEST_SET['name']}")
    lines.append(f"**Pages evaluated**: {len(page_stats)}")
    total_gt = sum(p['gt_count'] for p in page_stats)
    total_ext = sum(p['ext_count'] for p in page_stats)
    lines.append(f"**Total ground truth products**: {total_gt}")
    lines.append(f"**Total extracted products**: {total_ext}")
    lines.append("")

    # ── Overall metrics ──
    lines.append("## Overall Metrics")
    lines.append("")
    lines.append("| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |")
    lines.append("|-----------|---------|----------|-----------|--------|-----------|---------|")

    nr, np_, nf = compute_rpf(gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    lines.append(f"| **Product Names** | {gc['names']['matched']} | {gc['names']['gt_total']} | {gc['names']['ext_total']} | **{fmt(nr)}** | **{fmt(np_)}** | **{fmt(nf)}** |")

    for attr, label in ATTR_LABELS:
        r, p, f = compute_rpf(gc[attr]["correct"], gc[attr]["gt_with"], gc[attr]["ext_with"])
        lines.append(f"| **{label}** | {gc[attr]['correct']} | {gc[attr]['gt_with']} | {gc[attr]['ext_with']} | **{fmt(r)}** | **{fmt(p)}** | **{fmt(f)}** |")

    lines.append("")
    lines.append(f"> Origin false positives (extraction added origin where GT has none): {gc['origin']['false_positive']}")
    lines.append("")

    # ── Side-by-side vs GPT-5.2 (dynamic) ──
    lines.append("## Comparison vs GPT-5.2")
    lines.append("")
    lines.append("| Attribute | Crop-First Recall | GPT-5.2 Recall | Delta | Crop-First Prec | GPT-5.2 Prec | Delta |")
    lines.append("|-----------|:-:|:-:|:-:|:-:|:-:|:-:|")

    gc_gpt, _ = evaluate_gpt52()

    def _fmt_delta(a, b):
        if a is None or b is None:
            return "N/A"
        d = a - b
        return f"{'+' if d >= 0 else ''}{d:.1f}pp"

    nr2, np2, _ = compute_rpf(gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    gr, gp, _ = compute_rpf(gc_gpt["names"]["matched"], gc_gpt["names"]["gt_total"], gc_gpt["names"]["ext_total"])
    lines.append(f"| Names | {fmt(nr2)} | {fmt(gr)} | {_fmt_delta(nr2, gr)} | {fmt(np2)} | {fmt(gp)} | {_fmt_delta(np2, gp)} |")

    for attr, label in ATTR_LABELS:
        r, p, _ = compute_rpf(gc[attr]["correct"], gc[attr]["gt_with"], gc[attr]["ext_with"])
        gr, gp, _ = compute_rpf(gc_gpt[attr]["correct"], gc_gpt[attr]["gt_with"], gc_gpt[attr]["ext_with"])
        lines.append(f"| {label} | {fmt(r)} | {fmt(gr)} | {_fmt_delta(r, gr)} | {fmt(p)} | {fmt(gp)} | {_fmt_delta(p, gp)} |")

    lines.append("")

    # ── Per-page metrics ──
    lines.append("## Metrics by Page")
    lines.append("")

    for p in page_stats:
        lines.append(f"### {p['retailer'].capitalize()} — {p['file']}")
        lines.append("")
        lines.append(f"GT: {p['gt_count']} products, Extracted: {p['ext_count']}, Matched: {p['name_matches']}")
        lines.append("")
        lines.append("| Attribute | Recall | Precision | F-score |")
        lines.append("|-----------|--------|-----------|---------|")

        nr, np_, nf = compute_rpf(p["name_matches"], p["gt_count"], p["ext_count"])
        lines.append(f"| Product Names | {fmt(nr)} | {fmt(np_)} | {fmt(nf)} |")

        pc = p["counts"]
        for attr, label in ATTR_LABELS:
            r, p_val, f = compute_rpf(pc[attr]["correct"], pc[attr]["gt_with"], pc[attr]["ext_with"])
            lines.append(f"| {label} | {fmt(r)} | {fmt(p_val)} | {fmt(f)} |")

        lines.append("")

    # ── Detailed errors ──
    lines.append("## Detailed Errors by Page")
    lines.append("")

    for p in page_stats:
        lines.append(f"### {p['file']}")
        lines.append("")
        lines.append(f"GT products: {p['gt_count']}, Extracted: {p['ext_count']}, Matched: {p['name_matches']}")
        lines.append("")
        if p["errors"]:
            lines.append("```")
            for err in p["errors"]:
                lines.append(err)
            lines.append("```")
        else:
            lines.append("No errors detected.")
        lines.append("")

    return "\n".join(lines)


# ─── Main ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse as _ap
    _parser = _ap.ArgumentParser(description="Benchmark Crop-First extraction accuracy")
    _parser.add_argument("--results-dir", type=str, default=None,
                         help="Override results directory (default: results_cropfirst)")
    _parser.add_argument("--report-path", type=str, default=None,
                         help="Override output report path")
    _args = _parser.parse_args()

    if _args.results_dir:
        RESULTS_DIR = _args.results_dir

    print("=" * 60)
    print("CROP-FIRST 2-PASS TEST SET BENCHMARK")
    print(f"Pages: {len(TEST_SET['pages'])}")
    print(f"Results dir: {RESULTS_DIR}")
    print("=" * 60)

    # Check which pages have results
    missing = []
    for page in TEST_SET["pages"]:
        res_name = f"{page['retailer']}_{page['date']}_page{page['page']}.json"
        res_path = os.path.join(RESULTS_DIR, res_name)
        if not os.path.exists(res_path):
            missing.append(res_name)

    if missing:
        print(f"\nWARNING: {len(missing)} pages not yet extracted:")
        for m in missing:
            print(f"  - {m}")
        print(f"\nProceeding with {len(TEST_SET['pages']) - len(missing)} available pages...")

    # Run comparison
    print("\n--- Evaluation ---")
    global_counts, page_stats, retailer_stats = run_comparison()

    if not page_stats:
        print("ERROR: No pages to evaluate. Extract pages first.")
        sys.exit(1)

    report = generate_report(global_counts, page_stats, retailer_stats)

    output_path = _args.report_path or os.path.join(TEST_DIR, "ACCURACY_REPORT_CROPFIRST.md")
    with open(output_path, "w") as f:
        f.write(report)

    print(f"\nReport written to {output_path}")
    print()

    gc = global_counts
    gc_gpt, gpt_page_stats = evaluate_gpt52()

    print(f"\n  GPT-5.2: {len(gpt_page_stats)} pages evaluated")

    print("\n=== CROP-FIRST vs GPT-5.2 (Recall) ===")
    print(f"{'Attribute':<20} {'Crop-First':>12} {'GPT-5.2':>10} {'Delta':>10}")
    print("-" * 55)

    def _delta(a, b):
        if a is None or b is None:
            return ""
        d = a - b
        return f"{'+' if d >= 0 else ''}{d:.1f}pp"

    nr, np_, nf = compute_rpf(gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    gr, gp, gf = compute_rpf(gc_gpt["names"]["matched"], gc_gpt["names"]["gt_total"], gc_gpt["names"]["ext_total"])
    print(f"{'Names':<20} {fmt(nr):>12} {fmt(gr):>10} {_delta(nr, gr):>10}")

    for attr, label in [("origin", "Origins"), ("quantity", "Quantities"),
                        ("price", "Sale Prices"), ("regular_price", "Reg. Prices")]:
        r, p, f = compute_rpf(gc[attr]["correct"], gc[attr]["gt_with"], gc[attr]["ext_with"])
        gr, gp, gf = compute_rpf(gc_gpt[attr]["correct"], gc_gpt[attr]["gt_with"], gc_gpt[attr]["ext_with"])
        print(f"{label:<20} {fmt(r):>12} {fmt(gr):>10} {_delta(r, gr):>10}")

    # Per-page name recall comparison
    gpt_by_file = {p["file"]: p for p in gpt_page_stats}
    crop_by_file = {p["file"]: p for p in page_stats}

    print(f"\n{'Page':<32} {'GT':>4} {'GPT':>5} {'Crop':>5}  {'GPT-R':>7} {'Crop-R':>7} {'Delta':>7}")
    print("-" * 72)
    for page in TEST_SET["pages"]:
        f = f"{page['retailer']}_{page['date']}_page{page['page']}"
        g = gpt_by_file.get(f)
        c = crop_by_file.get(f)
        if not g and not c:
            continue
        gt_n = g["gt_count"] if g else (c["gt_count"] if c else 0)
        gpt_match = g["name_matches"] if g else 0
        crop_match = c["name_matches"] if c else 0
        gpt_ext = g["ext_count"] if g else 0
        crop_ext = c["ext_count"] if c else 0
        gpt_r = gpt_match / gt_n * 100 if gt_n > 0 else 0
        crop_r = crop_match / gt_n * 100 if gt_n > 0 else 0
        d = crop_r - gpt_r
        sign = "+" if d >= 0 else ""
        print(f"{f:<32} {gt_n:>4} {gpt_ext:>5} {crop_ext:>5}  {gpt_r:>6.1f}% {crop_r:>6.1f}% {sign}{d:>5.1f}pp")
