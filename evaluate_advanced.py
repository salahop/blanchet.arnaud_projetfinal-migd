#!/usr/bin/env python3
"""
Advanced Normalization Evaluation Suite.

Provides PhD-level evaluation tools:
1. Ablation study: toggle individual pipeline components on/off
2. Baseline comparisons: exact match, Jaccard, TF-IDF + cosine
3. Temporal analysis: price trends for top products across 10 weeks
4. Bootstrap confidence intervals on precision/recall
5. Formal metrics report with statistical rigor

Usage:
    python3 evaluate_advanced.py --ablation          # Ablation table
    python3 evaluate_advanced.py --baselines         # Baseline comparison
    python3 evaluate_advanced.py --temporal          # Temporal price trends
    python3 evaluate_advanced.py --bootstrap         # Bootstrap CIs
    python3 evaluate_advanced.py --all               # Run everything
"""

import argparse
import json
import math
import random
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from normalize_outputs import (
    make_comparable, build_fuzzy_groups, strip_accents,
    CONFUSABLE_BLACKLIST,
)
from normalize_mistral import (
    singularize_product_name, strip_brands_from_name,
    degeneralize_name, compute_unit_price,
    _apply_cross_category_merges,
)

NORMALIZED_DIR = Path("data/normalized_output_mistral")


# ========================================================================
# Data loading
# ========================================================================

def load_all_products():
    """Load all products from all normalized Mistral files."""
    all_products = []
    for f in sorted(NORMALIZED_DIR.glob("*_normalized.json")):
        if f.name.startswith("_"):
            continue
        data = json.loads(f.read_text())
        all_products.extend(data.get("products", []))
    return all_products


# ========================================================================
# Shared metrics
# ========================================================================

def compute_cross_retailer(products):
    """Compute cross-retailer matching statistics."""
    by_name = defaultdict(set)
    for p in products:
        cn = p.get("comparable_name", "")
        ret = p.get("retailer", "")
        if cn and ret:
            by_name[cn].add(ret)

    unique = len(by_name)
    at_2 = sum(1 for v in by_name.values() if len(v) >= 2)
    at_4 = sum(1 for v in by_name.values() if len(v) >= 4)
    at_6 = sum(1 for v in by_name.values() if len(v) >= 6)
    return {"unique": unique, "at_2": at_2, "at_4": at_4, "at_6": at_6}


def compute_price_ratio(group):
    """Compute max/min price ratio for a list of products."""
    prices = [p['price'] for p in group
              if p.get('price') and isinstance(p['price'], (int, float)) and p['price'] > 0]
    if len(prices) < 2:
        return 1.0
    return max(prices) / min(prices)


def compute_precision_by_ratio(products, max_ratio=3.0):
    """Fraction of cross-retailer groups with price ratio <= max_ratio."""
    by_name = defaultdict(list)
    for p in products:
        cn = p.get("comparable_name", "")
        ret = p.get("retailer", "")
        if cn and ret:
            by_name[cn].append(p)

    multi = {cn: g for cn, g in by_name.items()
             if len(set(p['retailer'] for p in g)) >= 2}
    if not multi:
        return 0.0, 0
    n_good = sum(1 for g in multi.values() if compute_price_ratio(g) <= max_ratio)
    return n_good / len(multi), len(multi)


def _fast_fuzzy_groups(products, blacklist_enabled=True):
    """Optimized fuzzy grouping with length pre-filter."""
    by_category = defaultdict(list)
    for p in products:
        cat = p.get('category', 'Autre')
        comp = p['comparable_name']
        by_category[cat].append(comp)

    canonical_map = {}
    bl = CONFUSABLE_BLACKLIST if blacklist_enabled else set()

    for cat, names in by_category.items():
        freq = Counter(names)
        unique_names = sorted(freq.keys(), key=lambda n: -freq[n])
        group_of = {}
        for name in unique_names:
            if name in group_of:
                continue
            group_of[name] = name
            ln = len(name)
            if ln == 0:
                continue
            min_len = int(0.818 * ln)
            max_len = int(ln / 0.818) + 1
            for other in unique_names:
                if other in group_of:
                    continue
                lo = len(other)
                if lo < min_len or lo > max_len:
                    continue
                if SequenceMatcher(None, name, other).ratio() >= 0.90:
                    if frozenset((name, other)) in bl:
                        continue
                    group_of[other] = name
        for name, canon in group_of.items():
            canonical_map[(cat, name)] = canon

    return canonical_map


def _apply_names(products, canonical_map):
    """Apply canonical map to products' comparable_name."""
    for p in products:
        cat = p.get('category', 'Autre')
        raw = p['comparable_name']
        p['comparable_name'] = canonical_map.get((cat, raw), raw)


# ========================================================================
# 1. ABLATION STUDY — efficient approach
# ========================================================================

def run_ablation(products_raw):
    """Run ablation study by toggling each component.

    Strategy: run the full pipeline once (expensive), then for each ablation
    re-compute only the name generation (cheap) + fuzzy grouping (expensive but
    optimized with length pre-filter).
    """
    print("=" * 80)
    print("  ABLATION STUDY")
    print("=" * 80)
    print()

    configs = [
        ("Full pipeline (current)", dict(brands=True, singular=True, degen=True, fuzzy=True, cross_cat=True, blacklist=True)),
        ("−Brand stripping",        dict(brands=False, singular=True, degen=True, fuzzy=True, cross_cat=True, blacklist=True)),
        ("−Singularization",        dict(brands=True, singular=False, degen=True, fuzzy=True, cross_cat=True, blacklist=True)),
        ("−De-generalization",      dict(brands=True, singular=True, degen=False, fuzzy=True, cross_cat=True, blacklist=True)),
        ("−Fuzzy grouping (exact)", dict(brands=True, singular=True, degen=True, fuzzy=False, cross_cat=False, blacklist=True)),
        ("−Cross-category merge",   dict(brands=True, singular=True, degen=True, fuzzy=True, cross_cat=False, blacklist=True)),
        ("−Confusable blacklist",   dict(brands=True, singular=True, degen=True, fuzzy=True, cross_cat=True, blacklist=False)),
        ("Bare minimum (no local)", dict(brands=False, singular=False, degen=False, fuzzy=False, cross_cat=False, blacklist=False)),
    ]

    results = []
    for i, (label, cfg) in enumerate(configs):
        t0 = time.time()
        print(f"  [{i+1}/{len(configs)}] {label}...", end=" ", flush=True)

        # Step 1: Generate comparable names (cheap)
        products = []
        for p in products_raw:
            p2 = dict(p)
            nn = p2.get('normalized_name', p2.get('name', ''))

            if cfg['brands']:
                nn = strip_brands_from_name(nn)
            if cfg['degen']:
                original = p2.get('_split_from', p2.get('name', ''))
                temp_comp = make_comparable(nn)
                nn = degeneralize_name(nn, original, temp_comp)
            if cfg['singular']:
                nn = singularize_product_name(nn)

            p2['comparable_name'] = make_comparable(nn)
            products.append(p2)

        # Step 2: Fuzzy grouping (expensive)
        if cfg['fuzzy']:
            canonical_map = _fast_fuzzy_groups(products, blacklist_enabled=cfg['blacklist'])
            if cfg['cross_cat']:
                _apply_cross_category_merges(canonical_map, products)
            _apply_names(products, canonical_map)

        stats = compute_cross_retailer(products)
        prec, n_groups = compute_precision_by_ratio(products, max_ratio=3.0)
        results.append((label, stats, prec, n_groups))
        elapsed = time.time() - t0
        print(f"done ({elapsed:.1f}s) — unique={stats['unique']}, 4+ret={stats['at_4']}")

    # Print table
    print()
    print(f"{'Configuration':<30s} {'Unique':>7s} {'2+ret':>7s} {'4+ret':>7s} {'6ret':>6s} {'Prec≤3x':>8s}")
    print("-" * 75)
    for label, stats, prec, _ in results:
        print(f"{label:<30s} {stats['unique']:>7d} {stats['at_2']:>7d} {stats['at_4']:>7d} "
              f"{stats['at_6']:>6d} {prec:>7.1%}")

    # Show deltas from full pipeline
    full = results[0]
    print()
    print("Delta from full pipeline:")
    print(f"{'Configuration':<30s} {'Δ Unique':>8s} {'Δ 4+ret':>8s} {'Δ 6ret':>7s} {'Δ Prec':>7s}")
    print("-" * 65)
    for label, stats, prec, _ in results[1:]:
        du = stats['unique'] - full[1]['unique']
        d4 = stats['at_4'] - full[1]['at_4']
        d6 = stats['at_6'] - full[1]['at_6']
        dp = prec - full[2]
        print(f"{label:<30s} {du:>+8d} {d4:>+8d} {d6:>+7d} {dp:>+6.1%}")

    print()
    return results


# ========================================================================
# 2. BASELINE COMPARISONS
# ========================================================================

def _char_ngrams(text, n=3):
    if len(text) < n:
        return {text}
    return {text[i:i+n] for i in range(len(text) - n + 1)}


def _jaccard_sim(a, b):
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _baseline_exact_match(products):
    """Exact match on lowercased, accent-stripped normalized_name."""
    result = []
    for p in products:
        p2 = dict(p)
        nn = p2.get('normalized_name', p2.get('name', ''))
        comp = strip_accents(nn.lower().strip())
        comp = re.sub(r'\s+', ' ', comp)
        p2['comparable_name'] = comp
        result.append(p2)
    return result


def _baseline_jaccard(products, threshold=0.5, n=3):
    """Jaccard similarity on character n-grams, within category."""
    result = []
    for p in products:
        p2 = dict(p)
        nn = p2.get('normalized_name', p2.get('name', ''))
        comp = strip_accents(nn.lower().strip())
        comp = re.sub(r'\s+', ' ', comp)
        p2['comparable_name'] = comp
        result.append(p2)

    by_category = defaultdict(list)
    for p2 in result:
        by_category[p2.get('category', 'Autre')].append(p2['comparable_name'])

    canonical_map = {}
    for cat, names in by_category.items():
        freq = Counter(names)
        unique_names = sorted(freq.keys(), key=lambda x: -freq[x])
        ngrams = {name: _char_ngrams(name, n) for name in unique_names}
        group_of = {}
        for name in unique_names:
            if name in group_of:
                continue
            group_of[name] = name
            for other in unique_names:
                if other in group_of:
                    continue
                if _jaccard_sim(ngrams[name], ngrams[other]) >= threshold:
                    group_of[other] = name
        for name, canon in group_of.items():
            canonical_map[(cat, name)] = canon

    for p2 in result:
        cat = p2.get('category', 'Autre')
        raw = p2['comparable_name']
        p2['comparable_name'] = canonical_map.get((cat, raw), raw)
    return result


def _baseline_tfidf(products, threshold=0.7):
    """TF-IDF word cosine similarity, within category."""
    result = []
    for p in products:
        p2 = dict(p)
        nn = p2.get('normalized_name', p2.get('name', ''))
        comp = strip_accents(nn.lower().strip())
        comp = re.sub(r'\s+', ' ', comp)
        p2['comparable_name'] = comp
        result.append(p2)

    all_names = list(set(p2['comparable_name'] for p2 in result))
    doc_freq = Counter()
    for name in all_names:
        for t in set(name.split()):
            doc_freq[t] += 1
    n_docs = len(all_names)
    idf = {t: math.log((n_docs + 1) / (df + 1)) + 1 for t, df in doc_freq.items()}

    def tfidf_vec(name):
        tf = Counter(name.split())
        return {t: c * idf.get(t, 1.0) for t, c in tf.items()}

    def cosine(v1, v2):
        common = set(v1) & set(v2)
        if not common:
            return 0.0
        dot = sum(v1[k] * v2[k] for k in common)
        n1 = math.sqrt(sum(v ** 2 for v in v1.values()))
        n2 = math.sqrt(sum(v ** 2 for v in v2.values()))
        return dot / (n1 * n2) if n1 and n2 else 0.0

    by_category = defaultdict(list)
    for p2 in result:
        by_category[p2.get('category', 'Autre')].append(p2['comparable_name'])

    canonical_map = {}
    for cat, names in by_category.items():
        freq = Counter(names)
        unique_names = sorted(freq.keys(), key=lambda x: -freq[x])
        vecs = {name: tfidf_vec(name) for name in unique_names}
        group_of = {}
        for name in unique_names:
            if name in group_of:
                continue
            group_of[name] = name
            for other in unique_names:
                if other in group_of:
                    continue
                if cosine(vecs[name], vecs[other]) >= threshold:
                    group_of[other] = name
        for name, canon in group_of.items():
            canonical_map[(cat, name)] = canon

    for p2 in result:
        cat = p2.get('category', 'Autre')
        raw = p2['comparable_name']
        p2['comparable_name'] = canonical_map.get((cat, raw), raw)
    return result


def run_baselines(products):
    """Compare current pipeline against simpler baselines."""
    print("=" * 80)
    print("  BASELINE COMPARISONS")
    print("=" * 80)
    print()

    baselines = []

    print("  [1/3] Exact match...", end=" ", flush=True)
    t0 = time.time()
    exact = _baseline_exact_match(products)
    exact_s = compute_cross_retailer(exact)
    exact_p, _ = compute_precision_by_ratio(exact, 3.0)
    baselines.append(("Exact match (lower+accent)", exact_s, exact_p))
    print(f"done ({time.time()-t0:.1f}s)")

    print("  [2/3] Jaccard 3-gram (τ=0.5)...", end=" ", flush=True)
    t0 = time.time()
    jacc = _baseline_jaccard(products, 0.5, 3)
    jacc_s = compute_cross_retailer(jacc)
    jacc_p, _ = compute_precision_by_ratio(jacc, 3.0)
    baselines.append(("Jaccard 3-gram (τ=0.5)", jacc_s, jacc_p))
    print(f"done ({time.time()-t0:.1f}s)")

    print("  [3/3] TF-IDF cosine (τ=0.7)...", end=" ", flush=True)
    t0 = time.time()
    tfidf = _baseline_tfidf(products, 0.7)
    tfidf_s = compute_cross_retailer(tfidf)
    tfidf_p, _ = compute_precision_by_ratio(tfidf, 3.0)
    baselines.append(("TF-IDF cosine (τ=0.7)", tfidf_s, tfidf_p))
    print(f"done ({time.time()-t0:.1f}s)")

    # Current pipeline
    curr_s = compute_cross_retailer(products)
    curr_p, _ = compute_precision_by_ratio(products, 3.0)
    baselines.append(("Current pipeline (full)", curr_s, curr_p))

    print()
    print(f"{'Method':<35s} {'Unique':>7s} {'2+ret':>7s} {'4+ret':>7s} {'6ret':>6s} {'Prec≤3x':>8s}")
    print("-" * 75)
    for label, stats, prec in baselines:
        print(f"{label:<35s} {stats['unique']:>7d} {stats['at_2']:>7d} {stats['at_4']:>7d} "
              f"{stats['at_6']:>6d} {prec:>7.1%}")
    print()


# ========================================================================
# 3. TEMPORAL ANALYSIS
# ========================================================================

def run_temporal(products):
    """Analyze price trends for top cross-retailer products across weeks."""
    print("=" * 80)
    print("  TEMPORAL PRICE ANALYSIS")
    print("=" * 80)
    print()

    dates = sorted(set(p.get('date', '') for p in products if p.get('date')))
    print(f"Weeks covered: {len(dates)} ({dates[0]} to {dates[-1]})")
    print()

    by_name = defaultdict(list)
    for p in products:
        cn = p.get("comparable_name", "")
        if cn:
            by_name[cn].append(p)

    # Products at 4+ retailers with ≤5x ratio
    good = {}
    for cn, group in by_name.items():
        rets = set(p['retailer'] for p in group if p.get('retailer'))
        if len(rets) >= 4 and compute_price_ratio(group) <= 5.0:
            good[cn] = group

    print(f"Products at 4+ retailers with ≤5x ratio: {len(good)}")
    print()

    # Top 12 by observation count
    top = sorted(good.items(), key=lambda x: len(x[1]), reverse=True)[:12]

    print(f"Top {len(top)} products — weekly price by retailer:")
    print()

    for cn, group in top:
        retailers = sorted(set(p['retailer'] for p in group))

        # Build date x retailer price matrix
        matrix = defaultdict(dict)
        for p in group:
            d, r, price = p.get('date', ''), p.get('retailer', ''), p.get('price')
            if d and r and price and isinstance(price, (int, float)):
                if r not in matrix[d] or price < matrix[d][r]:
                    matrix[d][r] = price

        print(f"  {cn} ({len(retailers)} retailers)")
        header = f"    {'Date':<10s}"
        for r in retailers:
            header += f" {r[:6]:>7s}"
        header += "    Min    Max"
        print(header)

        for d in dates:
            row = f"    {d:<10s}"
            week_prices = []
            for r in retailers:
                val = matrix.get(d, {}).get(r)
                if val is not None:
                    row += f" ${val:>5.2f}"
                    week_prices.append(val)
                else:
                    row += f" {'—':>6s}"
            if week_prices:
                row += f"  ${min(week_prices):>5.2f} ${max(week_prices):>5.2f}"
            print(row)
        print()

    # Summary: within-retailer price stability
    n_stable = n_volatile = 0
    for cn, group in good.items():
        by_rd = defaultdict(dict)
        for p in group:
            r, d, pr = p.get('retailer', ''), p.get('date', ''), p.get('price')
            if r and d and pr and isinstance(pr, (int, float)) and pr > 0:
                by_rd[r][d] = pr
        max_var = 0
        for r, dp in by_rd.items():
            if len(dp) >= 2:
                plist = list(dp.values())
                var = max(plist) / min(plist)
                max_var = max(max_var, var)
        if max_var <= 1.5:
            n_stable += 1
        else:
            n_volatile += 1

    total = n_stable + n_volatile
    if total > 0:
        print(f"Price stability (within-retailer across weeks):")
        print(f"  Stable (≤50% variation):   {n_stable}/{total} ({n_stable/total:.1%})")
        print(f"  Volatile (>50% variation): {n_volatile}/{total} ({n_volatile/total:.1%})")
    print()


# ========================================================================
# 4. BOOTSTRAP CONFIDENCE INTERVALS
# ========================================================================

def run_bootstrap(products, n_bootstrap=2000, seed=42):
    """Compute bootstrap confidence intervals on key metrics."""
    print("=" * 80)
    print("  BOOTSTRAP CONFIDENCE INTERVALS")
    print("=" * 80)
    print()

    random.seed(seed)

    by_name = defaultdict(list)
    for p in products:
        cn = p.get("comparable_name", "")
        ret = p.get("retailer", "")
        if cn and ret:
            by_name[cn].append(p)

    multi = [(cn, g) for cn, g in by_name.items()
             if len(set(p['retailer'] for p in g)) >= 2]
    n = len(multi)
    print(f"Bootstrapping {n_bootstrap} samples from {n} cross-retailer groups...")

    prec_3x, prec_5x, cnt_4, cnt_6 = [], [], [], []

    for _ in range(n_bootstrap):
        sample = random.choices(multi, k=n)
        n3 = sum(1 for _, g in sample if compute_price_ratio(g) <= 3.0)
        n5 = sum(1 for _, g in sample if compute_price_ratio(g) <= 5.0)
        n4r = sum(1 for _, g in sample if len(set(p['retailer'] for p in g)) >= 4)
        n6r = sum(1 for _, g in sample if len(set(p['retailer'] for p in g)) >= 6)
        prec_3x.append(n3 / n)
        prec_5x.append(n5 / n)
        cnt_4.append(n4r)
        cnt_6.append(n6r)

    def ci(samples, alpha=0.05):
        s = sorted(samples)
        lo = s[int(n_bootstrap * alpha / 2)]
        hi = s[int(n_bootstrap * (1 - alpha / 2))]
        mean = sum(s) / len(s)
        return mean, lo, hi

    print()
    print(f"{'Metric':<30s} {'Mean':>10s} {'95% CI':>22s}")
    print("-" * 67)
    for label, samples, is_pct in [
        ("Precision (≤3x ratio)", prec_3x, True),
        ("Precision (≤5x ratio)", prec_5x, True),
        ("Groups at 4+ retailers", cnt_4, False),
        ("Groups at 6 retailers", cnt_6, False),
    ]:
        mean, lo, hi = ci(samples)
        if is_pct:
            print(f"{label:<30s} {mean:>9.1%}   [{lo:.1%}, {hi:.1%}]")
        else:
            print(f"{label:<30s} {mean:>10.1f}   [{lo:.0f}, {hi:.0f}]")

    print()
    print(f"Method: non-parametric bootstrap, {n_bootstrap} resamples, seed={seed}")
    print()


# ========================================================================
# 5. IMPROVED GOLD STANDARD
# ========================================================================

def export_improved_gold(products, output_file="data/gold_standard_v2.csv"):
    """Export improved gold standard CSV for manual review."""
    import csv

    by_name = defaultdict(list)
    for p in products:
        cn = p.get("comparable_name", "")
        if cn:
            by_name[cn].append(p)

    target = {cn: g for cn, g in by_name.items()
              if len(set(p['retailer'] for p in g)) >= 4}

    rows = []
    for cn, group in sorted(target.items()):
        ratio = compute_price_ratio(group)
        retailers = sorted(set(p['retailer'] for p in group))
        by_ret = defaultdict(list)
        for p in group:
            by_ret[p.get('retailer', '')].append(p)

        examples = []
        prices = []
        for ret in retailers[:6]:
            px = by_ret[ret][0]
            examples.append(f"{ret}: {px.get('normalized_name', '')}")
            if px.get('price'):
                prices.append(f"{ret}: ${px['price']}")

        if ratio <= 2.0:
            auto = "likely_correct"
        elif ratio <= 5.0:
            auto = "uncertain"
        elif ratio <= 10.0:
            auto = "likely_incorrect"
        else:
            auto = "almost_certainly_wrong"

        rows.append({
            'comparable_name': cn,
            'n_retailers': len(retailers),
            'n_products': len(group),
            'price_ratio': f"{ratio:.1f}",
            'auto_label': auto,
            'manual_label': '',
            'example_1': examples[0] if len(examples) > 0 else '',
            'example_2': examples[1] if len(examples) > 1 else '',
            'example_3': examples[2] if len(examples) > 2 else '',
            'example_4': examples[3] if len(examples) > 3 else '',
            'prices': ' | '.join(prices[:6]),
            'notes': '',
        })

    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys() if rows else [])
        writer.writeheader()
        writer.writerows(rows)

    nc = sum(1 for r in rows if r['auto_label'] == 'likely_correct')
    nu = sum(1 for r in rows if r['auto_label'] == 'uncertain')
    ni = sum(1 for r in rows if r['auto_label'] in ('likely_incorrect', 'almost_certainly_wrong'))
    print(f"Exported {len(rows)} groups to {output_file}")
    print(f"  Likely correct (≤2x): {nc}  |  Uncertain (2-5x): {nu}  |  Likely incorrect (>5x): {ni}")
    print()


# ========================================================================
# Main
# ========================================================================

def main():
    parser = argparse.ArgumentParser(description="Advanced normalization evaluation")
    parser.add_argument("--ablation", action="store_true")
    parser.add_argument("--baselines", action="store_true")
    parser.add_argument("--temporal", action="store_true")
    parser.add_argument("--bootstrap", action="store_true")
    parser.add_argument("--gold", action="store_true")
    parser.add_argument("--all", action="store_true", help="Run all analyses")
    parser.add_argument("--dir", default="data/normalized_output_mistral")

    args = parser.parse_args()
    global NORMALIZED_DIR
    NORMALIZED_DIR = Path(args.dir)

    if not any([args.ablation, args.baselines, args.temporal, args.bootstrap, args.gold, args.all]):
        args.all = True

    print("Loading products...")
    products = load_all_products()
    print(f"Loaded {len(products)} products from {NORMALIZED_DIR}")
    print()

    if args.ablation or args.all:
        run_ablation(products)
    if args.baselines or args.all:
        run_baselines(products)
    if args.temporal or args.all:
        run_temporal(products)
    if args.bootstrap or args.all:
        run_bootstrap(products)
    if args.gold or args.all:
        export_improved_gold(products)


if __name__ == "__main__":
    main()
