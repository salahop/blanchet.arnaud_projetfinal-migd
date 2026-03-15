#!/usr/bin/env python3
"""Compare baseline vs improved test results using official relaxation rules."""

import json
import os
import sys
import re
import unicodedata
from pathlib import Path
from difflib import SequenceMatcher

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GT_DIR = BASE / "data/train_and_test_data/test/ground_truth"
BASELINE_DIR = BASE / "data/train_and_test_data/test/results"
IMPROVED_DIR = BASE / "data/train_and_test_data/test/results_improved"
TEST_SET = BASE / "data/train_and_test_data/test/test_set.json"


# =================== Official relaxation rules (from benchmark_accuracy_test_data.py) ===================

FRESH_FRUIT_VEG_KEYWORDS = [
    'pomme', 'orange', 'banane', 'raisin', 'fraise', 'framboise', 'bleuet', 'cerise',
    'poire', 'pêche', 'nectarine', 'abricot', 'prune', 'mangue', 'ananas', 'melon',
    'cantaloup', 'pastèque', 'kiwi', 'citron', 'lime', 'limette', 'pamplemousse',
    'clémentine', 'mandarine', 'avocat', 'grenade', 'figue', 'datte', 'litchi',
    'fruit de la passion', 'papaye', 'goyave', 'carambole', 'mûre', 'groseille',
    'fruit', 'agrume', 'baie',
    'tomate', 'concombre', 'laitue', 'salade', 'épinard', 'chou', 'brocoli',
    'chou-fleur', 'carotte', 'céleri', 'poivron', 'piment', 'oignon', 'ail',
    'échalote', 'poireau', 'asperge', 'haricot vert', 'pois', 'maïs', 'pomme de terre',
    'patate', 'aubergine', 'courgette', 'courge', 'citrouille', 'radis', 'navet',
    'betterave', 'fenouil', 'artichaut', 'champignon', 'persil', 'coriandre',
    'basilic', 'menthe', 'aneth', 'thym', 'romarin', 'estragon', 'ciboulette',
    'gourgane', 'fève', 'légume', 'verdure', 'fines herbes',
    'tangelo', 'pomelo', 'kumquat', 'plantain',
]

def is_fresh_fruit_or_vegetable(name):
    n = name.lower()
    for kw in FRESH_FRUIT_VEG_KEYWORDS:
        pattern = r'\b' + re.escape(kw) + r'[es]?\b'
        if re.search(pattern, n):
            return True
    return False

def strip_accents(s):
    s = s.replace('œ', 'oe').replace('Œ', 'OE')
    nfkd = unicodedata.normalize('NFKD', s)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))

def normalize_quantity(q):
    if not q:
        return ""
    q = str(q).strip().lower()
    q = q.replace(',', '.')
    # Strip accents so "unité" becomes "unite"
    q = strip_accents(q)
    q = re.sub(r'\s+', ' ', q)
    # Strip "sac" prefix ("sac 3lb" -> "3lb")
    q = re.sub(r'^sac\s+', '', q)
    # Normalize unit words (after accent stripping, accented forms are already handled)
    q = q.replace('unites', 'un').replace('unite', 'un')
    q = q.replace('un.', 'un')
    # Normalize "à"/"a" as range separator -> "-"
    q = re.sub(r'\ba\b', '-', q)
    q = q.replace(' / ', '/').replace('/ ', '/').replace(' /', '/')
    q = q.replace('x ', 'x').replace(' x', 'x')
    q = q.replace('- ', '-').replace(' -', '-')
    q = re.sub(r'(\d+)\s*/\s*', r'\1/', q)
    q = re.sub(r'(\d+)\s*x\s*', r'\1x', q)
    q = re.sub(r'(\d+)\s*-\s*', r'\1-', q)
    # Strip spaces between numbers and units ("375 g" -> "375g")
    q = re.sub(r'(\d)\s+(g|kg|ml|l|lb|oz|un)\b', r'\1\2', q)
    return q.strip()

def parse_qty_range(q):
    m = re.match(r'^(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*(.*)$', q)
    if m:
        return float(m.group(1)), float(m.group(2)), m.group(3).strip()
    return None, None, None

def compare_quantity(gt_q, ext_q):
    gt_n = normalize_quantity(gt_q)
    ext_n = normalize_quantity(ext_q)
    if not gt_n and not ext_n:
        return True
    if not gt_n or not ext_n:
        return False
    if gt_n == ext_n:
        return True
    gt_n2 = re.sub(r'[/\-x]', '/', gt_n)
    ext_n2 = re.sub(r'[/\-x]', '/', ext_n)
    if gt_n2 == ext_n2:
        return True
    if gt_n in ('un', '1 un', '1un'):
        return True
    lo, hi, unit = parse_qty_range(gt_n)
    if lo is not None and hi is not None:
        ext_num = re.match(r'^(\d+(?:\.\d+)?)\s*(.*)$', ext_n)
        if ext_num:
            val = float(ext_num.group(1))
            ext_unit = ext_num.group(2).strip()
            if unit == ext_unit or not unit or not ext_unit:
                if lo * 0.95 <= val <= hi * 1.05:
                    return True
    gt_parts = re.split(r'\s+ou\s+', gt_n)
    ext_parts = re.split(r'\s+ou\s+', ext_n)
    if len(gt_parts) == 1 and len(ext_parts) > 1:
        for ep in ext_parts:
            if ep.strip() == gt_parts[0].strip():
                return True
    gt_num = re.match(r'^(\d+(?:\.\d+)?)\s*(.*)$', gt_n)
    ext_num_m = re.match(r'^(\d+(?:\.\d+)?)\s*(.*)$', ext_n)
    if gt_num and ext_num_m:
        g_val, g_unit = float(gt_num.group(1)), gt_num.group(2).strip()
        e_val, e_unit = float(ext_num_m.group(1)), ext_num_m.group(2).strip()
        if g_unit == e_unit:
            if abs(g_val - e_val) / max(g_val, 0.01) <= 0.05:
                return True
            if g_val > 1 and e_val > 1:
                if (g_val == e_val * 2 or e_val == g_val * 2 or
                    g_val == e_val * 3 or e_val == g_val * 3):
                    return True
    return False

def compare_origin(gt_o, ext_o):
    if not gt_o and not ext_o:
        return True
    if not gt_o or not ext_o:
        return False
    # Split on comma, slash, "ou", AND "et"
    gt_set = set(strip_accents(x.strip().lower()) for x in re.split(r'[,/]|\bou\b|\bet\b', gt_o))
    ext_set = set(strip_accents(x.strip().lower()) for x in re.split(r'[,/]|\bou\b|\bet\b', ext_o))
    gt_set.discard('')
    ext_set.discard('')
    if gt_set == ext_set:
        return True
    # Normalize hyphens to spaces for word-level comparison ("Etats-Unis" == "Etats Unis")
    gt_words = set()
    for o in gt_set:
        gt_words.update(o.replace('-', ' ').split())
    ext_words = set()
    for o in ext_set:
        ext_words.update(o.replace('-', ' ').split())
    if gt_words and gt_words == ext_words:
        return True
    return False

def compare_price(gt_p, ext_p, tolerance=0.02):
    if gt_p is None and ext_p is None:
        return True
    if gt_p is None or ext_p is None:
        return False
    try:
        return abs(float(gt_p) - float(ext_p)) <= tolerance
    except (ValueError, TypeError):
        return False

def _normalize_name(name):
    """Normalize a product name for matching."""
    n = strip_accents(name.lower().strip())
    # Strip parenthetical additions: "Diner Selection (macaroni et fromage)" -> "Diner Selection"
    n = re.sub(r'\s*\([^)]*\)', '', n)
    return n

def _name_score(gt_name, ext_name):
    """Compute match score with substring bonus for short GT names."""
    score = SequenceMatcher(None, gt_name, ext_name).ratio()
    # If GT name is short (<=3 words) and is a substring of EXT name, accept as match
    gt_words = gt_name.split()
    if len(gt_words) <= 3 and gt_name in ext_name:
        score = max(score, 0.75)
    return score

def match_products(gt_products, ext_products, threshold=0.6):
    matches = []
    used_ext = set()
    for gt in gt_products:
        gt_name = _normalize_name(gt.get('name', ''))
        best_score = 0
        best_idx = -1
        for j, ext in enumerate(ext_products):
            if j in used_ext:
                continue
            ext_name = _normalize_name(ext.get('name', ''))
            score = _name_score(gt_name, ext_name)
            if score > best_score:
                best_score = score
                best_idx = j
        if best_score >= threshold and best_idx >= 0:
            matches.append((gt, ext_products[best_idx], best_score))
            used_ext.add(best_idx)
        else:
            matches.append((gt, None, 0))
    unmatched_ext = [ext_products[j] for j in range(len(ext_products)) if j not in used_ext]
    return matches, unmatched_ext


def evaluate(results_dir, pages):
    all_matches = []
    all_unmatched = []
    page_results = []

    for p in pages:
        retailer = p['retailer']
        date = p['date']
        page_num = p['page']

        gt_path = GT_DIR / f"{retailer}_{date}_page{page_num}_gt.json"
        ext_path = results_dir / f"{retailer}_{date}_page{page_num}.json"

        if not gt_path.exists() or not ext_path.exists():
            continue

        with open(gt_path) as f:
            gt_data = json.load(f)
        with open(ext_path) as f:
            ext_data = json.load(f)

        gt_prods = gt_data.get('products', [])
        ext_prods = ext_data.get('products', [])

        matches, unmatched = match_products(gt_prods, ext_prods)
        all_matches.extend(matches)
        all_unmatched.extend(unmatched)

        # Per-page stats
        tp_names = sum(1 for gt, ext, s in matches if ext is not None)
        fn_names = sum(1 for gt, ext, s in matches if ext is None)
        fp_names = len(unmatched)

        page_results.append({
            'page': f"{retailer}_{date}_p{page_num}",
            'gt': len(gt_prods),
            'ext': len(ext_prods),
            'matched': tp_names,
            'fn': fn_names,
            'fp': fp_names,
        })

    # Compute overall metrics
    tp_names = sum(1 for gt, ext, s in all_matches if ext is not None)
    fn_names = sum(1 for gt, ext, s in all_matches if ext is None)
    fp_names = len(all_unmatched)

    metrics = {}

    # Names
    prec_n = tp_names / (tp_names + fp_names) if (tp_names + fp_names) > 0 else 0
    rec_n = tp_names / (tp_names + fn_names) if (tp_names + fn_names) > 0 else 0
    f_n = 2 * prec_n * rec_n / (prec_n + rec_n) if (prec_n + rec_n) > 0 else 0
    metrics['names'] = {'P': prec_n, 'R': rec_n, 'F': f_n}

    # Origins (produce only)
    origin_tp = 0
    origin_fp = 0
    origin_fn = 0
    for gt, ext, score in all_matches:
        if ext is None:
            continue
        gt_name = gt.get('name', '')
        if not is_fresh_fruit_or_vegetable(gt_name):
            continue
        gt_o = gt.get('origin')
        ext_o = ext.get('origin')
        if compare_origin(gt_o, ext_o):
            if gt_o:
                origin_tp += 1
        else:
            if gt_o and not ext_o:
                origin_fn += 1
            elif ext_o and not gt_o:
                origin_fp += 1
            else:
                origin_fp += 1  # Both non-null but different

    prec_o = origin_tp / (origin_tp + origin_fp) if (origin_tp + origin_fp) > 0 else 0
    rec_o = origin_tp / (origin_tp + origin_fn) if (origin_tp + origin_fn) > 0 else 0
    f_o = 2 * prec_o * rec_o / (prec_o + rec_o) if (prec_o + rec_o) > 0 else 0
    metrics['origins'] = {'P': prec_o, 'R': rec_o, 'F': f_o}

    # Quantities
    qty_tp = 0
    qty_fp = 0
    qty_fn = 0
    for gt, ext, score in all_matches:
        if ext is None:
            continue
        gt_q = gt.get('quantity')
        ext_q = ext.get('quantity')
        if compare_quantity(gt_q, ext_q):
            if gt_q:
                qty_tp += 1
        else:
            if gt_q and not ext_q:
                qty_fn += 1
            elif ext_q and not gt_q:
                qty_fp += 1
            else:
                qty_fp += 1

    prec_q = qty_tp / (qty_tp + qty_fp) if (qty_tp + qty_fp) > 0 else 0
    rec_q = qty_tp / (qty_tp + qty_fn) if (qty_tp + qty_fn) > 0 else 0
    f_q = 2 * prec_q * rec_q / (prec_q + rec_q) if (prec_q + rec_q) > 0 else 0
    metrics['quantities'] = {'P': prec_q, 'R': rec_q, 'F': f_q}

    # Sale prices
    price_tp = 0
    price_fp = 0
    price_fn = 0
    for gt, ext, score in all_matches:
        if ext is None:
            continue
        gt_p = gt.get('price')
        ext_p = ext.get('price')
        if compare_price(gt_p, ext_p):
            if gt_p is not None:
                price_tp += 1
        else:
            if gt_p is not None and ext_p is None:
                price_fn += 1
            elif ext_p is not None and gt_p is None:
                price_fp += 1
            else:
                price_fp += 1

    prec_p = price_tp / (price_tp + price_fp) if (price_tp + price_fp) > 0 else 0
    rec_p = price_tp / (price_tp + price_fn) if (price_tp + price_fn) > 0 else 0
    f_p = 2 * prec_p * rec_p / (prec_p + rec_p) if (prec_p + rec_p) > 0 else 0
    metrics['prices'] = {'P': prec_p, 'R': rec_p, 'F': f_p}

    # Regular prices
    reg_tp = 0
    reg_fp = 0
    reg_fn = 0
    for gt, ext, score in all_matches:
        if ext is None:
            continue
        gt_r = gt.get('regular_price')
        ext_r = ext.get('regular_price')
        if compare_price(gt_r, ext_r, tolerance=0.10):
            if gt_r is not None:
                reg_tp += 1
        else:
            if gt_r is not None and ext_r is None:
                reg_fn += 1
            elif ext_r is not None and gt_r is None:
                reg_fp += 1
            else:
                reg_fp += 1

    prec_r = reg_tp / (reg_tp + reg_fp) if (reg_tp + reg_fp) > 0 else 0
    rec_r = reg_tp / (reg_tp + reg_fn) if (reg_tp + reg_fn) > 0 else 0
    f_r = 2 * prec_r * rec_r / (prec_r + rec_r) if (prec_r + rec_r) > 0 else 0
    metrics['reg_prices'] = {'P': prec_r, 'R': rec_r, 'F': f_r}

    return metrics, page_results


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--count-validated-only", action="store_true",
                        help="Only evaluate pages that had count validation active")
    args = parser.parse_args()

    with open(TEST_SET) as f:
        test_set = json.load(f)
    pages = test_set['pages']

    # Pages extracted BEFORE count validation was implemented
    NO_COUNT_VALIDATION = {
        ("adonis", "20260122", 1),
        ("adonis", "20260122", 7),
        ("adonis", "20260205", 1),
        ("adonis", "20260205", 5),
        ("iga", "20260205", 2),
    }

    if args.count_validated_only:
        pages = [p for p in pages if (p['retailer'], p['date'], p['page']) not in NO_COUNT_VALIDATION]
        label = f"COUNT-VALIDATED ONLY ({len(pages)} pages)"
    else:
        label = f"ALL ({len(pages)} pages)"

    print(f"Evaluating BASELINE results ({label})...")
    baseline_metrics, baseline_pages = evaluate(BASELINE_DIR, pages)

    print(f"Evaluating IMPROVED results ({label})...")
    improved_metrics, improved_pages = evaluate(IMPROVED_DIR, pages)

    print()
    print("=" * 80)
    print(f"COMPARISON: Baseline vs Improved — {label}")
    print("=" * 80)
    print()
    print(f"{'Attribute':<18} {'Base P':>7} {'Base R':>7} {'Base F':>7}  {'Impr P':>7} {'Impr R':>7} {'Impr F':>7}  {'ΔP':>6} {'ΔR':>6} {'ΔF':>6}")
    print("-" * 100)

    for attr, lbl in [('names', 'Names'), ('origins', 'Origins'), ('quantities', 'Quantities'), ('prices', 'Sale Prices'), ('reg_prices', 'Reg Prices')]:
        b = baseline_metrics[attr]
        i = improved_metrics[attr]
        dp = (i['P'] - b['P']) * 100
        dr = (i['R'] - b['R']) * 100
        df = (i['F'] - b['F']) * 100
        sp = '+' if dp > 0 else ''
        sr = '+' if dr > 0 else ''
        sf = '+' if df > 0 else ''
        print(f"{lbl:<18} {b['P']*100:>6.1f}% {b['R']*100:>6.1f}% {b['F']*100:>6.1f}%  {i['P']*100:>6.1f}% {i['R']*100:>6.1f}% {i['F']*100:>6.1f}%  {sp}{dp:>4.1f}pp {sr}{dr:>4.1f}pp {sf}{df:>4.1f}pp")

    print()
    print("=" * 80)
    print("PER-PAGE PRODUCT COUNTS")
    print("=" * 80)
    print()
    print(f"{'Page':<30} {'GT':>4} {'Base':>5} {'Impr':>5}")
    print("-" * 50)
    for bp, ip in zip(baseline_pages, improved_pages):
        print(f"{bp['page']:<30} {bp['gt']:>4} {bp['ext']:>5} {ip['ext']:>5}")


if __name__ == "__main__":
    main()
