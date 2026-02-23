#!/usr/bin/env python3
"""
Analyze normalized output files to produce a detailed comparison report.
Compares current normalized data against old baseline stats.
"""

import json
import os
from collections import defaultdict, Counter

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "normalized_output")

# Old baseline stats for comparison
OLD_UNIQUE_COMPARABLE = 4289
OLD_AT_4PLUS = 415
OLD_AT_6 = 124

def load_all_normalized():
    """Load all *_normalized.json files and return list of products."""
    all_products = []
    for fname in sorted(os.listdir(DATA_DIR)):
        if not fname.endswith("_normalized.json"):
            continue
        fpath = os.path.join(DATA_DIR, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)
        products = data.get("products", [])
        all_products.extend(products)
    return all_products


def analyze(products):
    # --- Per retailer stats ---
    products_per_retailer = Counter()
    comparable_per_retailer = defaultdict(set)  # retailer -> set of comparable_names
    
    # --- Per comparable_name stats ---
    name_to_retailers = defaultdict(set)       # comparable_name -> set of retailers
    name_to_count = Counter()                   # comparable_name -> total product count
    name_retailer_count = defaultdict(Counter)  # comparable_name -> {retailer: count}

    for p in products:
        retailer = p.get("retailer", "unknown")
        cname = p.get("comparable_name")
        if not cname:
            continue
        products_per_retailer[retailer] += 1
        comparable_per_retailer[retailer].add(cname)
        name_to_retailers[cname].add(retailer)
        name_to_count[cname] += 1
        name_retailer_count[cname][retailer] += 1

    retailers = sorted(products_per_retailer.keys())
    all_comparable = set(name_to_retailers.keys())

    # --- Distribution: how many names appear at exactly N retailers ---
    retailer_count_dist = Counter()
    for cname, rets in name_to_retailers.items():
        retailer_count_dist[len(rets)] += 1

    # --- Per retailer: singletons vs 4+ ---
    retailer_singletons = {}
    retailer_4plus = {}
    for r in retailers:
        singles = 0
        fourplus = 0
        for cname in comparable_per_retailer[r]:
            n = len(name_to_retailers[cname])
            if n == 1:
                singles += 1
            if n >= 4:
                fourplus += 1
        retailer_singletons[r] = singles
        retailer_4plus[r] = fourplus

    # ================================================================
    # PRINT REPORT
    # ================================================================
    print("=" * 90)
    print("  NORMALIZED OUTPUT ANALYSIS REPORT")
    print("=" * 90)
    
    # --- Section 1: Overall stats ---
    print("\n" + "-" * 90)
    print("  1. OVERALL STATISTICS")
    print("-" * 90)
    total_products = sum(products_per_retailer.values())
    total_unique = len(all_comparable)
    at_4plus = sum(1 for cname in all_comparable if len(name_to_retailers[cname]) >= 4)
    at_6 = sum(1 for cname in all_comparable if len(name_to_retailers[cname]) == 6)
    
    print(f"\n  Total products (all retailers, all weeks): {total_products:,}")
    print(f"  Total unique comparable_names:              {total_unique:,}")
    print(f"  Names at 4+ retailers:                      {at_4plus}")
    print(f"  Names at all 6 retailers:                   {at_6}")
    print(f"  Number of retailers:                        {len(retailers)}")
    print(f"  Number of flyers loaded:                    {len([f for f in os.listdir(DATA_DIR) if f.endswith('_normalized.json')])}")

    # --- Section 2: Comparison with OLD baseline ---
    print("\n" + "-" * 90)
    print("  2. COMPARISON WITH OLD BASELINE")
    print("-" * 90)
    
    def delta_str(new, old):
        diff = new - old
        sign = "+" if diff > 0 else ""
        pct = (diff / old * 100) if old else 0
        return f"{sign}{diff} ({sign}{pct:.1f}%)"

    print(f"\n  {'Metric':<40} {'OLD':>10} {'NEW':>10} {'Delta':>18}")
    print(f"  {'-'*40} {'-'*10} {'-'*10} {'-'*18}")
    print(f"  {'Unique comparable_names':<40} {OLD_UNIQUE_COMPARABLE:>10,} {total_unique:>10,} {delta_str(total_unique, OLD_UNIQUE_COMPARABLE):>18}")
    print(f"  {'Names at 4+ retailers':<40} {OLD_AT_4PLUS:>10} {at_4plus:>10} {delta_str(at_4plus, OLD_AT_4PLUS):>18}")
    print(f"  {'Names at all 6 retailers':<40} {OLD_AT_6:>10} {at_6:>10} {delta_str(at_6, OLD_AT_6):>18}")
    pct_4plus_old = OLD_AT_4PLUS / OLD_UNIQUE_COMPARABLE * 100
    pct_4plus_new = at_4plus / total_unique * 100 if total_unique else 0
    print(f"  {'% names at 4+ retailers':<40} {pct_4plus_old:>9.1f}% {pct_4plus_new:>9.1f}% {pct_4plus_new - pct_4plus_old:>+17.1f}pp")
    pct_6_old = OLD_AT_6 / OLD_UNIQUE_COMPARABLE * 100
    pct_6_new = at_6 / total_unique * 100 if total_unique else 0
    print(f"  {'% names at all 6 retailers':<40} {pct_6_old:>9.1f}% {pct_6_new:>9.1f}% {pct_6_new - pct_6_old:>+17.1f}pp")

    # --- Section 3: Per-retailer breakdown ---
    print("\n" + "-" * 90)
    print("  3. PER-RETAILER BREAKDOWN")
    print("-" * 90)
    
    print(f"\n  {'Retailer':<12} {'Products':>10} {'Unique Names':>14} {'Singletons':>12} {'At 4+ Ret.':>12} {'% Singleton':>13} {'% at 4+':>10}")
    print(f"  {'-'*12} {'-'*10} {'-'*14} {'-'*12} {'-'*12} {'-'*13} {'-'*10}")
    for r in retailers:
        n_prods = products_per_retailer[r]
        n_unique = len(comparable_per_retailer[r])
        n_sing = retailer_singletons[r]
        n_4p = retailer_4plus[r]
        pct_sing = n_sing / n_unique * 100 if n_unique else 0
        pct_4p = n_4p / n_unique * 100 if n_unique else 0
        print(f"  {r:<12} {n_prods:>10,} {n_unique:>14,} {n_sing:>12,} {n_4p:>12,} {pct_sing:>12.1f}% {pct_4p:>9.1f}%")
    
    # Totals row
    total_sing = sum(retailer_singletons.values())
    total_4p_ret = sum(retailer_4plus.values())
    total_uniq_ret = sum(len(v) for v in comparable_per_retailer.values())
    print(f"  {'TOTAL':<12} {total_products:>10,} {total_uniq_ret:>14,} {total_sing:>12,} {total_4p_ret:>12,}")

    # --- Section 4: Distribution of retailer coverage ---
    print("\n" + "-" * 90)
    print("  4. DISTRIBUTION: NUMBER OF RETAILERS PER comparable_name")
    print("-" * 90)
    
    print(f"\n  {'# Retailers':>13} {'# Names':>10} {'% of Total':>12} {'Cumulative %':>14}")
    print(f"  {'-'*13} {'-'*10} {'-'*12} {'-'*14}")
    cumul = 0
    for n_ret in range(1, 7):
        cnt = retailer_count_dist.get(n_ret, 0)
        pct = cnt / total_unique * 100 if total_unique else 0
        cumul += pct
        print(f"  {n_ret:>13} {cnt:>10,} {pct:>11.1f}% {cumul:>13.1f}%")
    print(f"  {'-'*13} {'-'*10}")
    print(f"  {'Total':>13} {total_unique:>10,}")

    # --- Section 5: Top 20 comparable_names at all 6 retailers ---
    print("\n" + "-" * 90)
    print("  5. TOP 20 comparable_names APPEARING AT ALL 6 RETAILERS (by total product count)")
    print("-" * 90)
    
    at_6_names = [(cname, name_to_count[cname]) for cname in all_comparable if len(name_to_retailers[cname]) == 6]
    at_6_names.sort(key=lambda x: -x[1])
    
    print(f"\n  {'#':>3} {'comparable_name':<40} {'Total':>7} ", end="")
    for r in retailers:
        print(f" {r[:6]:>7}", end="")
    print()
    print(f"  {'-'*3} {'-'*40} {'-'*7} ", end="")
    for _ in retailers:
        print(f" {'-'*7}", end="")
    print()
    
    for i, (cname, total) in enumerate(at_6_names[:20], 1):
        print(f"  {i:>3} {cname:<40} {total:>7} ", end="")
        for r in retailers:
            cnt = name_retailer_count[cname].get(r, 0)
            print(f" {cnt:>7}", end="")
        print()
    
    if len(at_6_names) > 20:
        print(f"\n  ... and {len(at_6_names) - 20} more names at all 6 retailers")

    # --- Section 6: Top 20 names at 4-5 retailers ---
    print("\n" + "-" * 90)
    print("  6. TOP 20 comparable_names AT 4-5 RETAILERS (by total product count)")
    print("-" * 90)
    
    at_45_names = [(cname, name_to_count[cname], len(name_to_retailers[cname])) 
                   for cname in all_comparable if 4 <= len(name_to_retailers[cname]) <= 5]
    at_45_names.sort(key=lambda x: (-x[2], -x[1]))  # sort by # retailers desc, then count desc
    
    print(f"\n  {'#':>3} {'comparable_name':<40} {'# Ret':>6} {'Total':>7} ", end="")
    for r in retailers:
        print(f" {r[:6]:>7}", end="")
    print()
    print(f"  {'-'*3} {'-'*40} {'-'*6} {'-'*7} ", end="")
    for _ in retailers:
        print(f" {'-'*7}", end="")
    print()
    
    for i, (cname, total, nret) in enumerate(at_45_names[:20], 1):
        print(f"  {i:>3} {cname:<40} {nret:>6} {total:>7} ", end="")
        for r in retailers:
            cnt = name_retailer_count[cname].get(r, 0)
            print(f" {cnt:>7}", end="")
        print()
    
    if len(at_45_names) > 20:
        print(f"\n  ... and {len(at_45_names) - 20} more names at 4-5 retailers")

    # --- Section 7: Singleton examples per retailer ---
    print("\n" + "-" * 90)
    print("  7. SAMPLE SINGLETONS PER RETAILER (names found at only 1 retailer)")
    print("-" * 90)
    
    for r in retailers:
        singletons = sorted([cname for cname in comparable_per_retailer[r] 
                            if len(name_to_retailers[cname]) == 1],
                           key=lambda x: -name_to_count[x])
        print(f"\n  {r.upper()} ({len(singletons)} singletons, showing top 10 by frequency):")
        for cname in singletons[:10]:
            print(f"    - {cname} (appears {name_to_count[cname]}x)")

    # --- Section 8: Category breakdown for 6-retailer names ---
    print("\n" + "-" * 90)
    print("  8. CATEGORY BREAKDOWN FOR NAMES AT ALL 6 RETAILERS")
    print("-" * 90)
    
    cat_counter = Counter()
    for p in products:
        cname = p.get("comparable_name")
        if cname and len(name_to_retailers.get(cname, set())) == 6:
            cat = p.get("category", "Unknown")
            cat_counter[cat] += 1
    
    print(f"\n  {'Category':<40} {'# Products':>12}")
    print(f"  {'-'*40} {'-'*12}")
    for cat, cnt in cat_counter.most_common():
        print(f"  {cat:<40} {cnt:>12,}")

    print("\n" + "=" * 90)
    print("  END OF REPORT")
    print("=" * 90)


if __name__ == "__main__":
    products = load_all_normalized()
    print(f"\nLoaded {len(products):,} products from normalized output files.\n")
    analyze(products)
