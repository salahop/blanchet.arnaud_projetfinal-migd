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

# Configuration — Railway/Render provide DATABASE_URL; Docker local uses individual vars
DATABASE_URL = os.getenv("DATABASE_URL")
DB_HOST = os.getenv("POSTGRES_HOST", "localhost")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "app_db")
DB_USER = os.getenv("POSTGRES_USER", "app_user")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD", "app_password")


def get_db_connection():
    """Get Database connection. Uses DATABASE_URL if available (Railway/Render),
    otherwise falls back to individual POSTGRES_* env vars (Docker local)."""
    try:
        if DATABASE_URL:
            conn = psycopg2.connect(DATABASE_URL)
        else:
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
        '454g'        -> (0.454, 'kg')  # grams converted to kg
        '150g'        -> (0.15, 'kg')   # grams converted to kg
        '100 g'       -> (0.1, 'kg')    # per-100g pricing (deli)
        'le 100 g'    -> (0.1, 'kg')    # per-100g pricing (deli)
        '1kg'         -> (1, 'kg')
        '2kg'         -> (2, 'kg')
        '12x355ml'    -> (4.26, 'L')    # multi-pack: total volume 12×355ml
        '24x355ml'    -> (8.52, 'L')    # multi-pack: total volume 24×355ml
        '6x341ml'     -> (2.046, 'L')   # multi-pack: total volume
        '12x330/355ml'-> (3.96, 'L')    # range variant with /
        '24/341-355 ml'-> (8.184, 'L')  # / as pack separator
        '750ml'       -> (0.75, 'L')    # milliliters converted to L
        '960ml'       -> (0.96, 'L')
        '1L'          -> (1, 'L')
        '2L'          -> (2, 'L')
        '1.75L'       -> (1.75, 'L')
    """
    if not qty_str:
        return None
    s = qty_str.strip().lower().replace(',', '.')

    # "unité" or "unités" or "un." or "un" alone
    if re.fullmatch(r'unit[ée]s?|un\.?', s):
        return (1, 'unité')

    # "N unité(s)" or "Nunité(s)" or "Nun." or "N un"
    m = re.match(r'(\d+(?:\.\d+)?)\s*(?:unit[ée]s?|un\.?)\b', s)
    if m:
        return (float(m.group(1)), 'unité')

    # Slash-separated: distinguish variant sizes from pack formats
    # "637/850 g" (ratio 0.75) → variant sizes → take max
    # "48/355 ml" (ratio 0.14) → pack × unit → leave for multi-pack regex
    slash_m = re.match(r'(\d[\d.]*)\s*/\s*(\d[\d.]*)(\s*(?:g|kg|ml|l)\b)', s)
    if slash_m:
        val1 = float(slash_m.group(1))
        val2 = float(slash_m.group(2))
        if val2 > 0 and val1 / val2 >= 0.3:
            # Similar magnitude → variant sizes, take max
            s = str(max(val1, val2)) + slash_m.group(3) + s[slash_m.end():]
        # else: pack format (e.g. 48/355ml) → skip, multi-pack regex below handles it

    # Multi-pack volume: "NxNNNml", "N x NNN ml", "12x330-355ml", "48/355ml" — total volume in L
    m = re.match(r'(\d+)\s*[x/]\s*([\d.]+)(?:[-/][\d.]+)?\s*m[lL]', s)
    if m:
        packs = float(m.group(1))
        ml_per = float(m.group(2))
        return (round(packs * ml_per / 1000, 4), 'L')

    # Multi-pack weight: "6/54g", "2x700g", "3x500 g" — total weight in kg
    m = re.match(r'(\d+)\s*[x/]\s*([\d.]+)\s*g(?:\b|$)', s)
    if m:
        packs = float(m.group(1))
        g_per = float(m.group(2))
        return (round(packs * g_per / 1000, 4), 'kg')

    # Pounds: "Nlb" or "N lb" or "N.Nlb"
    m = re.match(r'(\d+(?:\.\d+)?)\s*lb', s)
    if m:
        return (float(m.group(1)), 'lb')

    # Kilograms: "Nkg" or "N kg"
    m = re.match(r'(\d+(?:\.\d+)?)\s*kg', s)
    if m:
        return (float(m.group(1)), 'kg')

    # Grams — convert to kg for fair $/kg comparison
    # "100g" is per-100g deli pricing; others are product weights converted to kg
    m = re.search(r'(\d+(?:\.\d+)?)\s*g(?:\b|$)', s)
    if m:
        grams = float(m.group(1))
        if grams == 100:
            return (0.1, 'kg')  # per-100g pricing
        return (round(grams / 1000, 4), 'kg')

    # Liters: "NL" or "N L" — convert to L for fair $/L comparison
    m = re.match(r'(\d+(?:\.\d+)?)\s*l(?:\b|$)', s)
    if m:
        return (float(m.group(1)), 'L')

    # Milliliters: "Nml" or "N ml" — convert to L
    m = re.match(r'(\d+(?:\.\d+)?)\s*m[lL]', s)
    if m:
        ml = float(m.group(1))
        return (round(ml / 1000, 4), 'L')

    return None


UNIT_LABELS = {
    'unité': "l'unité",
    'lb': 'la lb',
    'kg': 'le kg',
    'L': 'le L',
}

# Compatible unit conversions: multiply count by factor to convert.
# kg↔L uses density ≈ 1.0 (valid for most grocery items: sauces, dairy, juice).
UNIT_CONVERSIONS = {
    ('lb', 'kg'): 0.453592,
    ('kg', 'lb'): 2.20462,
    ('kg', 'L'): 1.0,
    ('L', 'kg'): 1.0,
}


# Categories where items are sold as individual units (loaf, bag, box)
# even when quantity contains a weight — consumers compare per unit, not per kg.
PER_UNIT_CATEGORIES = {
    'Boulangerie et pâtisserie',
}

# Specific comparable_names where per-unit pricing makes more sense than $/kg.
# These are prepared/packaged foods sold as individual items despite having gram weights.
PER_UNIT_PRODUCTS = {
    'pizza', 'lasagne', 'repas', 'gateau', 'gaufre', 'frite',
    'galette', 'croquette', 'pate', 'quiche', 'tourtiere',
    'pot pie', 'burrito', 'calzone', 'panini',
    'aile de poulet', 'pain',
}


def enrich_with_unit_prices(prices):
    """Add unit_price, unit_label, unit_count to a list of price dicts.

    Determines the dominant unit_type and computes comparable unit prices.
    Compatible units (lb↔kg) are converted to the dominant unit.
    Entries with an incompatible unit_type are flagged with unit_mismatch=True.
    Categories in PER_UNIT_CATEGORIES always use per-unit pricing.
    """
    # Force per-unit for certain categories or specific product types
    force_unit = any(
        p.get('category') in PER_UNIT_CATEGORIES
        or p.get('comparable_name', '').lower() in PER_UNIT_PRODUCTS
        for p in prices
    )

    parsed = []
    for p in prices:
        if force_unit:
            parsed.append((1, 'unité'))
        else:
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
            p['unit_type'] = None
            continue

        count, unit_type = result
        if count <= 0:
            p['unit_price'] = p.get('price')
            p['unit_label'] = UNIT_LABELS.get(unit_type)
            p['unit_count'] = 1
            p['unit_mismatch'] = True
            p['unit_type'] = unit_type
            continue

        # Convert compatible units to dominant (lb↔kg, kg↔L)
        original_unit = unit_type
        if unit_type != dominant:
            conversion = UNIT_CONVERSIONS.get((unit_type, dominant))
            if conversion:
                count = round(count * conversion, 4)
                unit_type = dominant

        price = p.get('price') or 0
        p['unit_price'] = round(price / count, 2)
        p['unit_count'] = count
        is_mismatch = (unit_type != dominant)
        p['unit_label'] = UNIT_LABELS.get(original_unit if is_mismatch else dominant, dominant)
        p['unit_type'] = original_unit
        p['unit_mismatch'] = is_mismatch

    return prices


# Lightweight unit price plausibility bounds for API runtime checks.
# Maps (category, unit_label) → (min, max). unit_label uses UNIT_LABELS values.
UNIT_PRICE_PLAUSIBILITY = {
    ("Fruits et légumes", "le kg"): (0.20, 100.0),
    ("Fruits et légumes", "l'unité"): (0.15, 50.0),
    ("Viandes et volailles", "le kg"): (1.00, 150.0),
    ("Viandes et volailles", "la lb"): (0.50, 70.0),
    ("Viandes et volailles", "l'unité"): (0.30, 250.0),
    ("Boissons", "le L"): (0.10, 100.0),
    ("Boissons", "l'unité"): (0.15, 50.0),
    ("Produits laitiers et oeufs", "le kg"): (1.00, 100.0),
    ("Produits laitiers et oeufs", "le L"): (0.50, 35.0),
    ("Poissons et fruits de mer", "le kg"): (2.00, 200.0),
    ("Collations et confiseries", "l'unité"): (0.30, 35.0),
}


def check_unit_price_plausibility(price_dict):
    """Check if a price dict's unit_price is plausible for its category.

    Sets price_dict['anomaly_warning'] = True if implausible.
    Requires 'category', 'unit_price', 'unit_label' keys.
    """
    cat = price_dict.get('category')
    up = price_dict.get('unit_price')
    label = price_dict.get('unit_label')
    if not cat or up is None or not label:
        return
    bounds = UNIT_PRICE_PLAUSIBILITY.get((cat, label))
    if bounds and (up < bounds[0] or up > bounds[1]):
        price_dict['anomaly_warning'] = True
