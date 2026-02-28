#!/usr/bin/env python3
"""
Load normalized product data and economic indicators into PostgreSQL.

Reads from:
  - data/normalized_output/*_normalized.json  (product data)
  - data/economic_indicators/statcan_indicators.json  (economic indicators)

Usage:
  python src/load_db.py              # Load all data (create tables if missing)
  python src/load_db.py --reset      # Drop and recreate all tables, then load
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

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
    page INT,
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

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_fact_price_retailer ON fact_price(retailer_id);
CREATE INDEX IF NOT EXISTS idx_fact_price_date ON fact_price(date_id);
CREATE INDEX IF NOT EXISTS idx_fact_price_product ON fact_price(product_id);
CREATE INDEX IF NOT EXISTS idx_dim_product_comparable ON dim_product(comparable_name);
"""

DROP_SQL = """
DROP TABLE IF EXISTS fact_price CASCADE;
DROP TABLE IF EXISTS fact_economic_indicators CASCADE;
DROP TABLE IF EXISTS dim_product CASCADE;
DROP TABLE IF EXISTS dim_date CASCADE;
DROP TABLE IF EXISTS dim_retailer CASCADE;
"""


def get_connection():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "app_db"),
        user=os.getenv("POSTGRES_USER", "app_user"),
        password=os.getenv("POSTGRES_PASSWORD", "app_password"),
    )


def create_schema(conn, reset=False):
    with conn.cursor() as cur:
        if reset:
            logger.info("Dropping all tables...")
            cur.execute(DROP_SQL)
        logger.info("Creating schema...")
        cur.execute(SCHEMA_SQL)
    conn.commit()


def load_products(conn):
    """Load all normalized JSON files into PostgreSQL."""
    files = sorted(NORMALIZED_DIR.glob("*_normalized.json"))
    if not files:
        logger.warning(f"No normalized files found in {NORMALIZED_DIR}")
        return 0

    # Caches for dimension lookups (avoid repeated queries)
    retailer_cache = {}  # name -> retailer_id
    date_cache = {}      # date_str -> date_id
    product_cache = {}   # (comparable_name, category) -> product_id

    total_inserted = 0

    with conn.cursor() as cur:
        # Pre-load existing dimension data
        cur.execute("SELECT retailer_id, name FROM dim_retailer")
        for row in cur.fetchall():
            retailer_cache[row[1]] = row[0]

        cur.execute("SELECT date_id, date FROM dim_date")
        for row in cur.fetchall():
            date_cache[str(row[1])] = row[0]

        cur.execute("SELECT product_id, comparable_name, category FROM dim_product")
        for row in cur.fetchall():
            product_cache[(row[1], row[2])] = row[0]

        # Clear existing price data (full reload)
        cur.execute("DELETE FROM fact_price")

        for filepath in files:
            try:
                data = json.loads(filepath.read_text(encoding="utf-8"))
            except Exception as e:
                logger.error(f"Error reading {filepath.name}: {e}")
                continue

            retailer = data.get("retailer", "")
            date_str = data.get("date", "")
            products = data.get("products", [])

            if not retailer or not date_str or not products:
                continue

            # Ensure retailer exists
            if retailer not in retailer_cache:
                cur.execute(
                    "INSERT INTO dim_retailer (name) VALUES (%s) ON CONFLICT (name) DO NOTHING RETURNING retailer_id",
                    (retailer,),
                )
                row = cur.fetchone()
                if row:
                    retailer_cache[retailer] = row[0]
                else:
                    cur.execute("SELECT retailer_id FROM dim_retailer WHERE name = %s", (retailer,))
                    retailer_cache[retailer] = cur.fetchone()[0]

            # Ensure date exists (convert YYYYMMDD to DATE)
            if date_str not in date_cache:
                date_obj = datetime.strptime(date_str, "%Y%m%d").date()
                cur.execute(
                    "INSERT INTO dim_date (date) VALUES (%s) ON CONFLICT (date) DO NOTHING RETURNING date_id",
                    (date_obj,),
                )
                row = cur.fetchone()
                if row:
                    date_cache[date_str] = row[0]
                else:
                    cur.execute("SELECT date_id FROM dim_date WHERE date = %s", (date_obj,))
                    date_cache[date_str] = cur.fetchone()[0]

            retailer_id = retailer_cache[retailer]
            date_id = date_cache[date_str]

            # Prepare fact rows
            fact_rows = []
            for p in products:
                comparable = p.get("comparable_name", "")
                category = p.get("category", "Autre")
                if not comparable:
                    continue

                # Ensure product dimension exists
                key = (comparable, category)
                if key not in product_cache:
                    cur.execute(
                        "INSERT INTO dim_product (comparable_name, category) VALUES (%s, %s) "
                        "ON CONFLICT (comparable_name, category) DO NOTHING RETURNING product_id",
                        (comparable, category),
                    )
                    row = cur.fetchone()
                    if row:
                        product_cache[key] = row[0]
                    else:
                        cur.execute(
                            "SELECT product_id FROM dim_product WHERE comparable_name = %s AND category = %s",
                            (comparable, category),
                        )
                        product_cache[key] = cur.fetchone()[0]

                fact_rows.append((
                    product_cache[key],
                    retailer_id,
                    date_id,
                    p.get("name"),
                    p.get("normalized_name"),
                    p.get("origin"),
                    p.get("quantity"),
                    p.get("price"),
                    p.get("regular_price"),
                    p.get("page"),
                ))

            if fact_rows:
                execute_values(
                    cur,
                    """INSERT INTO fact_price
                       (product_id, retailer_id, date_id, name, normalized_name,
                        origin, quantity, price, regular_price, page)
                       VALUES %s""",
                    fact_rows,
                )
                total_inserted += len(fact_rows)

            logger.info(f"  {filepath.name}: {len(fact_rows)} products")

    conn.commit()
    return total_inserted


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

        # Clear existing indicators
        cur.execute("DELETE FROM fact_economic_indicators")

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

        # Load products
        print("Loading products from normalized output...")
        n_products = load_products(conn)
        print(f"  -> {n_products} product rows loaded")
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
        print("Done.")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
