#!/usr/bin/env python3
"""
Data Visualization Service - Flask web interface for flyer price analysis.
Reads from PostgreSQL (loaded by src/load_db.py).
"""

from flask import Flask, render_template, jsonify, request
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime
from collections import Counter
import os
import re
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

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


@app.route('/')
def dashboard():
    """Main dashboard with economic indicators"""
    conn = get_db_connection()
    indicators = []
    if conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT DISTINCT ON (indicator_name)
                        indicator_name,
                        value,
                        d.date
                    FROM fact_economic_indicators f
                    JOIN dim_date d ON f.date_id = d.date_id
                    WHERE d.date <= CURRENT_DATE
                    ORDER BY indicator_name, d.date DESC
                """)
                indicators = cur.fetchall()

                months_fr = {
                    'January': 'Janvier', 'February': 'Février', 'March': 'Mars', 'April': 'Avril',
                    'May': 'Mai', 'June': 'Juin', 'July': 'Juillet', 'August': 'Août',
                    'September': 'Septembre', 'October': 'Octobre', 'November': 'Novembre', 'December': 'Décembre'
                }
                for ind in indicators:
                    date_str = ind['date'].strftime('%B %Y')
                    for en, fr in months_fr.items():
                        date_str = date_str.replace(en, fr)
                    ind['date'] = date_str

        except Exception as e:
            logger.error(f"Error fetching indicators: {e}")
        finally:
            conn.close()

    return render_template('dashboard.html', indicators=indicators)


@app.route('/analysis')
def analysis():
    """Legacy analysis page — redirect to trends"""
    return render_template('analysis.html')


@app.route('/deals')
def deals():
    """Aubaines page — best current deals"""
    return render_template('deals.html', active_page='deals')


@app.route('/compare')
def compare():
    """Comparateur page — cross-retailer price comparison"""
    return render_template('compare.html', active_page='compare')


@app.route('/basket')
def basket():
    """Panier page — shopping list cost optimizer"""
    return render_template('basket.html', active_page='basket')


@app.route('/trends')
def trends():
    """Tendances page — price trends and insights"""
    return render_template('trends.html', active_page='trends')


@app.route('/admin')
def admin():
    """Admin page — browse all products in the database"""
    return render_template('admin.html')


@app.route('/api/analysis/data')
def get_analysis_data():
    """Get data for analysis charts"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # 1. Retailer Price Evolution
            cur.execute("""
                SELECT r.name AS retailer_name, d.date, AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE fp.price IS NOT NULL
                GROUP BY r.name, d.date
                ORDER BY d.date
            """)
            retailer_data = cur.fetchall()

            # 2. Economic Indicators (last 12 points each)
            cur.execute("""
                WITH RankedIndicators AS (
                    SELECT
                        indicator_name,
                        value,
                        d.date,
                        ROW_NUMBER() OVER (PARTITION BY indicator_name ORDER BY d.date DESC) as rn
                    FROM fact_economic_indicators f
                    JOIN dim_date d ON f.date_id = d.date_id
                    WHERE d.date <= CURRENT_DATE
                )
                SELECT indicator_name, value, date
                FROM RankedIndicators
                WHERE rn <= 12
                ORDER BY indicator_name, date ASC
            """)
            indicators_raw = cur.fetchall()

            # Process indicators
            indicators_data = {}
            descriptions = {
                'PIB_Mensuel_Total': "Mesure la valeur totale des biens et services produits. Un indicateur clé de la santé économique globale.",
                'IPC_Aliments': "Reflète les variations de prix des aliments achetés en magasin et au restaurant. Impact direct sur le pouvoir d'achat.",
                'IPC_Aliments_magasin': "Suit spécifiquement les prix des aliments achetés en épicerie pour la consommation à la maison.",
                'IPC_Aliments_restaurant': "Indique l'évolution des prix des repas pris au restaurant, incluant les pourboires et taxes.",
                'IPC_Ensemble': "L'indice global des prix à la consommation, mesurant l'inflation générale au Canada.",
                'IPC_Essence': "Suit les fluctuations très volatiles des prix de l'essence, influençant les coûts de transport.",
                'Taux_Change_USD_CAD': "Valeur du dollar canadien en dollars US. Affecte le coût des produits importés."
            }

            for row in indicators_raw:
                name = row['indicator_name']
                if name not in indicators_data:
                    indicators_data[name] = {
                        'history': [],
                        'description': descriptions.get(name, "Indicateur économique suivi par Statistique Canada."),
                        'growth_rate': 0,
                        'current_value': 0
                    }

                indicators_data[name]['history'].append({
                    'date': str(row['date']),
                    'value': float(row['value'])
                })

            for name, info in indicators_data.items():
                data = info['history']
                if len(data) >= 2:
                    current = data[-1]['value']
                    previous = data[-2]['value']
                    if previous != 0:
                        growth = ((current - previous) / previous) * 100
                        info['growth_rate'] = round(growth, 2)
                    info['current_value'] = round(current, 2)
                elif len(data) == 1:
                     info['current_value'] = round(data[0]['value'], 2)

                info['interpretation_month'] = None
                info['interpretation_year'] = None

            # 3. Category Average Prices (most recent date)
            cur.execute("""
                SELECT p.category, AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                WHERE fp.date_id = (SELECT MAX(date_id) FROM fact_price)
                  AND fp.price IS NOT NULL
                  AND p.category != 'Autre'
                GROUP BY p.category
                ORDER BY avg_price DESC
            """)
            category_data = cur.fetchall()

            # 4. Detailed: Retailer x Category x Date
            cur.execute("""
                SELECT
                    r.name AS retailer_name,
                    p.category,
                    d.date,
                    AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE fp.price IS NOT NULL
                  AND p.category != 'Autre'
                GROUP BY r.name, p.category, d.date
                ORDER BY d.date
            """)
            detailed_analysis = cur.fetchall()

            # 5. Category Inflation (all retailers combined)
            cur.execute("""
                SELECT
                    p.category,
                    d.date,
                    AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE fp.price IS NOT NULL
                  AND p.category != 'Autre'
                GROUP BY p.category, d.date
                ORDER BY d.date
            """)
            category_inflation_data = cur.fetchall()

            # Format for JSON serialization
            for item in retailer_data:
                item['date'] = str(item['date'])
                item['avg_price'] = float(item['avg_price']) if item['avg_price'] is not None else 0.0

            for item in category_data:
                item['avg_price'] = float(item['avg_price']) if item['avg_price'] is not None else 0.0

            for item in detailed_analysis:
                item['date'] = str(item['date'])
                item['avg_price'] = float(item['avg_price']) if item['avg_price'] is not None else 0.0

            for item in category_inflation_data:
                item['date'] = str(item['date'])
                item['avg_price'] = float(item['avg_price']) if item['avg_price'] is not None else 0.0

        return jsonify({
            'retailer_trends': retailer_data,
            'indicators_data': indicators_data,
            'category_data': category_data,
            'detailed_analysis': detailed_analysis,
            'category_inflation_data': category_inflation_data
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/stats')
def get_stats():
    """Get overall statistics"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT COUNT(*) as count FROM fact_price")
            total_products = cur.fetchone()['count']

            cur.execute("SELECT DISTINCT name FROM dim_retailer")
            retailers = [r['name'] for r in cur.fetchall()]

            cur.execute("""
                SELECT DISTINCT d.date
                FROM dim_date d
                JOIN fact_price fp ON d.date_id = fp.date_id
                ORDER BY d.date DESC
            """)
            dates = [str(d['date']) for d in cur.fetchall()]

            cur.execute("SELECT MAX(loaded_at) as last_updated FROM fact_price")
            last_updated = cur.fetchone()['last_updated']

        stats = {
            'total_products': total_products,
            'retailers': retailers,
            'dates': dates,
            'last_updated': str(last_updated) if last_updated else None
        }

        return jsonify(stats)
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/products')
def get_products():
    """Get products with optional filtering"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        retailer = request.args.get('retailer')
        date = request.args.get('date')
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 50))
        offset = (page - 1) * limit

        query = """
            SELECT
                fp.normalized_name as name,
                p.category,
                fp.quantity,
                fp.price,
                fp.regular_price,
                fp.origin,
                r.name as retailer,
                d.date
            FROM fact_price fp
            JOIN dim_product p ON fp.product_id = p.product_id
            JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
            JOIN dim_date d ON fp.date_id = d.date_id
            WHERE 1=1
        """
        params = []

        if retailer:
            query += " AND r.name = %s"
            params.append(retailer)
        if date:
            query += " AND d.date = %s"
            params.append(date)

        count_query = f"SELECT COUNT(*) as total FROM ({query}) as subquery"

        query += " ORDER BY d.date DESC, r.name LIMIT %s OFFSET %s"
        data_params = params + [limit, offset]

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(count_query, params)
            total = cur.fetchone()['total']

            cur.execute(query, data_params)
            products = cur.fetchall()

            for p in products:
                p['date'] = str(p['date'])
                if p.get('price') is not None:
                    p['price'] = float(p['price'])
                if p.get('regular_price') is not None:
                    p['regular_price'] = float(p['regular_price'])

        return jsonify({
            'products': products,
            'total': total,
            'page': page,
            'limit': limit,
            'pages': (total + limit - 1) // limit
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/retailers')
def get_retailers():
    """Get list of retailers"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT DISTINCT name FROM dim_retailer ORDER BY name")
            retailers = [r['name'] for r in cur.fetchall()]
        return jsonify({'retailers': retailers})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/dates')
def get_all_dates():
    """Get all available dates"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT DISTINCT d.date
                FROM dim_date d
                JOIN fact_price fp ON d.date_id = fp.date_id
                ORDER BY d.date DESC
            """)
            dates = [str(d['date']) for d in cur.fetchall()]
        return jsonify({'dates': dates})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/dates/<retailer>')
def get_dates_for_retailer(retailer):
    """Get available dates for a specific retailer"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT DISTINCT d.date
                FROM fact_price fp
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE r.name = %s
                ORDER BY d.date DESC
            """, (retailer,))
            dates = [str(d['date']) for d in cur.fetchall()]
        return jsonify({'dates': dates})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/suggestions')
def get_suggestions():
    """Get product name suggestions"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        query_text = request.args.get('q', '')
        if len(query_text) < 2:
            return jsonify({'suggestions': []})

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT DISTINCT comparable_name
                FROM dim_product
                WHERE comparable_name ILIKE %s
                LIMIT 10
            """, (f'%{query_text}%',))
            suggestions = [row['comparable_name'] for row in cur.fetchall()]

        return jsonify({'suggestions': suggestions})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/search')
def search_products():
    """Search products by text"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        query_text = request.args.get('q', '')
        if len(query_text) < 2:
            return jsonify({'error': 'Query too short'}), 400

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT
                    fp.normalized_name as name,
                    p.category,
                    fp.quantity,
                    fp.price,
                    fp.regular_price,
                    fp.origin,
                    r.name as retailer,
                    d.date
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE fp.name ILIKE %s
                   OR fp.normalized_name ILIKE %s
                   OR p.comparable_name ILIKE %s
                ORDER BY d.date DESC
                LIMIT 100
            """, (f'%{query_text}%', f'%{query_text}%', f'%{query_text}%'))
            results = cur.fetchall()

            for p in results:
                p['date'] = str(p['date'])
                if p.get('price') is not None:
                    p['price'] = float(p['price'])
                if p.get('regular_price') is not None:
                    p['regular_price'] = float(p['regular_price'])

        return jsonify({'results': results})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/admin/products')
def admin_products():
    """Admin: get all products with full detail (name, normalized_name, origin, page, etc.)"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        search = request.args.get('search', '')
        retailer = request.args.get('retailer', '')
        date = request.args.get('date', '')
        category = request.args.get('category', '')
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 100))
        offset = (page - 1) * limit

        query = """
            SELECT
                fp.name,
                fp.normalized_name,
                p.comparable_name,
                p.category,
                fp.origin,
                fp.quantity,
                fp.price,
                fp.regular_price,
                fp.page,
                r.name as retailer,
                d.date
            FROM fact_price fp
            JOIN dim_product p ON fp.product_id = p.product_id
            JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
            JOIN dim_date d ON fp.date_id = d.date_id
            WHERE 1=1
        """
        params = []

        if search:
            query += " AND (fp.name ILIKE %s OR fp.normalized_name ILIKE %s OR p.comparable_name ILIKE %s)"
            params.extend([f'%{search}%'] * 3)
        if retailer:
            query += " AND r.name = %s"
            params.append(retailer)
        if date:
            query += " AND d.date = %s"
            params.append(date)
        if category:
            query += " AND p.category = %s"
            params.append(category)

        count_query = f"SELECT COUNT(*) as total FROM ({query}) sub"

        query += " ORDER BY d.date DESC, r.name, fp.page, fp.name LIMIT %s OFFSET %s"
        data_params = params + [limit, offset]

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(count_query, params)
            total = cur.fetchone()['total']

            cur.execute(query, data_params)
            products = cur.fetchall()

            for p in products:
                p['date'] = str(p['date'])
                if p.get('price') is not None:
                    p['price'] = float(p['price'])
                if p.get('regular_price') is not None:
                    p['regular_price'] = float(p['regular_price'])

        return jsonify({
            'products': products,
            'total': total,
            'page': page,
            'limit': limit,
            'pages': max(1, (total + limit - 1) // limit)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/admin/categories')
def admin_categories():
    """Admin: get all distinct categories"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT DISTINCT category FROM dim_product WHERE category != 'Autre' ORDER BY category")
            categories = [r['category'] for r in cur.fetchall()]
        return jsonify({'categories': categories})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/deals')
def get_deals():
    """Get best current deals — products with biggest discounts"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        category = request.args.get('category', '')
        retailer = request.args.get('retailer', '')
        sort = request.args.get('sort', 'discount')
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 40))
        offset = (page - 1) * limit

        query = """
            WITH latest_date AS (
                SELECT MAX(d.date) as max_date
                FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
            ),
            fair_prices AS (
                SELECT p.comparable_name,
                       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY fp.price) as median_price,
                       COUNT(DISTINCT r.name) as retailer_count
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date
                  AND fp.price IS NOT NULL
                  AND p.category != 'Autre'
                GROUP BY p.comparable_name
                HAVING COUNT(DISTINCT r.name) >= 3
            ),
            deals AS (
                SELECT
                    fp.normalized_name as name,
                    p.comparable_name,
                    p.category,
                    fp.price,
                    fp.regular_price,
                    fp.quantity,
                    fp.origin,
                    r.name as retailer,
                    d.date,
                    ROUND((1 - fp.price / fp.regular_price) * 100) as discount_pct,
                    ROUND(fp.regular_price - fp.price, 2) as discount_dollars
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date
                  AND fp.regular_price IS NOT NULL
                  AND fp.regular_price > fp.price
                  AND fp.price IS NOT NULL
                  AND fp.regular_price / fp.price <= 4.0
                  AND p.category != 'Autre'
        """
        params = []
        if category:
            query += " AND p.category = %s"
            params.append(category)
        if retailer:
            query += " AND r.name = %s"
            params.append(retailer)

        if sort == 'market':
            order_clause = "vs_market_pct DESC NULLS LAST, discount_pct DESC"
        elif sort == 'worst':
            order_clause = "vs_market_pct ASC NULLS LAST, discount_pct ASC"
        else:
            order_clause = "discount_pct DESC"

        query += f"""
            )
            SELECT d.*,
                   ROUND(fpr.median_price::numeric, 2) as fair_price,
                   fpr.retailer_count as fair_price_retailers,
                   CASE WHEN fpr.median_price IS NOT NULL AND fpr.median_price > 0
                        THEN ROUND((1 - d.price / fpr.median_price) * 100)
                        ELSE NULL END as vs_market_pct
            FROM deals d
            LEFT JOIN fair_prices fpr ON d.comparable_name = fpr.comparable_name
            ORDER BY {order_clause}
        """

        count_query = f"SELECT COUNT(*) as total FROM ({query}) sub"

        query += " LIMIT %s OFFSET %s"

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(count_query, params)
            total = cur.fetchone()['total']

            cur.execute(query, params + [limit, offset])
            deals = cur.fetchall()

            for d in deals:
                d['date'] = str(d['date'])
                for f in ('price', 'regular_price', 'discount_dollars', 'fair_price'):
                    if d.get(f) is not None:
                        d[f] = float(d[f])
                if d.get('discount_pct') is not None:
                    d['discount_pct'] = int(d['discount_pct'])
                if d.get('vs_market_pct') is not None:
                    d['vs_market_pct'] = int(d['vs_market_pct'])

        return jsonify({
            'deals': deals,
            'total': total,
            'page': page,
            'pages': max(1, (total + limit - 1) // limit)
        })
    except Exception as e:
        logger.error(f"Error in /api/deals: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/deals/stats')
def get_deals_stats():
    """Get summary stats for the deals page"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                ),
                deals AS (
                    SELECT fp.price, fp.regular_price, p.category, r.name as retailer
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    CROSS JOIN latest_date ld
                    WHERE d.date = ld.max_date
                      AND fp.regular_price IS NOT NULL
                      AND fp.regular_price > fp.price
                      AND fp.price IS NOT NULL
                      AND fp.regular_price / fp.price <= 4.0
                  AND p.category != 'Autre'
                )
                SELECT
                    COUNT(*) as total_deals,
                    ROUND(AVG((1 - price / regular_price) * 100)) as avg_discount_pct,
                    ROUND(SUM(regular_price - price)::numeric, 2) as total_savings,
                    (SELECT max_date FROM latest_date) as flyer_date
                FROM deals
            """)
            stats = cur.fetchone()
            stats['flyer_date'] = str(stats['flyer_date']) if stats['flyer_date'] else None
            stats['total_savings'] = float(stats['total_savings']) if stats['total_savings'] else 0
            stats['avg_discount_pct'] = int(stats['avg_discount_pct']) if stats['avg_discount_pct'] else 0

            # Category breakdown
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT p.category, COUNT(*) as count
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date
                  AND fp.regular_price IS NOT NULL
                  AND fp.regular_price > fp.price
                  AND fp.regular_price / fp.price <= 4.0
                  AND p.category != 'Autre'
                GROUP BY p.category
                ORDER BY count DESC
            """)
            stats['categories'] = [dict(r) for r in cur.fetchall()]

            # Retailer breakdown
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT r.name as retailer, COUNT(*) as count
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date
                  AND fp.regular_price IS NOT NULL
                  AND fp.regular_price > fp.price
                  AND fp.regular_price / fp.price <= 4.0
                  AND p.category != 'Autre'
                GROUP BY r.name
                ORDER BY count DESC
            """)
            stats['retailers'] = [dict(r) for r in cur.fetchall()]

        return jsonify(stats)
    except Exception as e:
        logger.error(f"Error in /api/deals/stats: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/compare/<path:product_name>')
def compare_product(product_name):
    """Cross-retailer price comparison for a product"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Current prices (most recent date per retailer)
            cur.execute("""
                WITH latest_per_retailer AS (
                    SELECT fp.retailer_id, MAX(d.date) as max_date
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    WHERE p.comparable_name = %s
                    GROUP BY fp.retailer_id
                )
                SELECT
                    r.name as retailer,
                    fp.normalized_name as name,
                    fp.price,
                    fp.regular_price,
                    fp.quantity,
                    fp.origin,
                    d.date,
                    CASE WHEN fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                         THEN ROUND((1 - fp.price / fp.regular_price) * 100)
                         ELSE NULL END as discount_pct
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                JOIN latest_per_retailer lpr ON fp.retailer_id = lpr.retailer_id AND d.date = lpr.max_date
                WHERE p.comparable_name = %s
                ORDER BY fp.price ASC
            """, (product_name, product_name))
            current = cur.fetchall()

            for p in current:
                p['date'] = str(p['date'])
                for f in ('price', 'regular_price'):
                    if p.get(f) is not None:
                        p[f] = float(p[f])
                if p.get('discount_pct') is not None:
                    p['discount_pct'] = int(p['discount_pct'])

            # Enrich with unit prices for fair cross-retailer comparison
            enrich_with_unit_prices(current)

            # Price history (all dates, all retailers)
            cur.execute("""
                SELECT r.name as retailer, d.date, AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE p.comparable_name = %s AND fp.price IS NOT NULL
                GROUP BY r.name, d.date
                ORDER BY d.date
            """, (product_name,))
            history = cur.fetchall()

            for h in history:
                h['date'] = str(h['date'])
                h['avg_price'] = float(h['avg_price'])

            # Related products (same category, most popular)
            cur.execute("""
                WITH product_cat AS (
                    SELECT category FROM dim_product WHERE comparable_name = %s LIMIT 1
                )
                SELECT p.comparable_name, COUNT(DISTINCT r.name) as retailer_count
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN product_cat pc ON p.category = pc.category
                WHERE p.comparable_name != %s
                GROUP BY p.comparable_name
                ORDER BY retailer_count DESC
                LIMIT 8
            """, (product_name, product_name))
            related = [dict(r) for r in cur.fetchall()]

        return jsonify({
            'product_name': product_name,
            'current_prices': current,
            'price_history': history,
            'related': related
        })
    except Exception as e:
        logger.error(f"Error in /api/compare: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/basket/compare', methods=['POST'])
def compare_basket():
    """Compare basket cost across retailers"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        data = request.get_json()
        items = data.get('items', [])
        if not items:
            return jsonify({'error': 'No items provided'}), 400

        placeholders = ','.join(['%s'] * len(items))

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Get the most recent date per retailer for each item
            cur.execute(f"""
                WITH latest_per_retailer AS (
                    SELECT fp.retailer_id, MAX(d.date) as max_date
                    FROM fact_price fp
                    JOIN dim_date d ON fp.date_id = d.date_id
                    GROUP BY fp.retailer_id
                ),
                basket AS (
                    SELECT
                        r.name as retailer,
                        p.comparable_name,
                        fp.normalized_name as name,
                        fp.price,
                        fp.regular_price,
                        fp.quantity
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    JOIN latest_per_retailer lpr ON fp.retailer_id = lpr.retailer_id AND d.date = lpr.max_date
                    WHERE p.comparable_name IN ({placeholders})
                      AND fp.price IS NOT NULL
                )
                SELECT * FROM basket
                ORDER BY retailer, comparable_name
            """, items)
            rows = cur.fetchall()

            for r in rows:
                for f in ('price', 'regular_price'):
                    if r.get(f) is not None:
                        r[f] = float(r[f])

            # Compute unit prices for each row
            for row in rows:
                parsed = parse_quantity(row.get('quantity'))
                if parsed and parsed[0] > 0:
                    count, unit_type = parsed
                    row['unit_price'] = round(row['price'] / count, 2)
                    row['unit_label'] = UNIT_LABELS.get(unit_type, unit_type)
                    row['unit_count'] = count
                else:
                    row['unit_price'] = row['price']
                    row['unit_label'] = None
                    row['unit_count'] = 1

            # Organize by retailer — use unit_price for comparison
            retailer_totals = {}
            retailer_items = {}
            for row in rows:
                ret = row['retailer']
                if ret not in retailer_totals:
                    retailer_totals[ret] = 0
                    retailer_items[ret] = {}
                cn = row['comparable_name']
                # Keep cheapest unit_price if multiple entries for same product at same retailer
                if cn not in retailer_items[ret] or row['unit_price'] < retailer_items[ret][cn]['unit_price']:
                    retailer_items[ret][cn] = row

            for ret in retailer_items:
                retailer_totals[ret] = round(sum(
                    item['unit_price'] for item in retailer_items[ret].values()
                ), 2)

            # Build retailer summary
            retailers_summary = []
            for ret in sorted(retailer_totals, key=lambda r: retailer_totals[r]):
                items_found = list(retailer_items[ret].values())
                missing = [i for i in items if i not in retailer_items[ret]]
                retailers_summary.append({
                    'retailer': ret,
                    'total': retailer_totals[ret],
                    'items_found': len(items_found),
                    'items_total': len(items),
                    'items': items_found,
                    'missing': missing
                })

            # Smart split: find cheapest retailer for each item (by unit_price)
            best_per_item = {}
            for item_name in items:
                best_price = None
                best_ret = None
                for ret in retailer_items:
                    if item_name in retailer_items[ret]:
                        p = retailer_items[ret][item_name]['unit_price']
                        if best_price is None or p < best_price:
                            best_price = p
                            best_ret = ret
                if best_ret:
                    best_per_item[item_name] = {'retailer': best_ret, 'price': best_price}

            split_total = round(sum(v['price'] for v in best_per_item.values()), 2)

            # Group split items by retailer
            split_by_retailer = {}
            for item_name, info in best_per_item.items():
                ret = info['retailer']
                if ret not in split_by_retailer:
                    split_by_retailer[ret] = {'items': [], 'subtotal': 0}
                split_by_retailer[ret]['items'].append(item_name)
                split_by_retailer[ret]['subtotal'] = round(
                    split_by_retailer[ret]['subtotal'] + info['price'], 2
                )

        return jsonify({
            'retailers': retailers_summary,
            'split_shopping': {
                'total': split_total,
                'by_retailer': split_by_retailer,
                'per_item': best_per_item
            },
            'items_requested': items
        })
    except Exception as e:
        logger.error(f"Error in /api/basket/compare: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/trends/heatmap')
def get_trends_heatmap():
    """Category x Retailer average price heatmap"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT r.name as retailer, p.category,
                       ROUND(AVG(fp.price)::numeric, 2) as avg_price,
                       COUNT(*) as product_count
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date AND fp.price IS NOT NULL
                  AND p.category != 'Autre'
                GROUP BY r.name, p.category
                ORDER BY p.category, avg_price
            """)
            rows = cur.fetchall()
            for r in rows:
                r['avg_price'] = float(r['avg_price'])

        return jsonify({'heatmap': rows})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/trends/ranking')
def get_trends_ranking():
    """Retailer ranking — overall and by category"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        category = request.args.get('category', '')

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Overall ranking (most recent date)
            query = """
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT r.name as retailer,
                       ROUND(AVG(fp.price)::numeric, 2) as avg_price,
                       COUNT(*) as product_count
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date AND fp.price IS NOT NULL
                  AND p.category != 'Autre'
            """
            params = []
            if category:
                query += " AND p.category = %s"
                params.append(category)
            query += " GROUP BY r.name ORDER BY avg_price"

            cur.execute(query, params)
            ranking = cur.fetchall()
            for r in ranking:
                r['avg_price'] = float(r['avg_price'])

        return jsonify({'ranking': ranking})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/trends/insights')
def get_trends_insights():
    """Auto-generated text insights"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        insights = []
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Cheapest retailer overall
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                ),
                ranked AS (
                    SELECT r.name, ROUND(AVG(fp.price)::numeric, 2) as avg,
                           RANK() OVER (ORDER BY AVG(fp.price)) as rnk
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    CROSS JOIN latest_date ld
                    WHERE d.date = ld.max_date AND fp.price IS NOT NULL
                      AND p.category != 'Autre'
                    GROUP BY r.name
                )
                SELECT * FROM ranked ORDER BY rnk
            """)
            retailers_ranked = cur.fetchall()
            if len(retailers_ranked) >= 2:
                cheapest = retailers_ranked[0]
                expensive = retailers_ranked[-1]
                diff_pct = round((float(expensive['avg']) - float(cheapest['avg'])) / float(cheapest['avg']) * 100)
                insights.append({
                    'type': 'ranking',
                    'icon': 'trophy',
                    'color': 'success',
                    'text': f"{cheapest['name']} est le detaillant le moins cher en moyenne ({cheapest['avg']}$), "
                            f"soit {diff_pct}% moins cher que {expensive['name']} ({expensive['avg']}$)."
                })

            # Cheapest per top categories
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                ),
                ranked AS (
                    SELECT p.category, r.name as retailer,
                           ROUND(AVG(fp.price)::numeric, 2) as avg_price,
                           RANK() OVER (PARTITION BY p.category ORDER BY AVG(fp.price)) as rnk
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    CROSS JOIN latest_date ld
                    WHERE d.date = ld.max_date AND fp.price IS NOT NULL
                      AND p.category != 'Autre'
                    GROUP BY p.category, r.name
                )
                SELECT * FROM ranked WHERE rnk = 1
                ORDER BY category
            """)
            cheapest_per_cat = cur.fetchall()
            for row in cheapest_per_cat[:5]:
                insights.append({
                    'type': 'category',
                    'icon': 'tag',
                    'color': 'primary',
                    'text': f"Pour {row['category']}, {row['retailer']} offre les meilleurs prix ({row['avg_price']}$ en moyenne)."
                })

            # Biggest inflation category
            cur.execute("""
                WITH dates AS (
                    SELECT MIN(d.date) as first_date, MAX(d.date) as last_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                ),
                first_prices AS (
                    SELECT p.category, AVG(fp.price) as avg_price
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    CROSS JOIN dates dt
                    WHERE d.date = dt.first_date AND fp.price IS NOT NULL
                      AND p.category != 'Autre'
                    GROUP BY p.category
                ),
                last_prices AS (
                    SELECT p.category, AVG(fp.price) as avg_price
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    CROSS JOIN dates dt
                    WHERE d.date = dt.last_date AND fp.price IS NOT NULL
                      AND p.category != 'Autre'
                    GROUP BY p.category
                )
                SELECT fp.category,
                       ROUND(((lp.avg_price - fp.avg_price) / fp.avg_price * 100)::numeric, 1) as inflation
                FROM first_prices fp
                JOIN last_prices lp ON fp.category = lp.category
                WHERE fp.avg_price > 0
                ORDER BY inflation DESC
                LIMIT 3
            """)
            inflation_rows = cur.fetchall()
            for row in inflation_rows:
                direction = "augmente" if float(row['inflation']) > 0 else "baisse"
                insights.append({
                    'type': 'inflation',
                    'icon': 'chart-line',
                    'color': 'danger' if float(row['inflation']) > 0 else 'success',
                    'text': f"Le prix moyen des {row['category']} {direction} de {abs(float(row['inflation']))}% sur la periode observee."
                })

        return jsonify({'insights': insights})
    except Exception as e:
        logger.error(f"Error in /api/trends/insights: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/api/health')
def health_check():
    """Health check endpoint"""
    conn = get_db_connection()
    if conn is not None:
        conn.close()
        return jsonify({'status': 'healthy', 'database': 'connected'}), 200
    else:
        return jsonify({'status': 'unhealthy', 'database': 'disconnected'}), 503


if __name__ == '__main__':
    logger.info("Starting Data Visualization Service...")
    app.run(host='0.0.0.0', port=5000, debug=False)
