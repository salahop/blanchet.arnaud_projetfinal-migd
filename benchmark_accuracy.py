#!/usr/bin/env python3
"""Compare ground truth files with extraction output to compute accuracy metrics."""

import json
import os
import unicodedata
from difflib import SequenceMatcher
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
GT_DIR = os.path.join(BASE, "data", "benchmark", "ground_truth")
OUT_DIR = os.path.join(BASE, "data", "output")

# Map ground truth files to output files
PAIRS = []
for f in sorted(os.listdir(GT_DIR)):
    if f.endswith("_gt.json"):
        out_name = f.replace("_gt.json", ".json")
        gt_path = os.path.join(GT_DIR, f)
        out_path = os.path.join(OUT_DIR, out_name)
        if os.path.exists(out_path):
            PAIRS.append((f, gt_path, out_path))
        else:
            print(f"WARNING: No extraction found for {f}")


def normalize(s):
    """Normalize string for comparison."""
    if s is None:
        return None
    return s.strip().lower().replace("  ", " ")


def name_similarity(a, b):
    """Compute similarity ratio between two product names."""
    return SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def match_products(gt_products, ext_products):
    """Match GT products to extraction products using fuzzy name matching.
    Returns list of (gt_product, ext_product_or_None) tuples, plus unmatched extraction products.
    """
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
    """Compare two price values. Returns True if they match."""
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    return abs(float(gt_val) - float(ext_val)) < 0.02


def strip_accents(s):
    """Remove accents from string for comparison."""
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def compare_origin(gt_val, ext_val):
    """Compare origins with normalization (accent-insensitive)."""
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    g = strip_accents(normalize(gt_val))
    e = strip_accents(normalize(ext_val))
    return g == e


def compare_quantity(gt_val, ext_val):
    """Compare quantities with normalization."""
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    g = normalize(gt_val).replace(" ", "")
    e = normalize(ext_val).replace(" ", "")
    return g == e


def run_comparison():
    """Run the full comparison and return results."""
    all_results = []

    # Per-page stats
    page_stats = []

    # Global counters
    global_counts = {
        "names": {"matched": 0, "gt_total": 0, "ext_total": 0},
        "origin": {"correct": 0, "total_with_gt": 0, "false_positive": 0, "total_gt_has_origin": 0, "total_gt_no_origin": 0},
        "quantity": {"correct": 0, "total_matched": 0},
        "price": {"correct": 0, "total_with_gt": 0},
        "regular_price": {"correct": 0, "total_with_gt": 0},
    }

    # Per-retailer stats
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

        # Derive retailer from filename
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

                # Origin
                gt_origin = gt.get("origin")
                ext_origin = ext.get("origin")
                if gt_origin is not None:
                    page_origin_total += 1
                    global_counts["origin"]["total_with_gt"] += 1
                    retailer_stats[retailer]["origin"]["total_with_gt"] += 1
                    global_counts["origin"]["total_gt_has_origin"] += 1
                    if compare_origin(gt_origin, ext_origin):
                        page_origin_correct += 1
                        global_counts["origin"]["correct"] += 1
                        retailer_stats[retailer]["origin"]["correct"] += 1
                    else:
                        page_errors.append(f"  Origin mismatch: '{gt['name']}' GT='{gt_origin}' EXT='{ext_origin}'")
                else:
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

        # Extra products in extraction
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
    """Generate markdown report."""
    lines = []
    lines.append("# Extraction Accuracy Report")
    lines.append("")
    lines.append(f"**Date**: 2026-02-16")
    lines.append(f"**Pages evaluated**: {len(page_stats)}")
    total_gt = sum(p['gt_count'] for p in page_stats)
    total_ext = sum(p['ext_count'] for p in page_stats)
    lines.append(f"**Total ground truth products**: {total_gt}")
    lines.append(f"**Total extracted products**: {total_ext}")
    lines.append("")

    # Global summary
    lines.append("## Overall Accuracy")
    lines.append("")

    gc = global_counts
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
    lines.append("| Retailer | Name Recall | Origins | Quantities | Sale Prices | Regular Prices |")
    lines.append("|----------|-------------|---------|------------|-------------|----------------|")

    for retailer in sorted(retailer_stats.keys()):
        rs = retailer_stats[retailer]
        nr = pct(rs["names"]["matched"], rs["names"]["gt_total"])
        oa = pct(rs["origin"]["correct"], rs["origin"]["total_with_gt"])
        qa = pct(rs["quantity"]["correct"], rs["quantity"]["total_matched"])
        pa = pct(rs["price"]["correct"], rs["price"]["total_with_gt"])
        rpa = pct(rs["regular_price"]["correct"], rs["regular_price"]["total_with_gt"])
        lines.append(f"| {retailer.capitalize()} | {nr} | {oa} | {qa} | {pa} | {rpa} |")
    lines.append("")

    # Per-page breakdown
    lines.append("## Accuracy by Page")
    lines.append("")
    lines.append("| Page | GT | Ext | Names | Origins | Quantities | Sale Prices | Regular Prices |")
    lines.append("|------|-----|-----|-------|---------|------------|-------------|----------------|")

    for p in page_stats:
        name_pct = pct(p["name_matches"], p["gt_count"])
        o_c, o_t = p["origin"]
        q_c, q_t = p["quantity"]
        pr_c, pr_t = p["price"]
        rp_c, rp_t = p["regular_price"]

        lines.append(
            f"| {p['file']} | {p['gt_count']} | {p['ext_count']} | "
            f"{p['name_matches']}/{p['gt_count']} ({name_pct}) | "
            f"{o_c}/{o_t} ({pct(o_c, o_t)}) | "
            f"{q_c}/{q_t} ({pct(q_c, q_t)}) | "
            f"{pr_c}/{pr_t} ({pct(pr_c, pr_t)}) | "
            f"{rp_c}/{rp_t} ({pct(rp_c, rp_t)}) |"
        )
    lines.append("")

    # Detailed errors
    lines.append("## Detailed Errors by Page")
    lines.append("")

    for p in page_stats:
        if p["errors"]:
            lines.append(f"### {p['file']}")
            lines.append("")
            lines.append(f"GT products: {p['gt_count']}, Extracted: {p['ext_count']}, Matched: {p['name_matches']}")
            lines.append("")
            lines.append("```")
            for err in p["errors"]:
                lines.append(err)
            lines.append("```")
            lines.append("")
        else:
            lines.append(f"### {p['file']}")
            lines.append("")
            lines.append("No errors detected.")
            lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    global_counts, page_stats, retailer_stats = run_comparison()
    report = generate_report(global_counts, page_stats, retailer_stats)

    output_path = os.path.join(BASE, "ACCURACY_REPORT.md")
    with open(output_path, "w") as f:
        f.write(report)

    print(f"Report written to {output_path}")
    print()
    print("=== SUMMARY ===")
    gc = global_counts
    print(f"Name Recall:     {pct(gc['names']['matched'], gc['names']['gt_total'])}")
    print(f"Name Precision:  {pct(gc['names']['matched'], gc['names']['ext_total'])}")
    print(f"Origins:         {pct(gc['origin']['correct'], gc['origin']['total_with_gt'])}")
    print(f"Quantities:      {pct(gc['quantity']['correct'], gc['quantity']['total_matched'])}")
    print(f"Sale Prices:     {pct(gc['price']['correct'], gc['price']['total_with_gt'])}")
    print(f"Regular Prices:  {pct(gc['regular_price']['correct'], gc['regular_price']['total_with_gt'])}")
