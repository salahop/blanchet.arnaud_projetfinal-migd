#!/usr/bin/env python3
"""Compare ground truth files with GPT-5.2 extraction results (20260212 flyers) to compute accuracy metrics."""

import json
import os
import re
import unicodedata
from difflib import SequenceMatcher
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GT_DIR = os.path.join(BASE, "data", "benchmark", "ground_truth")
RESULTS_DIR = os.path.join(BASE, "data", "benchmark", "Results")

# Only compare 20260212 files (GPT-5.2 benchmark)
PAIRS = []
for f in sorted(os.listdir(GT_DIR)):
    if f.endswith("_gt.json") and "20260212" in f:
        out_name = f.replace("_gt.json", ".json")
        gt_path = os.path.join(GT_DIR, f)
        out_path = os.path.join(RESULTS_DIR, out_name)
        if os.path.exists(out_path):
            PAIRS.append((f, gt_path, out_path))
        else:
            print(f"WARNING: No extraction found for {f}")


def normalize(s):
    if s is None:
        return None
    return s.strip().lower().replace("  ", " ")


def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def normalize_name(s):
    """Normalize name for comparison: lowercase, strip accents, normalize ligatures, collapse spaces."""
    if s is None:
        return None
    s = s.strip().lower()
    # Expand ligatures before accent stripping
    s = s.replace("œ", "oe").replace("æ", "ae")
    s = strip_accents(s)
    s = re.sub(r'\s+', ' ', s)
    return s


def name_similarity(a, b):
    return SequenceMatcher(None, normalize_name(a), normalize_name(b)).ratio()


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


def normalize_origin_set(val):
    """Split origin string by ',' or 'ou', strip accents, normalize, return sorted set."""
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    # Split by comma or " ou "
    parts = re.split(r'\s*,\s*|\s+ou\s+', val)
    return set(p.strip() for p in parts if p.strip())


FRESH_FRUIT_VEG_KEYWORDS = [
    # Fruits
    'pomme', 'orange', 'banane', 'raisin', 'fraise', 'framboise', 'bleuet', 'cerise',
    'poire', 'pêche', 'nectarine', 'abricot', 'prune', 'mangue', 'ananas', 'melon',
    'cantaloup', 'pastèque', 'kiwi', 'citron', 'lime', 'limette', 'pamplemousse',
    'clémentine', 'mandarine', 'avocat', 'grenade', 'figue', 'datte', 'litchi',
    'papaye', 'goyave', 'mûre', 'groseille', 'tangelo',
    # Légumes
    'tomate', 'concombre', 'laitue', 'salade', 'épinard', 'chou', 'brocoli',
    'chou-fleur', 'carotte', 'céleri', 'poivron', 'piment', 'oignon', 'ail',
    'échalote', 'poireau', 'asperge', 'haricot', 'pois', 'maïs', 'pomme de terre',
    'patate', 'aubergine', 'courgette', 'courge', 'citrouille', 'radis', 'navet',
    'betterave', 'fenouil', 'artichaut', 'champignon', 'persil', 'coriandre',
    'basilic', 'menthe', 'aneth', 'thym', 'romarin', 'estragon', 'ciboulette',
    'gourgane', 'fève', 'herbe', 'panais',
]


def is_fresh_fruit_or_vegetable(product_name):
    """Check if a product is a fresh fruit or vegetable based on name keywords."""
    name_lower = normalize_name(product_name)
    for kw in FRESH_FRUIT_VEG_KEYWORDS:
        kw_norm = strip_accents(kw.lower().replace("œ", "oe"))
        if re.search(r'\b' + re.escape(kw_norm) + r'[es]?\b', name_lower):
            return True
    return False


def compare_origin(gt_val, ext_val, product_name=""):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    g = normalize_origin_set(gt_val)
    e = normalize_origin_set(ext_val)
    return g == e


def normalize_quantity(val):
    """Normalize quantity for fuzzy comparison."""
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    # Replace commas with dots (decimal separator)
    val = val.replace(",", ".")
    # Remove all spaces
    val = val.replace(" ", "")
    # Normalize unit synonyms: unités/unité/unite → un
    val = re.sub(r'unites?', 'un', val)
    val = re.sub(r'unite', 'un', val)
    # Normalize separators: x and / between digits → -
    val = val.replace("/", "-")
    val = re.sub(r'(\d)x(\d)', r'\1-\2', val)
    # "1un" alone is the same as "un" (implicit quantity 1)
    if val == "1un":
        val = "un"
    return val


def compare_quantity(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    g = normalize_quantity(gt_val)
    e = normalize_quantity(ext_val)
    if g == e:
        return True
    # If GT is "unité" and EXT has specific measurement (grams, ml, kg, etc.), accept
    if g == "un" and re.match(r'\d', e):
        return True
    # If EXT has "ou" variants and GT doesn't, accept (extraction is more detailed)
    if " ou " in ext_val.lower() and " ou " not in gt_val.lower():
        return True
    # If EXT is a range (e.g., "12-330-355ml") and GT is specific (e.g., "12-355ml"),
    # accept if GT value falls within the extraction's range (same pack count + unit)
    range_match = re.match(r'(\d+)-(\d+\.?\d*)-(\d+\.?\d*)(\w+)', e)
    gt_simple = re.match(r'(\d+)-(\d+\.?\d*)(\w+)', g)
    if range_match and gt_simple:
        if (range_match.group(1) == gt_simple.group(1) and      # same pack count
            range_match.group(4) == gt_simple.group(3) and       # same unit
            float(gt_simple.group(2)) >= float(range_match.group(2)) and  # GT >= range low
            float(gt_simple.group(2)) <= float(range_match.group(3))):    # GT <= range high
            return True
    return False


def run_comparison():
    all_results = []
    page_stats = []

    global_counts = {
        "names": {"matched": 0, "gt_total": 0, "ext_total": 0},
        "origin": {"correct": 0, "total_with_gt": 0, "false_positive": 0, "total_gt_has_origin": 0, "total_gt_no_origin": 0},
        "quantity": {"correct": 0, "total_matched": 0},
        "price": {"correct": 0, "total_with_gt": 0},
        "regular_price": {"correct": 0, "total_with_gt": 0},
    }

    retailer_stats = defaultdict(lambda: {
        "names": {"matched": 0, "gt_total": 0, "ext_total": 0},
        "origin": {"correct": 0, "total_with_gt": 0},
        "quantity": {"correct": 0, "total_matched": 0},
        "price": {"correct": 0, "total_with_gt": 0},
        "regular_price": {"correct": 0, "total_with_gt": 0},
    })

    detail_rows = []

    for gt_file, gt_path, out_path in PAIRS:
        with open(gt_path) as f:
            gt_data = json.load(f)
        with open(out_path) as f:
            ext_data = json.load(f)

        gt_products = gt_data["products"]
        ext_products = ext_data["products"]

        retailer = gt_file.split("_")[0]

        matches, unmatched_ext = match_products(gt_products, ext_products)

        page_name_matches = 0
        page_origin_correct = 0
        page_origin_total = 0
        page_qty_correct = 0
        page_qty_total = 0
        page_price_correct = 0
        page_price_total = 0
        page_regprice_correct = 0
        page_regprice_total = 0
        page_errors = []

        for gt, ext in matches:
            global_counts["names"]["gt_total"] += 1
            retailer_stats[retailer]["names"]["gt_total"] += 1

            if ext is not None:
                page_name_matches += 1
                global_counts["names"]["matched"] += 1
                retailer_stats[retailer]["names"]["matched"] += 1

                # Origin (only evaluated for fresh fruits & vegetables)
                gt_origin = gt.get("origin")
                ext_origin = ext.get("origin")
                if gt_origin is not None and is_fresh_fruit_or_vegetable(gt["name"]):
                    page_origin_total += 1
                    global_counts["origin"]["total_with_gt"] += 1
                    retailer_stats[retailer]["origin"]["total_with_gt"] += 1
                    global_counts["origin"]["total_gt_has_origin"] += 1
                    if compare_origin(gt_origin, ext_origin, gt["name"]):
                        page_origin_correct += 1
                        global_counts["origin"]["correct"] += 1
                        retailer_stats[retailer]["origin"]["correct"] += 1
                    else:
                        page_errors.append(f"  Origin mismatch: '{gt['name']}' GT='{gt_origin}' EXT='{ext_origin}'")
                elif gt_origin is None:
                    global_counts["origin"]["total_gt_no_origin"] += 1
                    if ext_origin is not None:
                        global_counts["origin"]["false_positive"] += 1

                # Quantity
                gt_qty = gt.get("quantity")
                ext_qty = ext.get("quantity")
                if gt_qty is not None:
                    page_qty_total += 1
                    global_counts["quantity"]["total_matched"] += 1
                    retailer_stats[retailer]["quantity"]["total_matched"] += 1
                    if compare_quantity(gt_qty, ext_qty):
                        page_qty_correct += 1
                        global_counts["quantity"]["correct"] += 1
                        retailer_stats[retailer]["quantity"]["correct"] += 1
                    else:
                        page_errors.append(f"  Quantity mismatch: '{gt['name']}' GT='{gt_qty}' EXT='{ext_qty}'")

                # Sale Price
                gt_price = gt.get("price")
                ext_price = ext.get("price")
                if gt_price is not None:
                    page_price_total += 1
                    global_counts["price"]["total_with_gt"] += 1
                    retailer_stats[retailer]["price"]["total_with_gt"] += 1
                    if compare_price(gt_price, ext_price):
                        page_price_correct += 1
                        global_counts["price"]["correct"] += 1
                        retailer_stats[retailer]["price"]["correct"] += 1
                    else:
                        page_errors.append(f"  Price mismatch: '{gt['name']}' GT={gt_price} EXT={ext_price}")

                # Regular Price
                gt_reg = gt.get("regular_price")
                ext_reg = ext.get("regular_price")
                if gt_reg is not None:
                    page_regprice_total += 1
                    global_counts["regular_price"]["total_with_gt"] += 1
                    retailer_stats[retailer]["regular_price"]["total_with_gt"] += 1
                    if compare_price(gt_reg, ext_reg):
                        page_regprice_correct += 1
                        global_counts["regular_price"]["correct"] += 1
                        retailer_stats[retailer]["regular_price"]["correct"] += 1
                    else:
                        page_errors.append(f"  Regular price mismatch: '{gt['name']}' GT={gt_reg} EXT={ext_reg}")
            else:
                page_errors.append(f"  MISSING product: '{gt['name']}'")

        global_counts["names"]["ext_total"] += len(ext_products)
        retailer_stats[retailer]["names"]["ext_total"] += len(ext_products)

        for ext in unmatched_ext:
            page_errors.append(f"  EXTRA product: '{ext['name']}'")

        page_stats.append({
            "file": gt_file.replace("_gt.json", ""),
            "retailer": retailer,
            "gt_count": len(gt_products),
            "ext_count": len(ext_products),
            "name_matches": page_name_matches,
            "origin": (page_origin_correct, page_origin_total),
            "quantity": (page_qty_correct, page_qty_total),
            "price": (page_price_correct, page_price_total),
            "regular_price": (page_regprice_correct, page_regprice_total),
            "errors": page_errors,
        })

    return global_counts, page_stats, retailer_stats


def pct(num, den):
    if den == 0:
        return "N/A"
    return f"{num/den*100:.1f}%"


def generate_report(global_counts, page_stats, retailer_stats):
    lines = []
    lines.append("# GPT-5.2 Extraction Accuracy Report")
    lines.append("")
    lines.append(f"**Date**: 2026-02-16")
    lines.append(f"**Model**: OpenAI GPT-5.2 (migrated from GPT-4o)")
    lines.append(f"**Flyers**: 20260212 (6 retailers, 1 random page each)")
    lines.append(f"**Pages evaluated**: {len(page_stats)}")
    total_gt = sum(p['gt_count'] for p in page_stats)
    total_ext = sum(p['ext_count'] for p in page_stats)
    lines.append(f"**Total ground truth products**: {total_gt}")
    lines.append(f"**Total extracted products**: {total_ext}")
    lines.append("")

    # Comparison with previous results
    lines.append("## Comparison with Previous Benchmark (GPT-4o, 20260205)")
    lines.append("")
    lines.append("| Attribute | GPT-4o (20260205) | GPT-5.2 (20260212) | Change |")
    lines.append("|-----------|-------------------|--------------------|---------| ")

    gc = global_counts
    name_recall_val = gc["names"]["matched"] / gc["names"]["gt_total"] * 100 if gc["names"]["gt_total"] > 0 else 0
    name_prec_val = gc["names"]["matched"] / gc["names"]["ext_total"] * 100 if gc["names"]["ext_total"] > 0 else 0
    origin_val = gc["origin"]["correct"] / gc["origin"]["total_with_gt"] * 100 if gc["origin"]["total_with_gt"] > 0 else 0
    qty_val = gc["quantity"]["correct"] / gc["quantity"]["total_matched"] * 100 if gc["quantity"]["total_matched"] > 0 else 0
    price_val = gc["price"]["correct"] / gc["price"]["total_with_gt"] * 100 if gc["price"]["total_with_gt"] > 0 else 0
    regprice_val = gc["regular_price"]["correct"] / gc["regular_price"]["total_with_gt"] * 100 if gc["regular_price"]["total_with_gt"] > 0 else 0

    # Previous benchmark values (from ACCURACY_REPORT.md)
    prev = {"name_recall": 97.2, "name_prec": 90.9, "origins": 92.1, "qty": 85.1, "prices": 94.2, "reg_prices": 71.7}

    def delta(new, old):
        d = new - old
        if d > 0:
            return f"+{d:.1f}pp"
        elif d < 0:
            return f"{d:.1f}pp"
        return "0"

    lines.append(f"| Name Recall | {prev['name_recall']:.1f}% | {name_recall_val:.1f}% | {delta(name_recall_val, prev['name_recall'])} |")
    lines.append(f"| Name Precision | {prev['name_prec']:.1f}% | {name_prec_val:.1f}% | {delta(name_prec_val, prev['name_prec'])} |")
    lines.append(f"| Origins | {prev['origins']:.1f}% | {origin_val:.1f}% | {delta(origin_val, prev['origins'])} |")
    lines.append(f"| Quantities | {prev['qty']:.1f}% | {qty_val:.1f}% | {delta(qty_val, prev['qty'])} |")
    lines.append(f"| Sale Prices | {prev['prices']:.1f}% | {price_val:.1f}% | {delta(price_val, prev['prices'])} |")
    lines.append(f"| Regular Prices | {prev['reg_prices']:.1f}% | {regprice_val:.1f}% | {delta(regprice_val, prev['reg_prices'])} |")
    lines.append("")

    # Global summary
    lines.append("## Overall Accuracy (GPT-5.2)")
    lines.append("")

    name_recall = pct(gc["names"]["matched"], gc["names"]["gt_total"])
    name_precision = pct(gc["names"]["matched"], gc["names"]["ext_total"])

    lines.append("| Attribute | Correct | Total | Accuracy |")
    lines.append("|-----------|---------|-------|----------|")
    lines.append(f"| **Product Names (Recall)** | {gc['names']['matched']} | {gc['names']['gt_total']} | **{name_recall}** |")
    lines.append(f"| **Product Names (Precision)** | {gc['names']['matched']} | {gc['names']['ext_total']} | **{name_precision}** |")
    lines.append(f"| **Origins** | {gc['origin']['correct']} | {gc['origin']['total_with_gt']} | **{pct(gc['origin']['correct'], gc['origin']['total_with_gt'])}** |")
    lines.append(f"| **Quantities** | {gc['quantity']['correct']} | {gc['quantity']['total_matched']} | **{pct(gc['quantity']['correct'], gc['quantity']['total_matched'])}** |")
    lines.append(f"| **Sale Prices** | {gc['price']['correct']} | {gc['price']['total_with_gt']} | **{pct(gc['price']['correct'], gc['price']['total_with_gt'])}** |")
    lines.append(f"| **Regular Prices** | {gc['regular_price']['correct']} | {gc['regular_price']['total_with_gt']} | **{pct(gc['regular_price']['correct'], gc['regular_price']['total_with_gt'])}** |")
    lines.append("")

    lines.append(f"> Origin false positives (extraction added origin where GT has none): {gc['origin']['false_positive']}")
    lines.append("")

    # Per-retailer breakdown
    lines.append("## Accuracy by Retailer")
    lines.append("")
    lines.append("| Retailer | Page | Name Recall | Origins | Quantities | Sale Prices | Regular Prices |")
    lines.append("|----------|------|-------------|---------|------------|-------------|----------------|")

    for p in page_stats:
        retailer = p["retailer"]
        rs = retailer_stats[retailer]
        nr = pct(rs["names"]["matched"], rs["names"]["gt_total"])
        oa = pct(rs["origin"]["correct"], rs["origin"]["total_with_gt"])
        qa = pct(rs["quantity"]["correct"], rs["quantity"]["total_matched"])
        pa = pct(rs["price"]["correct"], rs["price"]["total_with_gt"])
        rpa = pct(rs["regular_price"]["correct"], rs["regular_price"]["total_with_gt"])
        lines.append(f"| {retailer.capitalize()} | {p['file']} | {nr} | {oa} | {qa} | {pa} | {rpa} |")
    lines.append("")

    # Detailed errors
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


if __name__ == "__main__":
    global_counts, page_stats, retailer_stats = run_comparison()
    report = generate_report(global_counts, page_stats, retailer_stats)

    output_path = os.path.join(BASE, "docs", "ACCURACY_REPORT_GPT52.md")
    with open(output_path, "w") as f:
        f.write(report)

    print(f"Report written to {output_path}")
    print()
    print("=== GPT-5.2 BENCHMARK SUMMARY ===")
    gc = global_counts
    print(f"Name Recall:     {pct(gc['names']['matched'], gc['names']['gt_total'])}")
    print(f"Name Precision:  {pct(gc['names']['matched'], gc['names']['ext_total'])}")
    print(f"Origins:         {pct(gc['origin']['correct'], gc['origin']['total_with_gt'])}")
    print(f"Quantities:      {pct(gc['quantity']['correct'], gc['quantity']['total_matched'])}")
    print(f"Sale Prices:     {pct(gc['price']['correct'], gc['price']['total_with_gt'])}")
    print(f"Regular Prices:  {pct(gc['regular_price']['correct'], gc['regular_price']['total_with_gt'])}")
