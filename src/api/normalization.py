#!/usr/bin/env python3
"""
Normalization quality metrics API endpoint.

Computes cross-retailer matching statistics, precision estimates,
and identifies potential false merges from normalized JSON files.
Results are cached for 5 minutes.
"""

from flask import Blueprint, jsonify, request
from pathlib import Path
from collections import Counter, defaultdict
import json
import re
import time
import logging

logger = logging.getLogger(__name__)

normalization_bp = Blueprint('normalization', __name__)

# In-memory cache (5-minute TTL), keyed by date filter
_cache = {}
_CACHE_TTL = 300  # seconds

# Path to normalized output files
_NORMALIZED_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "normalized_output"


def _load_all_products(date_filter=None):
    """Load all products from normalized JSON files.

    Args:
        date_filter: Optional date string (e.g. '20260226') to load only that week's files.
    """
    products = []
    files_loaded = 0
    norm_dir = _NORMALIZED_DIR
    if not norm_dir.exists():
        return products, files_loaded

    for f in sorted(norm_dir.glob("*_normalized.json")):
        # If date filter is set, only load files matching the date
        if date_filter:
            if date_filter not in f.name:
                continue
        try:
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
            for p in data.get("products", []):
                p['_source_file'] = f.name
                products.append(p)
            files_loaded += 1
        except Exception as e:
            logger.warning(f"Error loading {f.name}: {e}")

    return products, files_loaded


def _get_available_dates():
    """Get list of available dates from normalized files."""
    dates = set()
    norm_dir = _NORMALIZED_DIR
    if not norm_dir.exists():
        return sorted(dates, reverse=True)

    for f in norm_dir.glob("*_normalized.json"):
        # Extract date from filename like "adonis_20260226_normalized.json"
        match = re.search(r'_(\d{8})_normalized\.json$', f.name)
        if match:
            dates.add(match.group(1))

    return sorted(dates, reverse=True)


def _compute_metrics(products, files_loaded):
    """Compute normalization quality metrics from product list."""
    total = len(products)
    if total == 0:
        return {
            'total_products': 0,
            'unique_comparable_names': 0,
            'files_loaded': files_loaded,
            'cross_retailer': {'at_2': 0, 'at_4': 0, 'at_6': 0},
            'empty_names': 0,
            'unit_price_coverage': 0,
            'category_distribution': {},
            'price_ratio_buckets': {},
            'precision_estimate': 0,
            'top_false_merges': [],
        }

    # Group by comparable_name
    groups = defaultdict(list)
    for p in products:
        cn = p.get('comparable_name', '')
        if cn:
            groups[cn].append(p)

    unique_names = len(groups)

    # Cross-retailer counts
    retailer_counts = {}
    for cn, items in groups.items():
        distinct_retailers = len(set(p.get('retailer', '') for p in items))
        retailer_counts[cn] = distinct_retailers

    at_2 = sum(1 for v in retailer_counts.values() if v >= 2)
    at_4 = sum(1 for v in retailer_counts.values() if v >= 4)
    at_6 = sum(1 for v in retailer_counts.values() if v >= 6)

    # Empty names
    empty_names = sum(1 for p in products if not (p.get('normalized_name') or '').strip())

    # Unit price coverage
    has_unit_price = sum(1 for p in products if p.get('unit_price') is not None)
    unit_price_coverage = round(has_unit_price / total * 100, 1) if total else 0

    # Category distribution
    cat_counter = Counter(p.get('category', 'Inconnu') for p in products)
    category_distribution = dict(cat_counter.most_common())

    # Price ratio analysis (for groups with 2+ retailers and valid prices)
    # Exclude groups where the min median price is below $2 — low-priced items
    # (cans, single-serve, small spice packets) naturally have high ratios
    # without being false merges (e.g. $0.33 vs $1.00 = 3x but plausible).
    _MIN_PRICE_FOR_RATIO = 2.0
    ratio_buckets = {'le_2x': 0, '2_3x': 0, '3_5x': 0, '5_10x': 0, 'gt_10x': 0}
    false_merge_candidates = []

    for cn, items in groups.items():
        # Group prices by (unit_type, retailer) for fair comparison.
        # Treat $/kg and $/L as equivalent (density ≈ 1.0 for most grocery items).
        by_unit_type = defaultdict(lambda: defaultdict(list))
        all_unit_types = set()
        for p in items:
            price = p.get('unit_price') or p.get('price')
            ut = p.get('unit_type', '$/unit')
            retailer = p.get('retailer', '')
            if price and price > 0 and retailer:
                # Merge $/kg and $/L into one comparable group
                compare_ut = '$/mass_vol' if ut in ('$/kg', '$/L') else ut
                by_unit_type[compare_ut][retailer].append(price)
                all_unit_types.add(ut)

        # Unit mismatch = has $/unit alongside $/kg or $/L (truly incompatible)
        has_measurable = any(ut in ('$/kg', '$/L') for ut in all_unit_types)
        has_unit = '$/unit' in all_unit_types
        has_unit_mismatch = has_measurable and has_unit

        # Compute ratio within EACH unit_type, take the worst
        best_ratio = 1.0
        best_min_p = 0
        best_max_p = 0
        best_retailer_count = 0

        for ut, retailer_prices in by_unit_type.items():
            if len(retailer_prices) < 2:
                continue

            median_prices = []
            for r, prices in retailer_prices.items():
                prices.sort()
                median_prices.append(prices[len(prices) // 2])

            min_p = min(median_prices)
            max_p = max(median_prices)
            if min_p <= 0 or min_p < _MIN_PRICE_FOR_RATIO:
                continue

            r = max_p / min_p
            if r > best_ratio:
                best_ratio = r
                best_min_p = min_p
                best_max_p = max_p
                best_retailer_count = len(retailer_prices)

        if best_ratio <= 1.0:
            continue

        ratio = best_ratio

        if ratio <= 2:
            ratio_buckets['le_2x'] += 1
        elif ratio <= 3:
            ratio_buckets['2_3x'] += 1
        elif ratio <= 5:
            ratio_buckets['3_5x'] += 1
        elif ratio <= 10:
            ratio_buckets['5_10x'] += 1
        else:
            ratio_buckets['gt_10x'] += 1

        # Track potential false merges (ratio > 3x)
        if ratio > 3:
            distinct_names = list(set(
                p.get('normalized_name', p.get('name', ''))
                for p in items
            ))
            price_range = f"${best_min_p:.2f} - ${best_max_p:.2f}"
            false_merge_candidates.append({
                'comparable_name': cn,
                'ratio': round(ratio, 1),
                'retailer_count': best_retailer_count,
                'distinct_names': distinct_names[:5],
                'price_range': price_range,
                'unit_types': sorted(all_unit_types),
                'has_unit_mismatch': has_unit_mismatch,
            })

    # Sort false merges by ratio descending, take top 15
    false_merge_candidates.sort(key=lambda x: x['ratio'], reverse=True)
    top_false_merges = false_merge_candidates[:15]

    # Precision estimate: fraction of multi-retailer groups with ratio <= 3x
    total_multi = sum(ratio_buckets.values())
    good_matches = ratio_buckets['le_2x'] + ratio_buckets['2_3x']
    precision_estimate = round(good_matches / total_multi * 100, 1) if total_multi else 0

    return {
        'total_products': total,
        'unique_comparable_names': unique_names,
        'files_loaded': files_loaded,
        'cross_retailer': {'at_2': at_2, 'at_4': at_4, 'at_6': at_6},
        'empty_names': empty_names,
        'unit_price_coverage': unit_price_coverage,
        'category_distribution': category_distribution,
        'price_ratio_buckets': ratio_buckets,
        'precision_estimate': precision_estimate,
        'top_false_merges': top_false_merges,
    }


@normalization_bp.route('/api/normalization/dates')
def normalization_dates():
    """List available dates for normalization data."""
    try:
        dates = _get_available_dates()
        return jsonify({'dates': dates})
    except Exception as e:
        logger.error(f"Error listing normalization dates: {e}")
        return jsonify({'error': str(e)}), 500


@normalization_bp.route('/api/normalization/metrics')
def normalization_metrics():
    """Normalization quality metrics (cached 5 minutes per date filter)."""
    date_filter = request.args.get('date', '')
    cache_key = date_filter or '__all__'

    now = time.time()
    if cache_key in _cache and _cache[cache_key]['data'] is not None and (now - _cache[cache_key]['timestamp']) < _CACHE_TTL:
        return jsonify(_cache[cache_key]['data'])

    try:
        products, files_loaded = _load_all_products(date_filter=date_filter or None)
        metrics = _compute_metrics(products, files_loaded)
        metrics['selected_date'] = date_filter or None
        _cache[cache_key] = {'data': metrics, 'timestamp': now}
        return jsonify(metrics)
    except Exception as e:
        logger.error(f"Error computing normalization metrics: {e}")
        return jsonify({'error': str(e)}), 500
