#!/usr/bin/env python3
"""
Benchmark framework for evaluating extraction pipeline accuracy.

Compares extracted product data against manually-verified ground truth.
Supports running the full extraction pipeline or evaluating existing output.

Usage:
    # Re-run extraction + benchmark
    python3 benchmark.py --pdf data/flyers/adonis_20260122.pdf --retailer adonis --date 20260122 --pages 1 7

    # Benchmark existing output only
    python3 benchmark.py --use-existing --pages 1 7

    # Save results with a label
    python3 benchmark.py --use-existing --pages 1 7 --label baseline
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path


# --- RTF Parsing ---

# RTF character escape mappings
RTF_CHAR_MAP = {
    r"\'e9": "é", r"\'c9": "É", r"\'e8": "è", r"\'c8": "È",
    r"\'ea": "ê", r"\'ca": "Ê", r"\'eb": "ë", r"\'cb": "Ë",
    r"\'e0": "à", r"\'c0": "À", r"\'e2": "â", r"\'c2": "Â",
    r"\'e4": "ä", r"\'c4": "Ä",
    r"\'f4": "ô", r"\'d4": "Ô", r"\'f2": "ò", r"\'d2": "Ò",
    r"\'f9": "ù", r"\'d9": "Ù", r"\'fb": "û", r"\'db": "Û",
    r"\'fc": "ü", r"\'dc": "Ü",
    r"\'ee": "î", r"\'ce": "Î", r"\'ef": "ï", r"\'cf": "Ï",
    r"\'e7": "ç", r"\'c7": "Ç",
    r"\'92": "'", r"\'93": "\u201c", r"\'94": "\u201d",
    r"\'96": "\u2013", r"\'97": "\u2014",
    r"\'b0": "°",
}

# Known origins for parsing
KNOWN_ORIGINS = [
    "Afrique du Sud", "États-Unis", "Etats-Unis", "États Unis", "Etats Unis",
    "Mexique", "Canada", "Chine", "Espagne", "Turquie", "Maroc",
    "Égypte", "Egypte", "Italie", "France", "Grèce",
]

# Quantity patterns (for parsing ground truth lines)
QUANTITY_PATTERN = re.compile(
    r'(\d+x\d+ml|\d+-\d+g|\d+(?:\.\d+)?(?:lb|kg|g|ml|L)|\d+\s*unité|unité|unit/|ch)',
    re.IGNORECASE
)


def strip_rtf(rtf_text: str) -> str:
    """Strip RTF markup and decode character escapes to plain text."""
    # Replace RTF character escapes
    text = rtf_text
    for escape, char in RTF_CHAR_MAP.items():
        text = text.replace(escape, char)

    # Remove RTF header (everything up to and including \cf0 )
    match = re.search(r'\\cf0\s', text)
    if match:
        text = text[match.end():]

    # Remove trailing RTF closing brace
    text = re.sub(r'\}$', '', text.strip())

    # Replace RTF line breaks (\) with newlines
    text = text.replace('\\\n', '\n')
    text = text.replace('\\\r\n', '\n')

    # Remove any remaining RTF commands
    text = re.sub(r'\\[a-z]+\d*\s?', '', text)

    # Clean up
    text = text.replace('{', '').replace('}', '')
    text = text.strip()

    return text


def parse_rtf_ground_truth(rtf_path: str) -> list:
    """Parse an RTF ground truth file into structured product list."""
    with open(rtf_path, 'r', encoding='utf-8', errors='replace') as f:
        rtf_content = f.read()

    plain_text = strip_rtf(rtf_content)
    lines = [line.strip() for line in plain_text.split('\n') if line.strip()]

    products = []
    for line in lines:
        product = parse_ground_truth_line(line)
        if product:
            products.append(product)

    return products


def parse_ground_truth_line(line: str) -> dict:
    """Parse a single ground truth line into a product dict.

    Format: name origin quantity price reg regular_price
    Strategy: parse from the end backward.
    """
    original = line.strip()
    if not original:
        return None

    working = original

    # Step 1: Extract regular price (look for "reg" or "deg" keyword near the end)
    regular_price = None
    reg_match = re.search(
        r'\b(?:reg|deg)[:\s]*(\d+[.,]\d+)\$?\s*(?:à\s*(\d+[.,]\d+)\$?)?\s*$',
        working, re.IGNORECASE
    )
    if reg_match:
        regular_price = float(reg_match.group(1).replace(',', '.'))
        working = working[:reg_match.start()].strip()
    else:
        # Handle "price à price" pattern without "reg" (price range, no regular price)
        range_match = re.search(
            r'(\d+[.,]\d{2})\$?\s*à\s*(\d+[.,]\d{2})\$?\s*$',
            working, re.IGNORECASE
        )
        if range_match:
            # This is a price range like "1.99 à 3.79" — use the first as sale price
            # No regular price in this case
            price = float(range_match.group(1).replace(',', '.'))
            working = working[:range_match.start()].strip()
            # Now extract quantity and origin from remaining
            quantity, working = _extract_quantity_from_end(working)
            origin, working = _extract_origin_from_end(working)
            name = working.strip()
            if not name:
                return None
            return {
                "name": name, "origin": origin, "quantity": quantity,
                "price": price, "regular_price": None,
            }

    # Step 2+3: Extract price and quantity
    # Some lines have "price unit" (e.g., "0,50 unité") and others "quantity price" (e.g., "1lb 16.95")
    price = None
    quantity = None

    # Try "price unit_indicator" pattern first (e.g., "0,50 unité")
    # "ch" means "chaque" (each) — it's a price suffix, not a real quantity
    price_unit_match = re.search(
        r'(\d+[.,]\d{2})\$?\s*(unité|unit/)\s*$', working, re.IGNORECASE
    )
    if price_unit_match:
        price = float(price_unit_match.group(1).replace(',', '.'))
        quantity = price_unit_match.group(2).strip()
        working = working[:price_unit_match.start()].strip()
    else:
        # Handle "price ch" — strip "ch" as price suffix, then extract price normally
        working = re.sub(r'\s+ch\s*$', '', working, flags=re.IGNORECASE)
        # Normal order: extract price first (number at end), then quantity before it
        price_match = re.search(r'(\d+[.,]\d{2})\$?\s*$', working)
        if not price_match:
            price_match = re.search(r'(\d+)\$?\s*$', working)
        if price_match:
            price = float(price_match.group(1).replace(',', '.'))
            working = working[:price_match.start()].strip()

        # Extract quantity from end of remaining text
        quantity, working = _extract_quantity_from_end(working)

    # Step 4: Extract origin
    origin, working = _extract_origin_from_end(working)

    # Step 5: Remainder is the product name
    name = working.strip()

    if not name or price is None:
        return None

    return {
        "name": name, "origin": origin, "quantity": quantity,
        "price": price, "regular_price": regular_price,
    }


def _extract_quantity_from_end(text: str):
    """Extract quantity from the end of text. Returns (quantity, remaining_text)."""
    working = text.strip()
    qty_match = re.search(
        r'(sac\s+\d+lb|\d+x\d+ml|\d+-\d+g|\d+(?:[.,]\d+)?(?:lb|kg|g|ml|L)|\d+\s*unité|unité|unit/|ch)\s*$',
        working, re.IGNORECASE
    )
    if qty_match:
        return qty_match.group(1).strip(), working[:qty_match.start()].strip()

    # Check for "l'unité" pattern
    qty_match = re.search(r"l'unité\s*$", working, re.IGNORECASE)
    if qty_match:
        return "unité", working[:qty_match.start()].strip()

    return None, working


def _extract_origin_from_end(text: str):
    """Extract origin from the end of text. Returns (origin, remaining_text)."""
    working = text.strip()

    # Check for "n/a" origin
    if working.lower().endswith('n/a'):
        return None, working[:-3].strip()

    # Strip trailing commas/spaces before matching
    working = working.rstrip(', ')

    # Build a pattern that matches one or more known origins separated by commas or spaces
    # This handles "Canada, États-Unis Mexique" as a multi-country origin
    origin_alts = '|'.join(re.escape(o) for o in KNOWN_ORIGINS)
    multi_pattern = re.compile(
        r'((?:' + origin_alts + r')(?:[\s,]+(?:' + origin_alts + r'))*)\s*$',
        re.IGNORECASE
    )
    m = multi_pattern.search(working)
    if m:
        return m.group(0).strip().rstrip(','), working[:m.start()].strip()

    return None, working


# --- Product Matching ---

def name_similarity(name1: str, name2: str) -> float:
    """Compute similarity between two product names."""
    n1 = name1.lower().strip()
    n2 = name2.lower().strip()
    return SequenceMatcher(None, n1, n2).ratio()


def match_products(extracted: list, ground_truth: list, threshold: float = 0.60) -> dict:
    """Match extracted products to ground truth using greedy best-match on names.

    Returns dict with:
        - matches: list of (extracted_idx, gt_idx, similarity) tuples
        - unmatched_extracted: list of extracted indices (false positives)
        - unmatched_gt: list of ground truth indices (false negatives / missed)
    """
    # Build similarity matrix with price as tie-breaker for identical names
    similarities = []
    for ei, ext in enumerate(extracted):
        for gi, gt in enumerate(ground_truth):
            sim = name_similarity(ext.get('name', ''), gt.get('name', ''))
            if sim >= threshold:
                # Use price proximity as tie-breaker (max 0.05 bonus)
                ext_price = ext.get('price', 0) or 0
                gt_price = gt.get('price', 0) or 0
                price_diff = abs(ext_price - gt_price)
                price_bonus = max(0, 0.05 - price_diff * 0.01)
                similarities.append((sim + price_bonus, ei, gi))

    # Greedy best-match (highest combined score first)
    similarities.sort(reverse=True)
    matched_ext = set()
    matched_gt = set()
    matches = []

    for sim, ei, gi in similarities:
        if ei not in matched_ext and gi not in matched_gt:
            matches.append((ei, gi, sim))
            matched_ext.add(ei)
            matched_gt.add(gi)

    unmatched_ext = [i for i in range(len(extracted)) if i not in matched_ext]
    unmatched_gt = [i for i in range(len(ground_truth)) if i not in matched_gt]

    return {
        'matches': matches,
        'unmatched_extracted': unmatched_ext,
        'unmatched_gt': unmatched_gt,
    }


# --- Field Evaluation ---

def normalize_origin(origin) -> str:
    """Normalize an origin string for comparison."""
    if not origin or origin == 'N/A' or origin == 'n/a':
        return ''
    # Normalize accents and casing
    s = origin.strip().lower()
    s = s.replace('états-unis', 'etats-unis').replace('états unis', 'etats-unis')
    s = s.replace('etats unis', 'etats-unis')
    s = s.replace('égypte', 'egypte')
    # Sort multi-country origins
    parts = [p.strip() for p in re.split(r'[,]', s) if p.strip()]
    parts.sort()
    return ', '.join(parts)


def normalize_quantity(qty) -> str:
    """Normalize a quantity string for comparison."""
    if not qty:
        return ''
    s = qty.strip().lower()
    # Remove spaces between number and unit
    s = re.sub(r'(\d)\s+(lb|kg|g|ml|l|unité)', r'\1\2', s)
    s = s.replace('unit/', 'unité').replace('unite', 'unité')
    # Normalize "sac 3lb" -> "3lb"
    sac_match = re.search(r'sac\s*(\d+lb)', s)
    if sac_match:
        s = sac_match.group(1)
    return s


def evaluate_names(extracted: list, ground_truth: list, matching: dict) -> dict:
    """Evaluate product name extraction accuracy."""
    total_gt = len(ground_truth)
    total_ext = len(extracted)
    matched = len(matching['matches'])
    missed = len(matching['unmatched_gt'])
    extra = len(matching['unmatched_extracted'])

    precision = matched / total_ext if total_ext > 0 else 0
    recall = matched / total_gt if total_gt > 0 else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

    return {
        'total_ground_truth': total_gt,
        'total_extracted': total_ext,
        'matched': matched,
        'missed': missed,
        'extra': extra,
        'precision': round(precision, 4),
        'recall': round(recall, 4),
        'f1': round(f1, 4),
    }


def evaluate_origins(extracted: list, ground_truth: list, matching: dict) -> dict:
    """Evaluate origin extraction accuracy for matched products."""
    correct = 0
    total_with_origin = 0
    errors = []

    for ei, gi, sim in matching['matches']:
        gt_origin = normalize_origin(ground_truth[gi].get('origin'))
        ext_origin = normalize_origin(extracted[ei].get('origin'))

        # Only evaluate products that should have an origin
        if gt_origin:
            total_with_origin += 1
            if gt_origin == ext_origin:
                correct += 1
            else:
                errors.append({
                    'product': ground_truth[gi]['name'],
                    'expected': ground_truth[gi].get('origin'),
                    'got': extracted[ei].get('origin'),
                })
        else:
            # GT has no origin - check we didn't hallucinate one
            if ext_origin:
                errors.append({
                    'product': ground_truth[gi]['name'],
                    'expected': 'none',
                    'got': extracted[ei].get('origin'),
                    'type': 'hallucinated',
                })

    accuracy = correct / total_with_origin if total_with_origin > 0 else 1.0

    return {
        'total_with_origin': total_with_origin,
        'correct': correct,
        'accuracy': round(accuracy, 4),
        'errors': errors,
    }


def evaluate_quantities(extracted: list, ground_truth: list, matching: dict) -> dict:
    """Evaluate quantity extraction accuracy for matched products."""
    correct = 0
    total = 0
    errors = []

    for ei, gi, sim in matching['matches']:
        gt_qty = normalize_quantity(ground_truth[gi].get('quantity'))
        ext_qty = normalize_quantity(extracted[ei].get('quantity'))

        if gt_qty:
            total += 1
            if gt_qty == ext_qty:
                correct += 1
            else:
                errors.append({
                    'product': ground_truth[gi]['name'],
                    'expected': ground_truth[gi].get('quantity'),
                    'got': extracted[ei].get('quantity'),
                })

    accuracy = correct / total if total > 0 else 1.0

    return {
        'total': total,
        'correct': correct,
        'accuracy': round(accuracy, 4),
        'errors': errors,
    }


def evaluate_prices(extracted: list, ground_truth: list, matching: dict) -> dict:
    """Evaluate sale price extraction accuracy for matched products."""
    correct = 0
    total = 0
    errors = []
    tolerance = 0.02

    for ei, gi, sim in matching['matches']:
        gt_price = ground_truth[gi].get('price')
        ext_price = extracted[ei].get('price')

        if gt_price is not None:
            total += 1
            if ext_price is not None and abs(gt_price - ext_price) <= tolerance:
                correct += 1
            else:
                errors.append({
                    'product': ground_truth[gi]['name'],
                    'expected': gt_price,
                    'got': ext_price,
                })

    accuracy = correct / total if total > 0 else 1.0

    return {
        'total': total,
        'correct': correct,
        'accuracy': round(accuracy, 4),
        'errors': errors,
    }


def evaluate_regular_prices(extracted: list, ground_truth: list, matching: dict) -> dict:
    """Evaluate regular price extraction accuracy for matched products."""
    total_expected = 0
    detected = 0
    correct_value = 0
    errors = []
    tolerance = 0.02

    for ei, gi, sim in matching['matches']:
        gt_reg = ground_truth[gi].get('regular_price')
        ext_reg = extracted[ei].get('regular_price')

        if gt_reg is not None:
            total_expected += 1
            if ext_reg is not None:
                detected += 1
                if abs(gt_reg - ext_reg) <= tolerance:
                    correct_value += 1
                else:
                    errors.append({
                        'product': ground_truth[gi]['name'],
                        'expected': gt_reg,
                        'got': ext_reg,
                        'type': 'wrong_value',
                    })
            else:
                errors.append({
                    'product': ground_truth[gi]['name'],
                    'expected': gt_reg,
                    'got': None,
                    'type': 'missing',
                })

    detection_rate = detected / total_expected if total_expected > 0 else 1.0
    value_accuracy = correct_value / detected if detected > 0 else 1.0
    overall_accuracy = correct_value / total_expected if total_expected > 0 else 1.0

    return {
        'total_expected': total_expected,
        'detected': detected,
        'correct_value': correct_value,
        'detection_rate': round(detection_rate, 4),
        'value_accuracy': round(value_accuracy, 4),
        'overall_accuracy': round(overall_accuracy, 4),
        'errors': errors,
    }


# --- Report Generation ---

def print_report(page: int, names_eval: dict, origins_eval: dict, quantities_eval: dict,
                 prices_eval: dict, reg_prices_eval: dict, extracted: list,
                 ground_truth: list, matching: dict):
    """Print a detailed benchmark report to console."""
    print(f"\n{'='*70}")
    print(f"  BENCHMARK REPORT - Page {page}")
    print(f"{'='*70}")

    # Names
    print(f"\n--- NAMES ---")
    print(f"  Ground truth: {names_eval['total_ground_truth']} products")
    print(f"  Extracted:    {names_eval['total_extracted']} products")
    print(f"  Matched:      {names_eval['matched']}")
    print(f"  Missed:       {names_eval['missed']}")
    print(f"  Extra:        {names_eval['extra']}")
    print(f"  Precision:    {names_eval['precision']:.1%}")
    print(f"  Recall:       {names_eval['recall']:.1%}")
    print(f"  F1:           {names_eval['f1']:.1%}")

    if matching['unmatched_gt']:
        print(f"\n  Missed products:")
        for gi in matching['unmatched_gt']:
            print(f"    - {ground_truth[gi]['name']}")

    if matching['unmatched_extracted']:
        print(f"\n  Extra products (not in ground truth):")
        for ei in matching['unmatched_extracted']:
            print(f"    + {extracted[ei]['name']}")

    # Origins
    print(f"\n--- ORIGINS ---")
    print(f"  Products with origin: {origins_eval['total_with_origin']}")
    print(f"  Correct:              {origins_eval['correct']}")
    print(f"  Accuracy:             {origins_eval['accuracy']:.1%}")
    if origins_eval['errors']:
        print(f"\n  Errors:")
        for err in origins_eval['errors']:
            err_type = err.get('type', 'wrong')
            print(f"    [{err_type}] {err['product']}: expected '{err['expected']}', got '{err['got']}'")

    # Quantities
    print(f"\n--- QUANTITIES ---")
    print(f"  Total:    {quantities_eval['total']}")
    print(f"  Correct:  {quantities_eval['correct']}")
    print(f"  Accuracy: {quantities_eval['accuracy']:.1%}")
    if quantities_eval['errors']:
        print(f"\n  Errors:")
        for err in quantities_eval['errors']:
            print(f"    {err['product']}: expected '{err['expected']}', got '{err['got']}'")

    # Prices
    print(f"\n--- SALE PRICES ---")
    print(f"  Total:    {prices_eval['total']}")
    print(f"  Correct:  {prices_eval['correct']}")
    print(f"  Accuracy: {prices_eval['accuracy']:.1%}")
    if prices_eval['errors']:
        print(f"\n  Errors:")
        for err in prices_eval['errors']:
            print(f"    {err['product']}: expected {err['expected']}, got {err['got']}")

    # Regular Prices
    print(f"\n--- REGULAR PRICES ---")
    print(f"  Expected:       {reg_prices_eval['total_expected']}")
    print(f"  Detected:       {reg_prices_eval['detected']}")
    print(f"  Correct value:  {reg_prices_eval['correct_value']}")
    print(f"  Detection rate: {reg_prices_eval['detection_rate']:.1%}")
    print(f"  Value accuracy: {reg_prices_eval['value_accuracy']:.1%}")
    print(f"  Overall:        {reg_prices_eval['overall_accuracy']:.1%}")
    if reg_prices_eval['errors']:
        print(f"\n  Errors:")
        for err in reg_prices_eval['errors']:
            print(f"    [{err['type']}] {err['product']}: expected {err['expected']}, got {err['got']}")

    print(f"\n{'='*70}")


def print_retailer_summary(all_results: list):
    """Print per-retailer summary across all pages."""
    # Group results by retailer
    by_retailer = {}
    for r in all_results:
        retailer = r.get('retailer', 'unknown')
        if retailer not in by_retailer:
            by_retailer[retailer] = []
        by_retailer[retailer].append(r)

    if len(by_retailer) <= 1:
        return

    print(f"\n{'='*70}")
    print(f"  PER-RETAILER SUMMARY")
    print(f"{'='*70}")

    def pct(num, den): return f"{num/den:.1%}" if den > 0 else "N/A"

    print(f"\n  {'Retailer':<12} {'Prods':<7} {'Names F1':<10} {'Origins':<10} {'Qty':<10} {'Prices':<10} {'RegPrices':<10}")
    print(f"  {'-'*69}")

    for retailer in sorted(by_retailer.keys()):
        results = by_retailer[retailer]
        t = {
            'names_gt': 0, 'names_ext': 0, 'names_matched': 0,
            'origins_total': 0, 'origins_correct': 0,
            'quantities_total': 0, 'quantities_correct': 0,
            'prices_total': 0, 'prices_correct': 0,
            'reg_expected': 0, 'reg_correct': 0,
        }
        for r in results:
            t['names_gt'] += r['names']['total_ground_truth']
            t['names_ext'] += r['names']['total_extracted']
            t['names_matched'] += r['names']['matched']
            t['origins_total'] += r['origins']['total_with_origin']
            t['origins_correct'] += r['origins']['correct']
            t['quantities_total'] += r['quantities']['total']
            t['quantities_correct'] += r['quantities']['correct']
            t['prices_total'] += r['prices']['total']
            t['prices_correct'] += r['prices']['correct']
            t['reg_expected'] += r['regular_prices']['total_expected']
            t['reg_correct'] += r['regular_prices']['correct_value']

        prec = t['names_matched'] / t['names_ext'] if t['names_ext'] else 0
        rec = t['names_matched'] / t['names_gt'] if t['names_gt'] else 0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0

        print(f"  {retailer:<12} {t['names_gt']:<7} {f1:<10.1%} {pct(t['origins_correct'], t['origins_total']):<10} {pct(t['quantities_correct'], t['quantities_total']):<10} {pct(t['prices_correct'], t['prices_total']):<10} {pct(t['reg_correct'], t['reg_expected']):<10}")

    print(f"\n{'='*70}")


def print_summary(all_results: list):
    """Print aggregate summary across all pages."""
    print(f"\n{'='*70}")
    print(f"  AGGREGATE SUMMARY")
    print(f"{'='*70}")

    # Aggregate metrics
    totals = {
        'names_gt': 0, 'names_ext': 0, 'names_matched': 0,
        'origins_total': 0, 'origins_correct': 0,
        'quantities_total': 0, 'quantities_correct': 0,
        'prices_total': 0, 'prices_correct': 0,
        'reg_expected': 0, 'reg_detected': 0, 'reg_correct': 0,
    }

    for r in all_results:
        totals['names_gt'] += r['names']['total_ground_truth']
        totals['names_ext'] += r['names']['total_extracted']
        totals['names_matched'] += r['names']['matched']
        totals['origins_total'] += r['origins']['total_with_origin']
        totals['origins_correct'] += r['origins']['correct']
        totals['quantities_total'] += r['quantities']['total']
        totals['quantities_correct'] += r['quantities']['correct']
        totals['prices_total'] += r['prices']['total']
        totals['prices_correct'] += r['prices']['correct']
        totals['reg_expected'] += r['regular_prices']['total_expected']
        totals['reg_detected'] += r['regular_prices']['detected']
        totals['reg_correct'] += r['regular_prices']['correct_value']

    def pct(num, den): return f"{num/den:.1%}" if den > 0 else "N/A"

    names_prec = totals['names_matched'] / totals['names_ext'] if totals['names_ext'] else 0
    names_rec = totals['names_matched'] / totals['names_gt'] if totals['names_gt'] else 0
    names_f1 = 2 * names_prec * names_rec / (names_prec + names_rec) if (names_prec + names_rec) else 0

    print(f"\n  {'Field':<20} {'Metric':<20} {'Value':<10}")
    print(f"  {'-'*50}")
    print(f"  {'Names':<20} {'F1':<20} {names_f1:.1%}")
    print(f"  {'Origins':<20} {'Accuracy':<20} {pct(totals['origins_correct'], totals['origins_total'])}")
    print(f"  {'Quantities':<20} {'Accuracy':<20} {pct(totals['quantities_correct'], totals['quantities_total'])}")
    print(f"  {'Sale Prices':<20} {'Accuracy':<20} {pct(totals['prices_correct'], totals['prices_total'])}")
    print(f"  {'Regular Prices':<20} {'Detection':<20} {pct(totals['reg_detected'], totals['reg_expected'])}")
    print(f"  {'Regular Prices':<20} {'Value Accuracy':<20} {pct(totals['reg_correct'], totals['reg_detected'])}")
    print(f"  {'Regular Prices':<20} {'Overall':<20} {pct(totals['reg_correct'], totals['reg_expected'])}")
    print(f"\n{'='*70}")

    return totals


# --- Ground Truth File Mapping ---

GROUND_TRUTH_FILES = {
    ('adonis', '20260122', 1): 'Adonis-01222026-page 1.rtf',
    ('adonis', '20260122', 7): 'Adonis-01222026-page 7.rtf',
}


def get_ground_truth_path(retailer: str, date: str, page: int, project_dir: str) -> str:
    """Get the path to the ground truth file for a given page."""
    key = (retailer.lower(), date, page)
    filename = GROUND_TRUTH_FILES.get(key)
    if filename:
        return os.path.join(project_dir, filename)
    return None


def load_or_parse_ground_truth(retailer: str, date: str, page: int, project_dir: str) -> list:
    """Load cached ground truth JSON or parse from RTF."""
    cache_dir = os.path.join(project_dir, 'data', 'benchmark', 'ground_truth')
    cache_path = os.path.join(cache_dir, f'{retailer}_{date}_page{page}_gt.json')

    # Try cache first
    if os.path.exists(cache_path):
        with open(cache_path, 'r') as f:
            data = json.load(f)
            return data.get('products', data)

    # Parse from RTF
    rtf_path = get_ground_truth_path(retailer, date, page, project_dir)
    if not rtf_path or not os.path.exists(rtf_path):
        print(f"  WARNING: No ground truth file found for {retailer} {date} page {page}")
        return None

    products = parse_rtf_ground_truth(rtf_path)

    # Cache the parsed result
    os.makedirs(cache_dir, exist_ok=True)
    with open(cache_path, 'w') as f:
        json.dump({'products': products}, f, indent=2, ensure_ascii=False)
    print(f"  Cached ground truth to {cache_path}")

    return products


def load_extraction_results(retailer: str, date: str, page: int, project_dir: str) -> list:
    """Load extraction results from output JSON."""
    output_path = os.path.join(project_dir, 'data', 'output', f'{retailer}_{date}_page{page}.json')
    if not os.path.exists(output_path):
        print(f"  WARNING: No extraction output found at {output_path}")
        return None

    with open(output_path, 'r') as f:
        data = json.load(f)

    return data.get('products', [])


# --- Main ---

def benchmark_page(retailer: str, date: str, page: int, project_dir: str) -> dict:
    """Run benchmark for a single page. Returns evaluation results."""
    print(f"\nBenchmarking {retailer} {date} page {page}...")

    # Load ground truth
    ground_truth = load_or_parse_ground_truth(retailer, date, page, project_dir)
    if ground_truth is None:
        print(f"  SKIPPED: No ground truth available")
        return None

    # Load extraction results
    extracted = load_extraction_results(retailer, date, page, project_dir)
    if extracted is None:
        print(f"  SKIPPED: No extraction results available")
        return None

    print(f"  Ground truth: {len(ground_truth)} products")
    print(f"  Extracted:    {len(extracted)} products")

    # Match products
    matching = match_products(extracted, ground_truth)

    # Evaluate each field
    names_eval = evaluate_names(extracted, ground_truth, matching)
    origins_eval = evaluate_origins(extracted, ground_truth, matching)
    quantities_eval = evaluate_quantities(extracted, ground_truth, matching)
    prices_eval = evaluate_prices(extracted, ground_truth, matching)
    reg_prices_eval = evaluate_regular_prices(extracted, ground_truth, matching)

    # Print report
    print_report(page, names_eval, origins_eval, quantities_eval,
                 prices_eval, reg_prices_eval, extracted, ground_truth, matching)

    return {
        'page': page,
        'names': names_eval,
        'origins': origins_eval,
        'quantities': quantities_eval,
        'prices': prices_eval,
        'regular_prices': reg_prices_eval,
    }


def run_extraction(pdf_path: str, retailer: str, date: str, pages: list, project_dir: str):
    """Run the extraction pipeline on specified pages."""
    print(f"\nRunning extraction pipeline...")
    print(f"  PDF: {pdf_path}")
    print(f"  Retailer: {retailer}, Date: {date}")
    print(f"  Pages: {pages}")

    # Delete existing output for these pages so extraction reruns
    for page in pages:
        output_path = os.path.join(project_dir, 'data', 'output', f'{retailer}_{date}_page{page}.json')
        if os.path.exists(output_path):
            os.remove(output_path)
            print(f"  Deleted existing output: {output_path}")

    # Run extraction
    pages_arg = ' '.join(str(p) for p in pages)
    import subprocess
    cmd = f'python3 run_extraction.py --pdf "{pdf_path}" --retailer {retailer} --date {date} --pages {pages_arg}'
    print(f"  Running: {cmd}")
    result = subprocess.run(cmd, shell=True, cwd=project_dir, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ERROR: Extraction failed")
        print(result.stderr)
        return False
    print(result.stdout)
    return True


def save_results(all_results: list, label: str, project_dir: str):
    """Save benchmark results to JSON."""
    results_dir = os.path.join(project_dir, 'data', 'benchmark', 'results')
    os.makedirs(results_dir, exist_ok=True)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'{label}_{timestamp}.json' if label else f'benchmark_{timestamp}.json'
    filepath = os.path.join(results_dir, filename)

    # Remove non-serializable error details for summary
    summary = []
    for r in all_results:
        if r is None:
            continue
        page_summary = {
            'page': r['page'],
            'names': {k: v for k, v in r['names'].items()},
            'origins': {k: v for k, v in r['origins'].items() if k != 'errors'},
            'quantities': {k: v for k, v in r['quantities'].items() if k != 'errors'},
            'prices': {k: v for k, v in r['prices'].items() if k != 'errors'},
            'regular_prices': {k: v for k, v in r['regular_prices'].items() if k != 'errors'},
        }
        if 'retailer' in r:
            page_summary['retailer'] = r['retailer']
        summary.append(page_summary)

    with open(filepath, 'w') as f:
        json.dump({'label': label, 'timestamp': timestamp, 'pages': summary}, f, indent=2)

    print(f"\nResults saved to {filepath}")


def save_markdown_report(all_results: list, label: str, project_dir: str):
    """Save a formatted markdown report with per-page, per-retailer, and combined results."""
    def pct(num, den): return f"{num/den:.1%}" if den > 0 else "N/A"

    lines = []
    lines.append("# Extraction Pipeline Benchmark Results")
    lines.append(f"## {label}")
    lines.append(f"\nGenerated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"\nTotal pages: {len(all_results)}")

    # Count total products
    total_gt = sum(r['names']['total_ground_truth'] for r in all_results)
    lines.append(f"Total ground truth products: {total_gt}")

    # Per-page results
    lines.append("\n### Per-Page Results\n")
    lines.append("| Retailer | Page | GT Products | Extracted | Names F1 | Origins | Quantities | Sale Prices | Reg Prices |")
    lines.append("|----------|------|-------------|-----------|----------|---------|------------|-------------|------------|")

    for r in all_results:
        retailer = r.get('retailer', '?')
        page = r['page']
        gt_count = r['names']['total_ground_truth']
        ext_count = r['names']['total_extracted']
        f1 = r['names']['f1']
        orig = r['origins']['accuracy']
        qty = r['quantities']['accuracy']
        price = r['prices']['accuracy']
        reg = r['regular_prices']['overall_accuracy']
        lines.append(f"| {retailer:<8} | {page:<4} | {gt_count:<11} | {ext_count:<9} | {f1:<8.1%} | {orig:<7.1%} | {qty:<10.1%} | {price:<11.1%} | {reg:<10.1%} |")

    # Per-retailer summary
    by_retailer = {}
    for r in all_results:
        retailer = r.get('retailer', 'unknown')
        if retailer not in by_retailer:
            by_retailer[retailer] = []
        by_retailer[retailer].append(r)

    if len(by_retailer) > 1:
        lines.append("\n### Per-Retailer Summary\n")
        lines.append("| Retailer | Products | Names F1 | Origins | Quantities | Sale Prices | Reg Prices |")
        lines.append("|----------|----------|----------|---------|------------|-------------|------------|")

        for retailer in sorted(by_retailer.keys()):
            results = by_retailer[retailer]
            t = {'names_gt': 0, 'names_ext': 0, 'names_matched': 0,
                 'origins_total': 0, 'origins_correct': 0,
                 'quantities_total': 0, 'quantities_correct': 0,
                 'prices_total': 0, 'prices_correct': 0,
                 'reg_expected': 0, 'reg_correct': 0}
            for res in results:
                t['names_gt'] += res['names']['total_ground_truth']
                t['names_ext'] += res['names']['total_extracted']
                t['names_matched'] += res['names']['matched']
                t['origins_total'] += res['origins']['total_with_origin']
                t['origins_correct'] += res['origins']['correct']
                t['quantities_total'] += res['quantities']['total']
                t['quantities_correct'] += res['quantities']['correct']
                t['prices_total'] += res['prices']['total']
                t['prices_correct'] += res['prices']['correct']
                t['reg_expected'] += res['regular_prices']['total_expected']
                t['reg_correct'] += res['regular_prices']['correct_value']

            prec = t['names_matched'] / t['names_ext'] if t['names_ext'] else 0
            rec = t['names_matched'] / t['names_gt'] if t['names_gt'] else 0
            f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0

            lines.append(f"| {retailer:<8} | {t['names_gt']:<8} | {f1:<8.1%} | {pct(t['origins_correct'], t['origins_total']):<7} | {pct(t['quantities_correct'], t['quantities_total']):<10} | {pct(t['prices_correct'], t['prices_total']):<11} | {pct(t['reg_correct'], t['reg_expected']):<10} |")

    # Combined results
    totals = {'names_gt': 0, 'names_ext': 0, 'names_matched': 0,
              'origins_total': 0, 'origins_correct': 0,
              'quantities_total': 0, 'quantities_correct': 0,
              'prices_total': 0, 'prices_correct': 0,
              'reg_expected': 0, 'reg_detected': 0, 'reg_correct': 0}

    for r in all_results:
        totals['names_gt'] += r['names']['total_ground_truth']
        totals['names_ext'] += r['names']['total_extracted']
        totals['names_matched'] += r['names']['matched']
        totals['origins_total'] += r['origins']['total_with_origin']
        totals['origins_correct'] += r['origins']['correct']
        totals['quantities_total'] += r['quantities']['total']
        totals['quantities_correct'] += r['quantities']['correct']
        totals['prices_total'] += r['prices']['total']
        totals['prices_correct'] += r['prices']['correct']
        totals['reg_expected'] += r['regular_prices']['total_expected']
        totals['reg_detected'] += r['regular_prices']['detected']
        totals['reg_correct'] += r['regular_prices']['correct_value']

    prec = totals['names_matched'] / totals['names_ext'] if totals['names_ext'] else 0
    rec = totals['names_matched'] / totals['names_gt'] if totals['names_gt'] else 0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0

    lines.append(f"\n### Combined Results (All {totals['names_gt']} Products)\n")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| Total Ground Truth Products | {totals['names_gt']} |")
    lines.append(f"| Total Extracted Products | {totals['names_ext']} |")
    lines.append(f"| Names Precision | {prec:.1%} |")
    lines.append(f"| Names Recall | {rec:.1%} |")
    lines.append(f"| Names F1 | {f1:.1%} |")
    lines.append(f"| Origins Accuracy | {pct(totals['origins_correct'], totals['origins_total'])} |")
    lines.append(f"| Quantities Accuracy | {pct(totals['quantities_correct'], totals['quantities_total'])} |")
    lines.append(f"| Sale Prices Accuracy | {pct(totals['prices_correct'], totals['prices_total'])} |")
    lines.append(f"| Regular Prices Detection | {pct(totals['reg_detected'], totals['reg_expected'])} |")
    lines.append(f"| Regular Prices Value Accuracy | {pct(totals['reg_correct'], totals['reg_detected'])} |")
    lines.append(f"| Regular Prices Overall | {pct(totals['reg_correct'], totals['reg_expected'])} |")

    report = '\n'.join(lines) + '\n'
    report_path = os.path.join(project_dir, 'benchmark_results_250.md')
    with open(report_path, 'w') as f:
        f.write(report)
    print(f"\nMarkdown report saved to {report_path}")

    return report_path


def main():
    parser = argparse.ArgumentParser(description='Benchmark extraction pipeline accuracy')
    parser.add_argument('--pdf', help='Path to PDF file (triggers re-extraction)')
    parser.add_argument('--retailer', default='adonis', help='Retailer name')
    parser.add_argument('--date', default='20260122', help='Flyer date (YYYYMMDD)')
    parser.add_argument('--pages', nargs='+', type=int, default=[1, 7], help='Pages to benchmark')
    parser.add_argument('--use-existing', action='store_true', help='Use existing extraction output')
    parser.add_argument('--label', default='', help='Label for this benchmark run')
    parser.add_argument('--parse-only', action='store_true', help='Only parse ground truth and exit')
    parser.add_argument('--test-set', help='Path to JSON test set config (multi-retailer mode)')

    args = parser.parse_args()

    project_dir = os.path.dirname(os.path.abspath(__file__))

    # Multi-retailer mode
    if args.test_set:
        with open(args.test_set, 'r') as f:
            test_config = json.load(f)

        test_name = test_config.get('name', 'multi-retailer benchmark')
        test_pages = test_config.get('pages', [])

        print(f"\n{'='*70}")
        print(f"  MULTI-RETAILER BENCHMARK: {test_name}")
        print(f"  {len(test_pages)} pages to evaluate")
        print(f"{'='*70}")

        # Run extraction if --pdf flag is set (extract all pages)
        if not args.use_existing:
            for entry in test_pages:
                pdf_path = os.path.join(project_dir, entry['pdf'])
                if os.path.exists(pdf_path):
                    success = run_extraction(pdf_path, entry['retailer'], entry['date'], [entry['page']], project_dir)
                    if not success:
                        print(f"  WARNING: Extraction failed for {entry['retailer']} page {entry['page']}")

        # Benchmark each page
        all_results = []
        for entry in test_pages:
            result = benchmark_page(entry['retailer'], entry['date'], entry['page'], project_dir)
            if result:
                result['retailer'] = entry['retailer']
                all_results.append(result)

        if all_results:
            print_retailer_summary(all_results)
            print_summary(all_results)

            label = args.label or 'benchmark_250'
            save_results(all_results, label, project_dir)
            save_markdown_report(all_results, test_name, project_dir)

        return

    # Single-retailer mode (original behavior)
    # Parse ground truth first
    for page in args.pages:
        gt = load_or_parse_ground_truth(args.retailer, args.date, page, project_dir)
        if gt:
            print(f"  Ground truth page {page}: {len(gt)} products")

    if args.parse_only:
        return

    # Run extraction if requested
    if args.pdf and not args.use_existing:
        success = run_extraction(args.pdf, args.retailer, args.date, args.pages, project_dir)
        if not success:
            sys.exit(1)

    # Benchmark each page
    all_results = []
    for page in args.pages:
        result = benchmark_page(args.retailer, args.date, page, project_dir)
        all_results.append(result)

    # Aggregate summary
    valid_results = [r for r in all_results if r is not None]
    if valid_results:
        print_summary(valid_results)
        save_results(valid_results, args.label, project_dir)


if __name__ == '__main__':
    main()
