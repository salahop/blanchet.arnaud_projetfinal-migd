#!/usr/bin/env python3
"""Compare baseline vs improved extraction for a single page using proper benchmark relaxation rules.

Reuses all normalization/comparison functions from benchmark_accuracy_train_data.py.
"""

import json
import os
import sys

# Reuse benchmark comparison functions
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from benchmark_accuracy_train_data import (
    match_products, compare_price, compare_origin, compare_quantity,
    is_fresh_fruit_or_vegetable, normalize_quantity, normalize_name
)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def compare_single_page(gt_path, ext_path, label=""):
    with open(gt_path) as f:
        gt_products = json.load(f)["products"]
    with open(ext_path) as f:
        ext_products = json.load(f)["products"]

    matches, unmatched_ext = match_products(gt_products, ext_products)

    stats = {
        "names": {"matched": 0, "gt_total": len(gt_products), "ext_total": len(ext_products)},
        "origin": {"correct": 0, "gt_with": 0, "ext_with": 0, "fp": 0},
        "quantity": {"correct": 0, "gt_with": 0, "ext_with": 0},
        "price": {"correct": 0, "gt_with": 0, "ext_with": 0},
        "regular_price": {"correct": 0, "gt_with": 0, "ext_with": 0},
    }
    errors = []

    for gt, ext in matches:
        if ext is None:
            errors.append(f"  MISSING: '{gt['name']}'")
            if gt.get("origin") and is_fresh_fruit_or_vegetable(gt["name"]):
                stats["origin"]["gt_with"] += 1
            for attr in ("quantity", "price", "regular_price"):
                if gt.get(attr) is not None:
                    stats[attr]["gt_with"] += 1
            continue

        stats["names"]["matched"] += 1
        is_produce = is_fresh_fruit_or_vegetable(gt["name"])

        # Origin
        gt_o = gt.get("origin")
        ext_o = ext.get("origin")
        if gt_o and is_produce:
            stats["origin"]["gt_with"] += 1
        if ext_o and is_produce:
            stats["origin"]["ext_with"] += 1
        if gt_o and is_produce:
            if compare_origin(gt_o, ext_o):
                stats["origin"]["correct"] += 1
            else:
                errors.append(f"  ORIGIN: '{gt['name'][:35]}' GT={gt_o} EXT={ext_o}")
        elif not gt_o and ext_o:
            stats["origin"]["fp"] += 1

        # Quantity, Price, Regular Price
        for attr, cmp_fn, lbl in [
            ("quantity", compare_quantity, "QTY"),
            ("price", compare_price, "PRICE"),
            ("regular_price", compare_price, "REG_PRICE"),
        ]:
            gt_v = gt.get(attr)
            ext_v = ext.get(attr)
            if gt_v is not None:
                stats[attr]["gt_with"] += 1
            if ext_v is not None:
                stats[attr]["ext_with"] += 1
            if gt_v is not None:
                if cmp_fn(gt_v, ext_v):
                    stats[attr]["correct"] += 1
                else:
                    errors.append(f"  {lbl}: '{gt['name'][:35]}' GT={gt_v} EXT={ext_v}")

    for ext in unmatched_ext:
        errors.append(f"  EXTRA: '{ext['name']}'")
        if ext.get("origin") and is_fresh_fruit_or_vegetable(ext.get("name", "")):
            stats["origin"]["ext_with"] += 1
        for attr in ("quantity", "price", "regular_price"):
            if ext.get(attr) is not None:
                stats[attr]["ext_with"] += 1

    return stats, errors


def print_stats(stats, label):
    def pct(n, d):
        return f"{n/d*100:.1f}%" if d > 0 else "N/A"

    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"{'='*60}")
    print(f"  Names: {stats['names']['matched']}/{stats['names']['gt_total']} recall={pct(stats['names']['matched'], stats['names']['gt_total'])}")
    print(f"  Origins: {stats['origin']['correct']}/{stats['origin']['gt_with']} recall={pct(stats['origin']['correct'], stats['origin']['gt_with'])} (FP={stats['origin']['fp']})")
    print(f"  Quantities: {stats['quantity']['correct']}/{stats['quantity']['gt_with']} recall={pct(stats['quantity']['correct'], stats['quantity']['gt_with'])}")
    print(f"  Sale Prices: {stats['price']['correct']}/{stats['price']['gt_with']} recall={pct(stats['price']['correct'], stats['price']['gt_with'])}")
    print(f"  Regular Prices: {stats['regular_price']['correct']}/{stats['regular_price']['gt_with']} recall={pct(stats['regular_price']['correct'], stats['regular_price']['gt_with'])}")


if __name__ == "__main__":
    gt_path = os.path.join(BASE, "data/train_and_test_data/train/ground_truth/adonis_20260212_page3_gt.json")
    baseline_path = os.path.join(BASE, "data/train_and_test_data/train/results/adonis_20260212_page3.json")
    improved_path = os.path.join(BASE, "data/train_and_test_data/train/results_improved/adonis_20260212_page3.json")

    if not os.path.exists(improved_path):
        print(f"ERROR: Improved results not found at {improved_path}")
        sys.exit(1)

    # Baseline
    base_stats, base_errors = compare_single_page(gt_path, baseline_path, "Baseline (GPT-5.2)")
    print_stats(base_stats, "BASELINE (GPT-5.2, 300 DPI)")
    if base_errors:
        print("\n  Errors:")
        for e in base_errors:
            print(f"    {e}")

    # Improved
    imp_stats, imp_errors = compare_single_page(gt_path, improved_path, "Improved (500 DPI + all fixes)")
    print_stats(imp_stats, "IMPROVED (500 DPI + half-width + badge math + all fixes)")
    if imp_errors:
        print("\n  Errors:")
        for e in imp_errors:
            print(f"    {e}")

    # Side-by-side delta
    print(f"\n{'='*60}")
    print(f"  DELTA (improved - baseline)")
    print(f"{'='*60}")
    for attr, label in [("names", "Names"), ("origin", "Origins"), ("quantity", "Quantities"),
                        ("price", "Sale Prices"), ("regular_price", "Regular Prices")]:
        key = "matched" if attr == "names" else "correct"
        denom = "gt_total" if attr == "names" else "gt_with"
        b = base_stats[attr][key] / base_stats[attr][denom] * 100 if base_stats[attr][denom] > 0 else 0
        i = imp_stats[attr][key] / imp_stats[attr][denom] * 100 if imp_stats[attr][denom] > 0 else 0
        d = i - b
        sign = "+" if d > 0 else ""
        print(f"  {label:<20} {b:>6.1f}% → {i:>6.1f}% ({sign}{d:.1f}pp)")
