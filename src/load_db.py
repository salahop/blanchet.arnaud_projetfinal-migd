#!/usr/bin/env python3
"""
Load normalized product data and economic indicators into PostgreSQL.

Incremental: only processes new or modified normalized files (tracked via SHA-256
hash in _load_metadata table). Unchanged files are skipped automatically.

Reads from:
  - data/normalized_output/*_normalized.json  (product data)
  - data/economic_indicators/statcan_indicators.json  (economic indicators)

Usage:
  python src/load_db.py              # Incremental load (new/modified files only)
  python src/load_db.py --reset      # Drop and recreate all tables, then full load
"""

import argparse
import hashlib
import json
import logging
import os
from datetime import datetime
from pathlib import Path

import re

import psycopg2
from psycopg2.extras import execute_values

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Safety net: filter non-product entries at load time
_NON_PRODUCT_RE = [
    re.compile(r'\bpoints?\b.*\b(valeur|prime|moi)\b', re.IGNORECASE),
    re.compile(r'\b(concours|contest)\b', re.IGNORECASE),
    re.compile(r'\bcoupons?\b.*\b(appli|points?)\b', re.IGNORECASE),
]
_GENERIC_CATEGORY_RE = [
    re.compile(r'^produits?\s+de\s+nettoyage$', re.IGNORECASE),
    re.compile(r'^produits?\s+d[\'\u2019]hygi[eè]ne', re.IGNORECASE),
    re.compile(r'^produits?\s+pour\s+b[eé]b[eé]s?$', re.IGNORECASE),
    re.compile(r'^produits?\s+surgel[eé]s?$', re.IGNORECASE),
    re.compile(r'^produits?\s+de\s+boulangerie(\s+surgel[eé]s?)?$', re.IGNORECASE),
    re.compile(r'^nourriture pour animaux$', re.IGNORECASE),
    re.compile(r'^(l[eé]gumes|fruits)\s+de\s+saison', re.IGNORECASE),
    re.compile(r'^viandes?\s+surgel[eé]e?s?$', re.IGNORECASE),
    re.compile(r'^plats?\s+pr[eé]par[eé]s?\s+surgel[eé]s?$', re.IGNORECASE),
    # Additional Metro page 5 hallucination patterns
    re.compile(r'^conserves?\s+de\s+(l[eé]gumes?|fruits?)$', re.IGNORECASE),
    re.compile(r'^jus\s+de\s+fruits?$', re.IGNORECASE),
    re.compile(r'^boissons?\s+gazeuses?$', re.IGNORECASE),
    re.compile(r'^eau\s+en\s+bouteilles?$', re.IGNORECASE),
    re.compile(r'^(chips?|croustilles?)\s+(et|ou)\s+(croustilles?|chips?)$', re.IGNORECASE),
    re.compile(r'^(chocolats?|bonbons?)\s+(et|ou)\s+(bonbons?|chocolats?)$', re.IGNORECASE),
    re.compile(r'^(glaces?|sorbets?)\s+(et|ou)\s+(sorbets?|glaces?)$', re.IGNORECASE),
    re.compile(r'^biscuits?\s+sucr[eé]e?s?\s+(et|ou)\s+sal[eé]e?s?$', re.IGNORECASE),
    re.compile(r'^[eé]pices?\s+et\s+assaisonnements?$', re.IGNORECASE),
    re.compile(r'^c[eé]r[eé]ales?\s+froides?$', re.IGNORECASE),
    re.compile(r'^huiles?\s+v[eé]g[eé]tales?$', re.IGNORECASE),
    re.compile(r'^vinaigres?$', re.IGNORECASE),
    re.compile(r'^condiments?$', re.IGNORECASE),
    re.compile(r'^sauces?\s+tomates?$', re.IGNORECASE),
    re.compile(r'^soupes?\s+en\s+conserve$', re.IGNORECASE),
    re.compile(r'^fromages?\s+fins?$', re.IGNORECASE),
]
_MAX_GROCERY_PRICE = 500


def _is_non_product(name, price):
    """Return True if this entry should not be loaded into the DB."""
    for pat in _NON_PRODUCT_RE:
        if pat.search(name):
            return True
    for pat in _GENERIC_CATEGORY_RE:
        if pat.search(name):
            return True
    if price is not None and price > _MAX_GROCERY_PRICE:
        return True
    return False

BASE_DIR = Path(__file__).resolve().parent.parent
NORMALIZED_DIR = BASE_DIR / "data" / "normalized_output"
INDICATORS_FILE = BASE_DIR / "data" / "economic_indicators" / "statcan_indicators.json"

# ── Schema ──────────────────────────────────────────────────

SCHEMA_SQL = """
-- Dimensions
CREATE TABLE IF NOT EXISTS dim_retailer (
    retailer_id SERIAL PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_id SERIAL PRIMARY KEY,
    date DATE UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_id SERIAL PRIMARY KEY,
    comparable_name TEXT NOT NULL,
    category TEXT NOT NULL,
    UNIQUE(comparable_name, category)
);

-- Facts: one row per product occurrence in a flyer
CREATE TABLE IF NOT EXISTS fact_price (
    id SERIAL PRIMARY KEY,
    product_id INT REFERENCES dim_product(product_id),
    retailer_id INT REFERENCES dim_retailer(retailer_id),
    date_id INT REFERENCES dim_date(date_id),
    name TEXT,
    normalized_name TEXT,
    origin TEXT,
    quantity TEXT,
    price NUMERIC(10,2),
    regular_price NUMERIC(10,2),
    unit_price NUMERIC(10,4),
    unit_type TEXT,
    page INT,
    is_price_suspect BOOLEAN DEFAULT FALSE,
    loaded_at TIMESTAMP DEFAULT NOW()
);

-- Economic indicators
CREATE TABLE IF NOT EXISTS fact_economic_indicators (
    id SERIAL PRIMARY KEY,
    indicator_name TEXT NOT NULL,
    value NUMERIC(20,4) NOT NULL,
    date_id INT REFERENCES dim_date(date_id),
    UNIQUE(indicator_name, date_id)
);

-- File load tracking (for incremental loading)
CREATE TABLE IF NOT EXISTS _load_metadata (
    filename TEXT PRIMARY KEY,
    file_hash TEXT NOT NULL,
    retailer TEXT NOT NULL,
    date TEXT NOT NULL,
    rows_loaded INT DEFAULT 0,
    loaded_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_fact_price_retailer ON fact_price(retailer_id);
CREATE INDEX IF NOT EXISTS idx_fact_price_date ON fact_price(date_id);
CREATE INDEX IF NOT EXISTS idx_fact_price_product ON fact_price(product_id);
CREATE INDEX IF NOT EXISTS idx_fact_price_retailer_date ON fact_price(retailer_id, date_id);
CREATE INDEX IF NOT EXISTS idx_dim_product_comparable ON dim_product(comparable_name);

-- Migration: add is_price_suspect column if missing (for existing DBs)
DO $$ BEGIN
    ALTER TABLE fact_price ADD COLUMN is_price_suspect BOOLEAN DEFAULT FALSE;
EXCEPTION WHEN duplicate_column THEN NULL;
END $$;

-- Feedback: survey responses (NOT in DROP_SQL — user data is irrecoverable)
CREATE TABLE IF NOT EXISTS feedback_survey (
    id SERIAL PRIMARY KEY,
    rating_aubaines SMALLINT CHECK (rating_aubaines BETWEEN 1 AND 5),
    rating_comparateur SMALLINT CHECK (rating_comparateur BETWEEN 1 AND 5),
    rating_panier SMALLINT CHECK (rating_panier BETWEEN 1 AND 5),
    rating_tendances SMALLINT CHECK (rating_tendances BETWEEN 1 AND 5),
    rating_calendrier SMALLINT CHECK (rating_calendrier BETWEEN 1 AND 5),
    rating_explorer SMALLINT CHECK (rating_explorer BETWEEN 1 AND 5),
    rating_monmart SMALLINT CHECK (rating_monmart BETWEEN 1 AND 5),
    overall_rating SMALLINT CHECK (overall_rating BETWEEN 1 AND 5),
    comment TEXT,
    submitted_at TIMESTAMP DEFAULT NOW()
);

-- Feedback: deal flag reports (NOT in DROP_SQL — user data is irrecoverable)
CREATE TABLE IF NOT EXISTS feedback_deal_flags (
    id SERIAL PRIMARY KEY,
    product_name TEXT NOT NULL,
    retailer TEXT NOT NULL,
    reported_price NUMERIC(10,2),
    issue_type TEXT NOT NULL,
    description TEXT,
    deal_date TEXT,
    flagged_at TIMESTAMP DEFAULT NOW(),
    resolved BOOLEAN DEFAULT FALSE,
    resolution_note TEXT
);
CREATE INDEX IF NOT EXISTS idx_deal_flags_resolved ON feedback_deal_flags(resolved);
"""

DROP_SQL = """
DROP TABLE IF EXISTS _load_metadata CASCADE;
DROP TABLE IF EXISTS fact_price CASCADE;
DROP TABLE IF EXISTS fact_economic_indicators CASCADE;
DROP TABLE IF EXISTS dim_product CASCADE;
DROP TABLE IF EXISTS dim_date CASCADE;
DROP TABLE IF EXISTS dim_retailer CASCADE;
"""


def get_connection():
    """Connect using DATABASE_URL if available (Railway/Render), else individual vars."""
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return psycopg2.connect(database_url)
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "app_db"),
        user=os.getenv("POSTGRES_USER", "app_user"),
        password=os.getenv("POSTGRES_PASSWORD", "app_password"),
    )


def get_production_connection():
    """Connect to production DB (Railway/Render). Returns None if not configured."""
    url = os.getenv("PRODUCTION_DATABASE_URL")
    if not url:
        return None
    try:
        return psycopg2.connect(url)
    except Exception as e:
        logger.error(f"Production DB connection failed: {e}")
        return None


def create_schema(conn, reset=False):
    with conn.cursor() as cur:
        if reset:
            logger.info("Dropping all tables...")
            cur.execute(DROP_SQL)
        logger.info("Creating schema...")
        cur.execute(SCHEMA_SQL)
    conn.commit()


def _file_hash(filepath):
    """Compute SHA-256 hash of a file."""
    h = hashlib.sha256()
    h.update(filepath.read_bytes())
    return h.hexdigest()


def _get_loaded_hashes(cur):
    """Load existing file metadata from DB."""
    cur.execute("SELECT filename, file_hash FROM _load_metadata")
    return {row[0]: row[1] for row in cur.fetchall()}


def _ensure_retailer(cur, retailer, cache):
    if retailer not in cache:
        cur.execute(
            "INSERT INTO dim_retailer (name) VALUES (%s) ON CONFLICT (name) DO NOTHING RETURNING retailer_id",
            (retailer,),
        )
        row = cur.fetchone()
        if row:
            cache[retailer] = row[0]
        else:
            cur.execute("SELECT retailer_id FROM dim_retailer WHERE name = %s", (retailer,))
            cache[retailer] = cur.fetchone()[0]
    return cache[retailer]


def _ensure_date(cur, date_str, cache):
    if date_str not in cache:
        date_obj = datetime.strptime(date_str, "%Y%m%d").date()
        cur.execute(
            "INSERT INTO dim_date (date) VALUES (%s) ON CONFLICT (date) DO NOTHING RETURNING date_id",
            (date_obj,),
        )
        row = cur.fetchone()
        if row:
            cache[date_str] = row[0]
        else:
            cur.execute("SELECT date_id FROM dim_date WHERE date = %s", (date_obj,))
            cache[date_str] = cur.fetchone()[0]
    return cache[date_str]


def _ensure_product(cur, comparable, category, cache):
    key = (comparable, category)
    if key not in cache:
        cur.execute(
            "INSERT INTO dim_product (comparable_name, category) VALUES (%s, %s) "
            "ON CONFLICT (comparable_name, category) DO NOTHING RETURNING product_id",
            (comparable, category),
        )
        row = cur.fetchone()
        if row:
            cache[key] = row[0]
        else:
            cur.execute(
                "SELECT product_id FROM dim_product WHERE comparable_name = %s AND category = %s",
                (comparable, category),
            )
            cache[key] = cur.fetchone()[0]
    return cache[key]


def load_products(conn):
    """Load normalized JSON files into PostgreSQL (incremental — only new/modified files)."""
    files = sorted(NORMALIZED_DIR.glob("*_normalized.json"))
    if not files:
        logger.warning(f"No normalized files found in {NORMALIZED_DIR}")
        return 0, 0, 0

    # Caches for dimension lookups
    retailer_cache = {}
    date_cache = {}
    product_cache = {}

    total_inserted = 0
    files_new = 0
    files_updated = 0
    files_skipped = 0

    with conn.cursor() as cur:
        # Pre-load dimension caches
        cur.execute("SELECT retailer_id, name FROM dim_retailer")
        for row in cur.fetchall():
            retailer_cache[row[1]] = row[0]

        cur.execute("SELECT date_id, date FROM dim_date")
        for row in cur.fetchall():
            date_cache[str(row[1])] = row[0]

        cur.execute("SELECT product_id, comparable_name, category FROM dim_product")
        for row in cur.fetchall():
            product_cache[(row[1], row[2])] = row[0]

        # Load existing file hashes
        loaded_hashes = _get_loaded_hashes(cur)

        for filepath in files:
            filename = filepath.name
            current_hash = _file_hash(filepath)

            # Skip unchanged files
            if filename in loaded_hashes and loaded_hashes[filename] == current_hash:
                files_skipped += 1
                continue

            try:
                data = json.loads(filepath.read_text(encoding="utf-8"))
            except Exception as e:
                logger.error(f"Error reading {filename}: {e}")
                continue

            retailer = data.get("retailer", "")
            date_str = data.get("date", "")
            products = data.get("products", [])

            if not retailer or not date_str or not products:
                continue

            is_update = filename in loaded_hashes
            if is_update:
                files_updated += 1
                logger.info(f"  {filename}: modified — replacing data")
            else:
                files_new += 1
                logger.info(f"  {filename}: new file")

            retailer_id = _ensure_retailer(cur, retailer, retailer_cache)
            date_id = _ensure_date(cur, date_str, date_cache)

            # Delete old rows for this retailer+date (safe for both new and updated files)
            cur.execute(
                "DELETE FROM fact_price WHERE retailer_id = %s AND date_id = %s",
                (retailer_id, date_id),
            )

            # Prepare and insert fact rows
            fact_rows = []
            n_filtered = 0
            for p in products:
                comparable = p.get("comparable_name", "")
                category = p.get("category", "Autre")
                if not comparable:
                    continue

                # Safety net: skip non-product entries
                name = p.get("name", "")
                price = p.get("price")
                if _is_non_product(name, price):
                    n_filtered += 1
                    continue

                product_id = _ensure_product(cur, comparable, category, product_cache)

                fact_rows.append((
                    product_id,
                    retailer_id,
                    date_id,
                    p.get("name"),
                    p.get("normalized_name"),
                    p.get("origin"),
                    p.get("quantity"),
                    p.get("price"),
                    p.get("regular_price"),
                    p.get("unit_price"),
                    p.get("unit_type"),
                    p.get("page"),
                    bool(p.get("_price_suspect")),
                ))

            if fact_rows:
                execute_values(
                    cur,
                    """INSERT INTO fact_price
                       (product_id, retailer_id, date_id, name, normalized_name,
                        origin, quantity, price, regular_price, unit_price,
                        unit_type, page, is_price_suspect)
                       VALUES %s""",
                    fact_rows,
                )
                total_inserted += len(fact_rows)

            # Record file hash in metadata
            cur.execute(
                """INSERT INTO _load_metadata (filename, file_hash, retailer, date, rows_loaded, loaded_at)
                   VALUES (%s, %s, %s, %s, %s, NOW())
                   ON CONFLICT (filename) DO UPDATE
                   SET file_hash = EXCLUDED.file_hash,
                       rows_loaded = EXCLUDED.rows_loaded,
                       loaded_at = NOW()""",
                (filename, current_hash, retailer, date_str, len(fact_rows)),
            )

            if n_filtered:
                logger.info(f"    -> {n_filtered} non-product entries filtered")
            logger.info(f"    -> {len(fact_rows)} products loaded")

    conn.commit()

    if files_skipped:
        logger.info(f"  Skipped {files_skipped} unchanged files")

    # Clean up orphaned dimension rows (left over from previous normalizations)
    if files_new or files_updated:
        with conn.cursor() as cur:
            cur.execute("""
                DELETE FROM dim_product
                WHERE product_id NOT IN (SELECT DISTINCT product_id FROM fact_price)
            """)
            orphaned = cur.rowcount
            if orphaned:
                logger.info(f"  Cleaned up {orphaned} orphaned dim_product rows")
        conn.commit()

    return total_inserted, files_new, files_updated


def load_economic_indicators(conn):
    """Load economic indicators from JSON into PostgreSQL."""
    if not INDICATORS_FILE.exists():
        logger.warning(f"Economic indicators file not found: {INDICATORS_FILE}")
        return 0

    try:
        indicators = json.loads(INDICATORS_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error(f"Error reading indicators: {e}")
        return 0

    if not indicators:
        return 0

    total = 0
    with conn.cursor() as cur:
        # Load date cache
        date_cache = {}
        cur.execute("SELECT date_id, date FROM dim_date")
        for row in cur.fetchall():
            date_cache[str(row[1])] = row[0]

        for item in indicators:
            date_str = item.get("date", "")  # Format: "2025-01-01"
            indicator = item.get("indicator", "")
            value = item.get("value")

            if not date_str or not indicator or value is None:
                continue

            # Parse date (StatCan format: YYYY-MM-01)
            try:
                date_obj = datetime.strptime(date_str[:10], "%Y-%m-%d").date()
            except ValueError:
                continue

            date_key = str(date_obj)
            if date_key not in date_cache:
                cur.execute(
                    "INSERT INTO dim_date (date) VALUES (%s) ON CONFLICT (date) DO NOTHING RETURNING date_id",
                    (date_obj,),
                )
                row = cur.fetchone()
                if row:
                    date_cache[date_key] = row[0]
                else:
                    cur.execute("SELECT date_id FROM dim_date WHERE date = %s", (date_obj,))
                    date_cache[date_key] = cur.fetchone()[0]

            cur.execute(
                """INSERT INTO fact_economic_indicators (indicator_name, value, date_id)
                   VALUES (%s, %s, %s)
                   ON CONFLICT (indicator_name, date_id) DO UPDATE SET value = EXCLUDED.value""",
                (indicator, value, date_cache[date_key]),
            )
            total += 1

    conn.commit()
    return total


def main():
    parser = argparse.ArgumentParser(description="Load data into PostgreSQL")
    parser.add_argument("--reset", action="store_true", help="Drop and recreate all tables")
    args = parser.parse_args()

    conn = get_connection()
    try:
        create_schema(conn, reset=args.reset)

        print("=" * 50)
        print("  DATABASE LOADER")
        print("=" * 50)
        print()

        # Load products (incremental)
        print("Loading products from normalized output...")
        n_products, n_new, n_updated = load_products(conn)
        print(f"  -> {n_products} product rows loaded ({n_new} new files, {n_updated} updated)")
        print()

        # Load economic indicators
        print("Loading economic indicators...")
        n_indicators = load_economic_indicators(conn)
        print(f"  -> {n_indicators} indicator rows loaded")
        print()

        # Summary
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM dim_retailer")
            n_retailers = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM dim_date")
            n_dates = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM dim_product")
            n_dim_products = cur.fetchone()[0]

        print("Summary:")
        print(f"  Retailers: {n_retailers}")
        print(f"  Dates: {n_dates}")
        print(f"  Unique products (comparable): {n_dim_products}")
        print(f"  Price records: {n_products}")
        print(f"  Economic indicators: {n_indicators}")
        print()
        print("Done (local).")

    finally:
        conn.close()

    # Also load into production DB if configured
    prod_conn = get_production_connection()
    if prod_conn:
        try:
            print()
            print("=" * 50)
            print("  PRODUCTION DATABASE LOADER")
            print("=" * 50)
            print()

            create_schema(prod_conn, reset=args.reset)

            print("Loading products into production...")
            n_products, n_new, n_updated = load_products(prod_conn)
            print(f"  -> {n_products} product rows loaded ({n_new} new files, {n_updated} updated)")

            print("Loading economic indicators into production...")
            n_indicators = load_economic_indicators(prod_conn)
            print(f"  -> {n_indicators} indicator rows loaded")

            print()
            print("Done (production).")
        except Exception as e:
            logger.error(f"Production load failed: {e}")
            print(f"  ERROR: Production load failed: {e}")
        finally:
            prod_conn.close()
    else:
        logger.info("No PRODUCTION_DATABASE_URL set — skipping production load.")


if __name__ == "__main__":
    main()
