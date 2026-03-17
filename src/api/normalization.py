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
from psycopg2.extras import RealDictCursor
from src.helpers import get_db_connection, parse_quantity
import json
import re
import time
import logging

logger = logging.getLogger(__name__)

normalization_bp = Blueprint('normalization', __name__)

# In-memory cache (5-minute TTL), keyed by date filter
_cache = {}
_CACHE_TTL = 300  # seconds

# Path to normalized output files (local only)
_NORMALIZED_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "normalized_output"


def _load_all_products(date_filter=None):
    """Load all products from normalized JSON files or database.

    Falls back to database if normalized files directory doesn't exist (production).
    Args:
        date_filter: Optional date string (e.g. '20260226') to load only that week's data.
    """
    # Try local files first
    norm_dir = _NORMALIZED_DIR
    if norm_dir.exists() and any(norm_dir.glob("*_normalized.json")):
        return _load_from_files(date_filter)

    # Fallback: load from database (production)
    return _load_from_db(date_filter)


def _load_from_files(date_filter=None):
    """Load products from local normalized JSON files."""
    products = []
    files_loaded = 0
    norm_dir = _NORMALIZED_DIR

    for f in sorted(norm_dir.glob("*_normalized.json")):
        if date_filter and date_filter not in f.name:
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


def _load_from_db(date_filter=None):
    """Load products from PostgreSQL database (production fallback)."""
    conn = get_db_connection()
    if not conn:
        return [], 0

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if date_filter:
                cur.execute("""
                    SELECT fp.name, fp.normalized_name, fp.quantity, fp.price,
                           fp.regular_price, fp.origin,
                           p.comparable_name, p.category,
                           r.name as retailer,
                           TO_CHAR(d.date, 'YYYYMMDD') as date_str
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    WHERE TO_CHAR(d.date, 'YYYYMMDD') = %s
                """, (date_filter,))
            else:
                cur.execute("""
                    SELECT fp.name, fp.normalized_name, fp.quantity, fp.price,
                           fp.regular_price, fp.origin,
                           p.comparable_name, p.category,
                           r.name as retailer,
                           TO_CHAR(d.date, 'YYYYMMDD') as date_str
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                """)
            rows = cur.fetchall()

        products = []
        for r in rows:
            # Compute unit price from quantity
            qty_parsed = parse_quantity(r.get('quantity'))
            unit_price = None
            unit_type = '$/unit'
            if r.get('price'):
                price = float(r['price'])
                if qty_parsed and qty_parsed[0] and qty_parsed[0] > 0:
                    unit_price = price / qty_parsed[0]
                    unit_map = {'kg': '$/kg', 'lb': '$/kg', 'L': '$/L', 'unité': '$/unit'}
                    unit_type = unit_map.get(qty_parsed[1], '$/unit')
                else:
                    unit_price = price

            products.append({
                'name': r['name'],
                'normalized_name': r['normalized_name'],
                'comparable_name': r['comparable_name'],
                'category': r['category'],
                'retailer': r['retailer'],
                'price': float(r['price']) if r.get('price') else None,
                'regular_price': float(r['regular_price']) if r.get('regular_price') else None,
                'unit_price': unit_price,
                'unit_type': unit_type,
                'quantity': r.get('quantity'),
                'origin': r.get('origin'),
            })

        # Count unique retailer-date combos as "files loaded"
        file_combos = set()
        for r in rows:
            file_combos.add(f"{r['retailer']}_{r['date_str']}")

        return products, len(file_combos)
    except Exception as e:
        logger.error(f"Error loading from DB: {e}")
        return [], 0
    finally:
        conn.close()


def _get_available_dates():
    """Get list of available dates from normalized files or database."""
    # Try local files first
    norm_dir = _NORMALIZED_DIR
    if norm_dir.exists() and any(norm_dir.glob("*_normalized.json")):
        dates = set()
        for f in norm_dir.glob("*_normalized.json"):
            match = re.search(r'_(\d{8})_normalized\.json$', f.name)
            if match:
                dates.add(match.group(1))
        return sorted(dates, reverse=True)

    # Fallback: database
    conn = get_db_connection()
    if not conn:
        return []
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT TO_CHAR(date, 'YYYYMMDD') as d FROM dim_date JOIN fact_price fp ON dim_date.date_id = fp.date_id ORDER BY d DESC")
            return [row[0] for row in cur.fetchall()]
    except Exception as e:
        logger.error(f"Error fetching dates from DB: {e}")
        return []
    finally:
        conn.close()


def _compute_metrics(products, files_loaded):
    """Compute normalization quality metrics from product list."""
    total = len(products)
    if total == 0:
        return {
            'total_products': 0,
            'unique_comparable_names': 0,
            'files_loaded': files_loaded,
            'cross_retailer_comparable': {'at_2': 0, 'at_3': 0, 'at_4': 0, 'at_5': 0, 'at_6': 0},
            'cross_retailer_normalized': {'at_2': 0, 'at_3': 0, 'at_4': 0, 'at_5': 0, 'at_6': 0},
            'unique_normalized_names': 0,
            'empty_names': 0,
            'unit_price_coverage': 0,
            'category_distribution': {},
            'price_ratio_buckets': {},
            'precision_estimate': 0,
            'top_false_merges': [],
        }

    # Group by comparable_name (taxonomy-level)
    groups = defaultdict(list)
    for p in products:
        cn = p.get('comparable_name', '')
        if cn:
            groups[cn].append(p)

    unique_names = len(groups)

    # Cross-retailer counts for comparable_name
    retailer_counts_comp = {}
    for cn, items in groups.items():
        distinct_retailers = len(set(p.get('retailer', '') for p in items))
        retailer_counts_comp[cn] = distinct_retailers

    comp_at_2 = sum(1 for v in retailer_counts_comp.values() if v >= 2)
    comp_at_3 = sum(1 for v in retailer_counts_comp.values() if v >= 3)
    comp_at_4 = sum(1 for v in retailer_counts_comp.values() if v >= 4)
    comp_at_5 = sum(1 for v in retailer_counts_comp.values() if v >= 5)
    comp_at_6 = sum(1 for v in retailer_counts_comp.values() if v >= 6)

    # Group by normalized_name (specific product-level)
    norm_groups = defaultdict(list)
    for p in products:
        nn = p.get('normalized_name', '')
        if nn:
            norm_groups[nn].append(p)

    unique_normalized = len(norm_groups)

    # Cross-retailer counts for normalized_name
    retailer_counts_norm = {}
    for nn, items in norm_groups.items():
        distinct_retailers = len(set(p.get('retailer', '') for p in items))
        retailer_counts_norm[nn] = distinct_retailers

    norm_at_2 = sum(1 for v in retailer_counts_norm.values() if v >= 2)
    norm_at_3 = sum(1 for v in retailer_counts_norm.values() if v >= 3)
    norm_at_4 = sum(1 for v in retailer_counts_norm.values() if v >= 4)
    norm_at_5 = sum(1 for v in retailer_counts_norm.values() if v >= 5)
    norm_at_6 = sum(1 for v in retailer_counts_norm.values() if v >= 6)

    # Empty names
    empty_names = sum(1 for p in products if not (p.get('normalized_name') or '').strip())

    # Unit price coverage
    has_unit_price = sum(1 for p in products if p.get('unit_price') is not None)
    unit_price_coverage = round(has_unit_price / total * 100, 1) if total else 0

    # Category distribution
    cat_counter = Counter(p.get('category', 'Inconnu') for p in products)
    category_distribution = dict(cat_counter.most_common())

    # Price ratio analysis using normalized_name groups (specific products).
    # Exclude groups where the min median price is below $2 — low-priced items
    # naturally have high ratios without being false merges.
    _MIN_PRICE_FOR_RATIO = 2.0
    ratio_buckets = {'le_2x': 0, '2_3x': 0, '3_5x': 0, '5_10x': 0, 'gt_10x': 0}
    false_merge_candidates = []

    for nn, items in norm_groups.items():
        # Group prices by (unit_type, retailer) for fair comparison.
        # Treat $/kg and $/L as equivalent (density ≈ 1.0 for most grocery items).
        by_unit_type = defaultdict(lambda: defaultdict(list))
        all_unit_types = set()
        for p in items:
            price = p.get('unit_price') or p.get('price')
            ut = p.get('unit_type', '$/unit')
            retailer = p.get('retailer', '')
            if price and price > 0 and retailer:
                compare_ut = '$/mass_vol' if ut in ('$/kg', '$/L') else ut
                by_unit_type[compare_ut][retailer].append(price)
                all_unit_types.add(ut)

        has_measurable = any(ut in ('$/kg', '$/L') for ut in all_unit_types)
        has_unit = '$/unit' in all_unit_types
        has_unit_mismatch = has_measurable and has_unit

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

        if ratio > 3:
            price_range = f"${best_min_p:.2f} - ${best_max_p:.2f}"
            false_merge_candidates.append({
                'comparable_name': nn,
                'ratio': round(ratio, 1),
                'retailer_count': best_retailer_count,
                'distinct_names': [nn],
                'price_range': price_range,
                'unit_types': sorted(all_unit_types),
                'has_unit_mismatch': has_unit_mismatch,
            })

    false_merge_candidates.sort(key=lambda x: x['ratio'], reverse=True)
    top_false_merges = false_merge_candidates[:15]

    # Precision estimate: fraction of multi-retailer normalized_name groups with ratio <= 3x
    total_multi = sum(ratio_buckets.values())
    good_matches = ratio_buckets['le_2x'] + ratio_buckets['2_3x']
    precision_estimate = round(good_matches / total_multi * 100, 1) if total_multi else 0

    return {
        'total_products': total,
        'unique_comparable_names': unique_names,
        'unique_normalized_names': unique_normalized,
        'files_loaded': files_loaded,
        'cross_retailer_comparable': {
            'at_2': comp_at_2, 'at_3': comp_at_3, 'at_4': comp_at_4,
            'at_5': comp_at_5, 'at_6': comp_at_6,
        },
        'cross_retailer_normalized': {
            'at_2': norm_at_2, 'at_3': norm_at_3, 'at_4': norm_at_4,
            'at_5': norm_at_5, 'at_6': norm_at_6,
        },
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
