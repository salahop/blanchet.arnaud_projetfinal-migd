#!/usr/bin/env python3
"""
Shared helpers for the visualization service.

Used by both API routes (src/api/routes.py) and frontend routes (src/frontend/routes.py).
"""

import psycopg2
from psycopg2.extras import RealDictCursor
from collections import Counter
import os
import re
import logging

logger = logging.getLogger(__name__)

# Configuration
DB_HOST = os.getenv("POSTGRES_HOST", "localhost")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "app_db")
DB_USER = os.getenv("POSTGRES_USER", "app_user")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD", "app_password")


def get_db_connection():
    """Get Database connection"""
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )
        return conn
    except Exception as e:
        logger.error(f"Postgres connection failed: {e}")
        return None


def parse_quantity(qty_str):
    """Parse a quantity string into (count, unit_type).

    Returns (count, unit_type) where unit_type is one of:
    'unité', 'lb', 'kg', 'L', or None if unparseable.
    count is the numeric amount in the base unit.

    Examples:
        'unité'       -> (1, 'unité')
        '6 unité'     -> (6, 'unité')
        '5unité'      -> (5, 'unité')
        '1lb'         -> (1, 'lb')
        '3lb'         -> (3, 'lb')
        '454g'        -> (1, 'unité')   # product weight = 1 unit
        '150g'        -> (1, 'unité')   # product weight = 1 unit
        '100 g'       -> (0.1, 'kg')    # per-100g pricing (deli)
        'le 100 g'    -> (0.1, 'kg')    # per-100g pricing (deli)
        '1kg'         -> (1, 'kg')
        '2kg'         -> (2, 'kg')
        '12x355ml'    -> (12, 'unité')
        '750ml'       -> (0.75, 'L')
        '1L'          -> (1, 'L')
        '2L'          -> (2, 'L')
    """
    if not qty_str:
        return None
    s = qty_str.strip().lower().replace(',', '.')

    # "unité" or "unités" alone
    if re.fullmatch(r'unit[ée]s?', s):
        return (1, 'unité')

    # "N unité(s)" or "Nunité(s)"
    m = re.match(r'(\d+(?:\.\d+)?)\s*unit[ée]s?', s)
    if m:
        return (float(m.group(1)), 'unité')

    # Multi-pack: "NxNNNml", "N x NNN ml", "12x330-355ml" — treat as N units
    m = re.match(r'(\d+)\s*x\s*[\d.]+(?:-[\d.]+)?\s*m[lL]', s)
    if m:
        return (float(m.group(1)), 'unité')

    # Pounds: "Nlb" or "N lb" or "N.Nlb"
    m = re.match(r'(\d+(?:\.\d+)?)\s*lb', s)
    if m:
        return (float(m.group(1)), 'lb')

    # Kilograms: "Nkg" or "N kg"
    m = re.match(r'(\d+(?:\.\d+)?)\s*kg', s)
    if m:
        return (float(m.group(1)), 'kg')

    # Grams — only "100g", "100 g", "le 100 g" are per-100g pricing (deli/charcuterie)
    # All other gram values (150g, 200g, 454g, etc.) are product weights = 1 unit
    m = re.search(r'(\d+(?:\.\d+)?)\s*g(?:\b|$)', s)
    if m:
        grams = float(m.group(1))
        if grams == 100:
            return (0.1, 'kg')  # per-100g pricing
        return (1, 'unité')  # product weight = sold per unit

    # Liters: "NL" or "N L" — product size = 1 unit
    m = re.match(r'(\d+(?:\.\d+)?)\s*l(?:\b|$)', s)
    if m:
        return (1, 'unité')

    # Milliliters: "Nml" or "N ml" — product size = 1 unit
    m = re.match(r'(\d+(?:\.\d+)?)\s*m[lL]', s)
    if m:
        return (1, 'unité')

    return None


UNIT_LABELS = {
    'unité': "l'unité",
    'lb': 'la lb',
    'kg': 'le kg',
    'L': 'le L',
}


def enrich_with_unit_prices(prices):
    """Add unit_price, unit_label, unit_count to a list of price dicts.

    Determines the dominant unit_type and computes comparable unit prices.
    Entries with a different unit_type are flagged with unit_mismatch=True.
    """
    parsed = []
    for p in prices:
        result = parse_quantity(p.get('quantity'))
        parsed.append(result)

    # Determine dominant unit type
    unit_types = [r[1] for r in parsed if r is not None]
    if not unit_types:
        return prices

    dominant = Counter(unit_types).most_common(1)[0][0]

    for p, result in zip(prices, parsed):
        if result is None:
            p['unit_price'] = p.get('price')
            p['unit_label'] = None
            p['unit_count'] = 1
            p['unit_mismatch'] = True
            continue

        count, unit_type = result
        if count <= 0:
            p['unit_price'] = p.get('price')
            p['unit_label'] = UNIT_LABELS.get(unit_type)
            p['unit_count'] = 1
            p['unit_mismatch'] = True
            continue

        price = p.get('price') or 0
        p['unit_price'] = round(price / count, 2)
        p['unit_count'] = count if unit_type == 'unité' else count
        p['unit_label'] = UNIT_LABELS.get(unit_type, unit_type)
        p['unit_mismatch'] = (unit_type != dominant)

    return prices
