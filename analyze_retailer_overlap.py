#!/usr/bin/env python3
"""
Analyze retailer overlap for comparable_names in normalized output files.

For each unique comparable_name, counts how many distinct retailers carry it,
and prints summary statistics plus examples at various overlap levels.
"""

import json
import os
import random
from collections import defaultdict

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "normalized_output")

def load_all_products():
    """Load all products from all *_normalized.json files."""
    products = []
    for fname in sorted(os.listdir(DATA_DIR)):
        if not fname.endswith("_normalized.json"):
            continue
        fpath = os.path.join(DATA_DIR, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)
        for p in data.get("products", []):
            products.append(p)
    return products


def build_comparable_name_index(products):
    """
    Build a mapping: comparable_name -> {retailer: set of original names}.
    """
    index = defaultdict(lambda: defaultdict(set))
    for p in products:
        cname = p.get("comparable_name", "")
        if not cname or cname.strip() == "":
            continue
        retailer = p.get("retailer", "unknown")
        original_name = p.get("name", "")
        index[cname][retailer].add(original_name)
    return index


def print_summary(index):
    """Print summary table of retailer coverage."""
    total = len(index)
    counts = defaultdict(int)  # num_retailers -> count of comparable_names
    for cname, retailers in index.items():
        n = len(retailers)
        counts[n] += 1

    print("=" * 70)
    print("  RETAILER OVERLAP ANALYSIS - SUMMARY")
    print("=" * 70)
    print(f"\n  Total unique comparable_names: {total}\n")

    print(f"  {'Retailer count':<20} {'# products':<12} {'% of total':<12}")
    print(f"  {'-'*20} {'-'*12} {'-'*12}")
    for n in sorted(counts.keys()):
        pct = 100.0 * counts[n] / total
        label = f"{n} retailer{'s' if n > 1 else ' '}"
        print(f"  {label:<20} {counts[n]:<12} {pct:>6.1f}%")

    print()
    # Cumulative: N+ retailers
    print(f"  {'Threshold':<20} {'# products':<12} {'% of total':<12}")
    print(f"  {'-'*20} {'-'*12} {'-'*12}")
    for threshold in [1, 2, 3, 4, 5, 6]:
        cum = sum(c for n, c in counts.items() if n >= threshold)
        pct = 100.0 * cum / total
        label = f"{threshold}+ retailers"
        print(f"  {label:<20} {cum:<12} {pct:>6.1f}%")

    print()


def print_singleton_examples(index, n_examples=50):
    """
    Print n_examples singleton examples grouped by retailer.
    Picks diverse examples by sampling across categories when possible.
    """
    # Collect singletons grouped by retailer
    by_retailer = defaultdict(list)
    for cname, retailers in index.items():
        if len(retailers) == 1:
            retailer = list(retailers.keys())[0]
            names = list(retailers[retailer])
            by_retailer[retailer].append((cname, names[0]))

    print("=" * 70)
    print(f"  SINGLETON EXAMPLES (1 retailer only) - {n_examples} random samples")
    print("=" * 70)

    # Distribute examples roughly evenly across retailers
    sorted_retailers = sorted(by_retailer.keys())
    n_retailers = len(sorted_retailers)
    per_retailer = max(1, n_examples // n_retailers)
    remainder = n_examples - per_retailer * n_retailers

    random.seed(42)
    all_examples = []
    for i, retailer in enumerate(sorted_retailers):
        pool = by_retailer[retailer]
        quota = per_retailer + (1 if i < remainder else 0)
        quota = min(quota, len(pool))
        sampled = random.sample(pool, quota)
        for cname, orig in sampled:
            all_examples.append((retailer, cname, orig))

    # Sort by retailer then comparable_name
    all_examples.sort(key=lambda x: (x[0], x[1]))

    max_cname = max(len(e[1]) for e in all_examples) if all_examples else 30
    max_cname = min(max_cname, 45)
    max_orig = max(len(e[2]) for e in all_examples) if all_examples else 30
    max_orig = min(max_orig, 55)

    current_retailer = None
    print()
    for retailer, cname, orig in all_examples:
        if retailer != current_retailer:
            current_retailer = retailer
            print(f"\n  --- {retailer.upper()} ---")
            print(f"  {'comparable_name':<{max_cname}}  {'original name':<{max_orig}}")
            print(f"  {'-'*max_cname}  {'-'*max_orig}")
        cname_display = cname[:max_cname]
        orig_display = orig[:max_orig]
        print(f"  {cname_display:<{max_cname}}  {orig_display:<{max_orig}}")
    print()


def print_two_retailer_examples(index, n_examples=20):
    """Print examples of products at exactly 2 retailers."""
    two_retailer = []
    for cname, retailers in index.items():
        if len(retailers) == 2:
            r_list = sorted(retailers.keys())
            names_a = list(retailers[r_list[0]])
            names_b = list(retailers[r_list[1]])
            two_retailer.append((cname, r_list[0], names_a[0], r_list[1], names_b[0]))

    random.seed(123)
    if len(two_retailer) > n_examples:
        sampled = random.sample(two_retailer, n_examples)
    else:
        sampled = two_retailer

    sampled.sort(key=lambda x: x[0])

    print("=" * 70)
    print(f"  PRODUCTS AT EXACTLY 2 RETAILERS - {len(sampled)} examples")
    print("=" * 70)
    print()

    for i, (cname, r1, n1, r2, n2) in enumerate(sampled, 1):
        print(f"  {i:>2}. comparable_name: {cname}")
        print(f"      {r1:<10} -> {n1}")
        print(f"      {r2:<10} -> {n2}")
        print()


def print_all_six_examples(index, n_examples=20):
    """Print examples of products at all 6 retailers."""
    all_six = []
    for cname, retailers in index.items():
        if len(retailers) == 6:
            entry = {"cname": cname}
            for r in sorted(retailers.keys()):
                entry[r] = list(retailers[r])[0]
            all_six.append(entry)

    random.seed(456)
    if len(all_six) > n_examples:
        sampled = random.sample(all_six, n_examples)
    else:
        sampled = all_six

    sampled.sort(key=lambda x: x["cname"])

    retailer_order = sorted(set(r for entry in sampled for r in entry if r != "cname"))

    print("=" * 70)
    print(f"  PRODUCTS AT ALL 6 RETAILERS - {len(sampled)} examples")
    print("=" * 70)
    print()

    for i, entry in enumerate(sampled, 1):
        print(f"  {i:>2}. comparable_name: {entry['cname']}")
        for r in retailer_order:
            if r in entry:
                print(f"      {r:<10} -> {entry[r]}")
        print()


def main():
    print("\nLoading normalized output files...\n")
    products = load_all_products()
    print(f"  Loaded {len(products)} products from {DATA_DIR}\n")

    index = build_comparable_name_index(products)
    print(f"  Found {len(index)} unique comparable_names\n")

    print_summary(index)
    print_singleton_examples(index, n_examples=50)
    print_two_retailer_examples(index, n_examples=20)
    print_all_six_examples(index, n_examples=20)


if __name__ == "__main__":
    main()
