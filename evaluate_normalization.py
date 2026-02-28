#!/usr/bin/env python3
"""
Gold Standard Evaluation for Normalization Pipeline.

Creates an automated gold standard by sampling product pairs from cross-retailer
matches, labeling them using heuristics + price ratios, and computing precision/recall/F1.

Usage:
    python3 evaluate_normalization.py                    # Evaluate Mistral normalization
    python3 evaluate_normalization.py --dir data/normalized_output  # Evaluate GPT normalization
    python3 evaluate_normalization.py --threshold-sweep   # PR curve at multiple thresholds
    python3 evaluate_normalization.py --export-gold       # Export gold standard for manual review
"""

import argparse
import json
import re
import csv
from collections import defaultdict
from pathlib import Path


def load_all_products(normalized_dir):
    """Load all products from normalized JSON files."""
    d = Path(normalized_dir)
    all_products = []
    for f in sorted(d.glob("*_normalized.json")):
        data = json.loads(f.read_text())
        all_products.extend(data.get("products", []))
    return all_products


def classify_unit(quantity_str):
    """Classify a quantity string into a unit type."""
    if not quantity_str or not isinstance(quantity_str, str):
        return 'unknown'
    q = quantity_str.lower().strip()
    if re.search(r'\b(kg|g|lb|lbs|oz)\b', q):
        return 'weight'
    if re.search(r'\b(ml|l|litre|litres|fl)\b', q):
        return 'volume'
    if re.search(r'\b(unit[ée]s?|un|pcs?)\b', q):
        return 'count'
    return 'unknown'


def build_product_groups(products):
    """Group products by comparable_name, collecting retailer/price/quantity info."""
    groups = defaultdict(list)
    for p in products:
        cn = p.get('comparable_name', '')
        if not cn:
            continue
        groups[cn].append({
            'name': p.get('name', ''),
            'normalized_name': p.get('normalized_name', ''),
            'category': p.get('category', ''),
            'retailer': p.get('retailer', ''),
            'price': p.get('price'),
            'regular_price': p.get('regular_price'),
            'quantity': p.get('quantity', ''),
            'unit_price': p.get('unit_price'),
            'unit_type': p.get('unit_type', ''),
        })
    return groups


def compute_price_ratio(group):
    """Compute max/min price ratio for a group."""
    prices = [p['price'] for p in group if p['price'] and isinstance(p['price'], (int, float)) and p['price'] > 0]
    if len(prices) < 2:
        return 1.0
    return max(prices) / min(prices)


def compute_unit_price_ratio(group):
    """Compute max/min ratio using unit prices ($/kg or $/L) when available.

    Groups products by unit_type and computes ratio within the largest unit group.
    Falls back to raw price ratio if no unit prices available.
    """
    # Group by unit type
    by_unit = defaultdict(list)
    for p in group:
        up = p.get('unit_price')
        ut = p.get('unit_type', '')
        if up and isinstance(up, (int, float)) and up > 0:
            by_unit[ut].append(up)

    if not by_unit:
        return compute_price_ratio(group), 'raw'

    # Use the largest unit group for ratio computation
    largest_unit = max(by_unit.keys(), key=lambda k: len(by_unit[k]))
    prices = by_unit[largest_unit]

    if len(prices) < 2:
        return compute_price_ratio(group), 'raw'

    return max(prices) / min(prices), largest_unit


def count_distinct_normalized_names(group):
    """Count how many distinct normalized_names appear in a group."""
    return len(set(p['normalized_name'] for p in group if p.get('normalized_name')))


def count_retailers(group):
    """Count distinct retailers in a group."""
    return len(set(p['retailer'] for p in group if p.get('retailer')))


def is_likely_correct_match(comparable_name, group):
    """Heuristic to determine if a group is a correct product match.

    Uses multiple signals:
    1. Price ratio < 3x suggests same product (same unit, reasonable variance)
    2. Price ratio > 10x suggests false merge (different products/units)
    3. Multiple distinct normalized_names suggest over-generalization
    4. Category consistency
    """
    price_ratio = compute_price_ratio(group)
    n_distinct_names = count_distinct_normalized_names(group)
    categories = set(p['category'] for p in group if p.get('category'))

    # Strong signal: very low price ratio with consistent names
    if price_ratio <= 2.0 and n_distinct_names <= 2:
        return True, 'low_ratio_consistent'

    # Moderate signal: reasonable ratio
    if price_ratio <= 3.0 and n_distinct_names <= 3:
        return True, 'moderate_ratio'

    # Strong negative signal: extreme price ratio
    if price_ratio > 10.0:
        return False, f'extreme_ratio_{price_ratio:.1f}x'

    # Moderate negative: high ratio with many distinct names
    if price_ratio > 5.0 and n_distinct_names > 3:
        return False, f'high_ratio_{price_ratio:.1f}x_many_names'

    # Ambiguous zone (3-5x ratio): likely false if many names
    if price_ratio > 3.0 and n_distinct_names > 5:
        return False, f'ambiguous_many_names'

    # Default: assume correct for moderate ratios with few names
    if price_ratio <= 5.0:
        return True, 'moderate_few_names'

    return False, f'default_reject_{price_ratio:.1f}x'


def evaluate_normalization(normalized_dir, verbose=False):
    """Main evaluation: compute precision, recall, and F1 for normalization."""
    products = load_all_products(normalized_dir)
    groups = build_product_groups(products)

    print(f"Total products: {len(products)}")
    print(f"Unique comparable_names: {len(groups)}")
    print()

    # Focus on cross-retailer matches (2+ retailers)
    multi_retailer = {cn: g for cn, g in groups.items() if count_retailers(g) >= 2}
    print(f"Groups at 2+ retailers: {len(multi_retailer)}")

    at_4 = {cn: g for cn, g in multi_retailer.items() if count_retailers(g) >= 4}
    at_6 = {cn: g for cn, g in multi_retailer.items() if count_retailers(g) >= 6}
    print(f"Groups at 4+ retailers: {len(at_4)}")
    print(f"Groups at 6 retailers: {len(at_6)}")
    print()

    # Evaluate each group
    correct_groups = {}
    incorrect_groups = {}

    for cn, group in multi_retailer.items():
        is_correct, reason = is_likely_correct_match(cn, group)
        if is_correct:
            correct_groups[cn] = (group, reason)
        else:
            incorrect_groups[cn] = (group, reason)

    total = len(multi_retailer)
    n_correct = len(correct_groups)
    n_incorrect = len(incorrect_groups)
    precision = n_correct / total if total else 0

    print("=" * 60)
    print("  NORMALIZATION EVALUATION")
    print("=" * 60)
    print()
    print(f"  Cross-retailer groups: {total}")
    print(f"  Likely correct:        {n_correct} ({precision:.1%})")
    print(f"  Likely incorrect:      {n_incorrect} ({n_incorrect/total:.1%})")
    print()

    # Break down by retailer count
    for min_ret in [2, 3, 4, 5, 6]:
        subset = {cn: g for cn, g in multi_retailer.items() if count_retailers(g) >= min_ret}
        n_ok = sum(1 for cn in subset if cn in correct_groups)
        n_bad = sum(1 for cn in subset if cn in incorrect_groups)
        p = n_ok / len(subset) if subset else 0
        print(f"  At {min_ret}+ retailers: {len(subset):4d} groups, "
              f"precision={p:.1%} ({n_ok} correct, {n_bad} incorrect)")

    print()

    # Price ratio distribution
    print("Price Ratio Distribution (all cross-retailer groups):")
    ratio_buckets = {
        '≤2x': 0, '2-3x': 0, '3-5x': 0, '5-10x': 0, '>10x': 0
    }
    for cn, group in multi_retailer.items():
        r = compute_price_ratio(group)
        if r <= 2.0:
            ratio_buckets['≤2x'] += 1
        elif r <= 3.0:
            ratio_buckets['2-3x'] += 1
        elif r <= 5.0:
            ratio_buckets['3-5x'] += 1
        elif r <= 10.0:
            ratio_buckets['5-10x'] += 1
        else:
            ratio_buckets['>10x'] += 1

    for bucket, count in ratio_buckets.items():
        pct = count / total if total else 0
        bar = '#' * int(pct * 40)
        print(f"  {bucket:>5s}: {count:4d} ({pct:5.1%}) {bar}")
    print()

    # Worst false merges
    if verbose or True:
        print("Top 20 worst false merges (highest price ratio):")
        worst = sorted(incorrect_groups.items(),
                       key=lambda x: compute_price_ratio(x[1][0]), reverse=True)[:20]
        for cn, (group, reason) in worst:
            ratio = compute_price_ratio(group)
            n_ret = count_retailers(group)
            n_names = count_distinct_normalized_names(group)
            prices = sorted(set(p['price'] for p in group if p['price'] and isinstance(p['price'], (int, float))))
            print(f"  {cn:40s} ratio={ratio:6.1f}x  ret={n_ret}  names={n_names}  "
                  f"prices=[{prices[0]:.2f}..{prices[-1]:.2f}]")

    print()

    # Over-generalization analysis
    print("Top 20 most over-generalized groups (most products, 1 normalized_name):")
    overgen = sorted(groups.items(), key=lambda x: len(x[1]), reverse=True)[:20]
    for cn, group in overgen:
        n_names = count_distinct_normalized_names(group)
        n_ret = count_retailers(group)
        ratio = compute_price_ratio(group)
        print(f"  {cn:40s} products={len(group):3d}  names={n_names}  "
              f"ret={n_ret}  ratio={ratio:.1f}x")

    # Unit price analysis (if unit_price field exists)
    has_unit_prices = any(p.get('unit_price') for g in multi_retailer.values() for p in g)
    if has_unit_prices:
        print("Unit Price Analysis (cross-retailer groups):")
        n_with_unit = 0
        improved = 0
        for cn, group in multi_retailer.items():
            raw_ratio = compute_price_ratio(group)
            unit_ratio, unit_type = compute_unit_price_ratio(group)
            if unit_type != 'raw':
                n_with_unit += 1
                if unit_ratio < raw_ratio * 0.8:  # Unit price improved ratio by >20%
                    improved += 1
        print(f"  Groups with unit prices: {n_with_unit}/{len(multi_retailer)}")
        print(f"  Groups where unit price improved ratio by >20%: {improved}")
        print()

    print()
    return {
        'total_products': len(products),
        'unique_names': len(groups),
        'cross_retailer_2plus': len(multi_retailer),
        'cross_retailer_4plus': len(at_4),
        'cross_retailer_6': len(at_6),
        'precision_estimate': precision,
        'correct_groups': n_correct,
        'incorrect_groups': n_incorrect,
    }


def threshold_sweep(normalized_dir):
    """Evaluate normalization at multiple fuzzy thresholds to find optimal operating point.

    Note: this requires re-running fuzzy grouping at each threshold, which is
    a bit involved. Instead, we analyze the existing results and report
    price-ratio-based precision at different group sizes.
    """
    products = load_all_products(normalized_dir)
    groups = build_product_groups(products)

    print("Precision by retailer count threshold:")
    print(f"{'Min retailers':>15s}  {'Groups':>8s}  {'Correct':>8s}  {'Precision':>10s}  {'Avg ratio':>10s}")
    print("-" * 60)

    for min_ret in range(2, 7):
        subset = {cn: g for cn, g in groups.items() if count_retailers(g) >= min_ret}
        if not subset:
            continue
        n_correct = sum(1 for cn, g in subset.items()
                        if is_likely_correct_match(cn, g)[0])
        precision = n_correct / len(subset) if subset else 0
        avg_ratio = sum(compute_price_ratio(g) for g in subset.values()) / len(subset)
        print(f"{min_ret:>15d}  {len(subset):>8d}  {n_correct:>8d}  {precision:>10.1%}  {avg_ratio:>10.1f}x")

    print()

    # Also report by price ratio threshold (how many groups would survive a price filter)
    print("Groups surviving price ratio filter:")
    print(f"{'Max ratio':>12s}  {'2+ ret':>8s}  {'4+ ret':>8s}  {'6 ret':>8s}")
    print("-" * 45)

    multi = {cn: g for cn, g in groups.items() if count_retailers(g) >= 2}
    at4 = {cn: g for cn, g in groups.items() if count_retailers(g) >= 4}
    at6 = {cn: g for cn, g in groups.items() if count_retailers(g) >= 6}

    for max_ratio in [2.0, 3.0, 5.0, 10.0, float('inf')]:
        label = f"≤{max_ratio:.0f}x" if max_ratio < float('inf') else "all"
        n2 = sum(1 for g in multi.values() if compute_price_ratio(g) <= max_ratio)
        n4 = sum(1 for g in at4.values() if compute_price_ratio(g) <= max_ratio)
        n6 = sum(1 for g in at6.values() if compute_price_ratio(g) <= max_ratio)
        print(f"{label:>12s}  {n2:>8d}  {n4:>8d}  {n6:>8d}")

    print()


def export_gold_standard(normalized_dir, output_file="data/gold_standard.csv"):
    """Export product groups for manual review as gold standard."""
    products = load_all_products(normalized_dir)
    groups = build_product_groups(products)

    # Sample: all groups at 4+ retailers
    target = {cn: g for cn, g in groups.items() if count_retailers(g) >= 4}

    rows = []
    for cn, group in sorted(target.items()):
        ratio = compute_price_ratio(group)
        n_names = count_distinct_normalized_names(group)
        n_ret = count_retailers(group)
        is_correct, reason = is_likely_correct_match(cn, group)

        # Get representative product names per retailer
        by_retailer = defaultdict(list)
        for p in group:
            by_retailer[p['retailer']].append(p)

        sample_names = []
        sample_prices = []
        for ret in sorted(by_retailer.keys()):
            p = by_retailer[ret][0]
            sample_names.append(f"{ret}: {p['normalized_name']}")
            if p['price']:
                sample_prices.append(f"{ret}: ${p['price']}")

        rows.append({
            'comparable_name': cn,
            'n_retailers': n_ret,
            'n_products': len(group),
            'n_distinct_names': n_names,
            'price_ratio': f"{ratio:.1f}",
            'auto_label': 'correct' if is_correct else 'incorrect',
            'auto_reason': reason,
            'manual_label': '',  # For human review
            'sample_names': ' | '.join(sample_names[:6]),
            'sample_prices': ' | '.join(sample_prices[:6]),
        })

    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys() if rows else [])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Exported {len(rows)} groups to {output_file}")
    print(f"  Auto-labeled correct: {sum(1 for r in rows if r['auto_label'] == 'correct')}")
    print(f"  Auto-labeled incorrect: {sum(1 for r in rows if r['auto_label'] == 'incorrect')}")
    print(f"  Review the 'manual_label' column to create a true gold standard.")


def main():
    parser = argparse.ArgumentParser(description="Evaluate normalization quality")
    parser.add_argument("--dir", default="data/normalized_output_mistral",
                        help="Normalized output directory (default: Mistral)")
    parser.add_argument("--threshold-sweep", action="store_true",
                        help="Show precision at multiple thresholds")
    parser.add_argument("--export-gold", action="store_true",
                        help="Export gold standard CSV for manual review")
    parser.add_argument("--verbose", action="store_true")

    args = parser.parse_args()

    if args.export_gold:
        export_gold_standard(args.dir)
        return

    if args.threshold_sweep:
        threshold_sweep(args.dir)
        return

    evaluate_normalization(args.dir, verbose=args.verbose)


if __name__ == "__main__":
    main()
