#!/usr/bin/env python3
"""
API routes — all /api/* JSON endpoints as a Flask Blueprint.

Moved from src/viz_service.py to separate API from frontend.
"""

from flask import Blueprint, jsonify, request
from psycopg2.extras import RealDictCursor
from datetime import datetime
import logging

from src.helpers import get_db_connection, parse_quantity, UNIT_LABELS, enrich_with_unit_prices, check_unit_price_plausibility

logger = logging.getLogger(__name__)

api_bp = Blueprint('api', __name__)


@api_bp.route('/api/analysis/data')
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


@api_bp.route('/api/stats')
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


@api_bp.route('/api/products')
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


@api_bp.route('/api/retailers')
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


@api_bp.route('/api/dates')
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


@api_bp.route('/api/dates/<retailer>')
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


@api_bp.route('/api/suggestions')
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
            # Search ALL products in DB (not just current week) so users
            # can find items at regular price that aren't on sale this week.
            # Return normalized_name for display and comparable_name for lookups.
            cur.execute("""
                SELECT DISTINCT ON (p.comparable_name)
                    p.comparable_name, fp.normalized_name
                FROM dim_product p
                JOIN fact_price fp ON fp.product_id = p.product_id
                WHERE p.comparable_name ILIKE %s
                  AND p.comparable_name NOT LIKE '%% ou %%'
                ORDER BY p.comparable_name, fp.date_id DESC
                LIMIT 10
            """, (f'%{query_text}%',))
            suggestions = [{'value': row['comparable_name'], 'label': row['normalized_name'] or row['comparable_name']} for row in cur.fetchall()]

        return jsonify({'suggestions': suggestions})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@api_bp.route('/api/search')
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


@api_bp.route('/api/admin/products')
def admin_products():
    """Admin: get all products with full detail"""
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


@api_bp.route('/api/admin/categories')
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


@api_bp.route('/api/deals')
def get_deals():
    """Get best current deals — products with biggest discounts"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        category = request.args.get('category', '')
        retailer = request.args.get('retailer', '')
        sort = request.args.get('sort', 'discount')
        search = request.args.get('search', '').strip()
        origin_filter = request.args.get('origin', '').strip()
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
            record_lows AS (
                SELECT p.comparable_name,
                       MIN(fp.price) as min_price_ever
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                WHERE fp.price IS NOT NULL AND p.category != 'Autre'
                GROUP BY p.comparable_name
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
        if search:
            query += " AND (p.comparable_name ILIKE %s OR fp.normalized_name ILIKE %s)"
            params.extend([f'%{search}%', f'%{search}%'])
        if origin_filter == 'local':
            query += " AND (fp.origin ILIKE %s OR fp.origin ILIKE %s)"
            params.extend(['%canada%', '%québec%'])
        elif origin_filter == 'imported':
            query += " AND fp.origin IS NOT NULL AND fp.origin != '' AND fp.origin NOT ILIKE %s AND fp.origin NOT ILIKE %s"
            params.extend(['%canada%', '%québec%'])
        elif origin_filter == 'has_origin':
            query += " AND fp.origin IS NOT NULL AND fp.origin != ''"
        elif origin_filter and origin_filter not in ('', 'all'):
            query += " AND fp.origin ILIKE %s"
            params.append(f'%{origin_filter}%')

        if sort == 'market':
            order_clause = "vs_market_pct DESC NULLS LAST, discount_pct DESC"
        elif sort == 'worst':
            order_clause = "vs_market_pct ASC NULLS LAST, discount_pct ASC"
        elif sort == 'unit_price':
            order_clause = "d.price ASC"  # preliminary SQL sort; final sort in Python
        elif sort == 'record_low':
            order_clause = "above_record_pct ASC NULLS LAST, discount_pct DESC"
        else:
            order_clause = "discount_pct DESC"

        query += f"""
            )
            SELECT d.*,
                   ROUND(fpr.median_price::numeric, 2) as fair_price,
                   fpr.retailer_count as fair_price_retailers,
                   CASE WHEN fpr.median_price IS NOT NULL AND fpr.median_price > 0
                        THEN ROUND((1 - d.price / fpr.median_price) * 100)
                        ELSE NULL END as vs_market_pct,
                   ROUND(rl.min_price_ever::numeric, 2) as min_price_ever,
                   CASE WHEN rl.min_price_ever IS NOT NULL AND rl.min_price_ever > 0
                        THEN ROUND(((d.price - rl.min_price_ever) / rl.min_price_ever * 100)::numeric, 1)
                        ELSE NULL END as above_record_pct,
                   CASE WHEN rl.min_price_ever IS NOT NULL AND d.price <= rl.min_price_ever * 1.02
                        THEN true ELSE false END as is_record_low
            FROM deals d
            LEFT JOIN fair_prices fpr ON d.comparable_name = fpr.comparable_name
            LEFT JOIN record_lows rl ON d.comparable_name = rl.comparable_name
            ORDER BY {order_clause}
        """

        count_query = f"SELECT COUNT(*) as total FROM ({query}) sub"

        # For unit_price sort, fetch all rows and sort in Python after enrichment
        unit_price_sort = (sort == 'unit_price')
        if unit_price_sort:
            fetch_query = query  # no LIMIT/OFFSET
        else:
            fetch_query = query + " LIMIT %s OFFSET %s"

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(count_query, params)
            total = cur.fetchone()['total']

            if unit_price_sort:
                cur.execute(fetch_query, params)
            else:
                cur.execute(fetch_query, params + [limit, offset])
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
                if d.get('min_price_ever') is not None:
                    d['min_price_ever'] = float(d['min_price_ever'])
                if d.get('above_record_pct') is not None:
                    d['above_record_pct'] = float(d['above_record_pct'])
                # Unit price enrichment
                parsed = parse_quantity(d.get('quantity'))
                if parsed and parsed[0] > 0 and d.get('price'):
                    count, unit_type = parsed
                    d['unit_price'] = round(d['price'] / count, 2)
                    d['unit_label'] = UNIT_LABELS.get(unit_type, unit_type)
                check_unit_price_plausibility(d)

            # Python-side sort + pagination for unit_price
            if unit_price_sort:
                deals.sort(key=lambda x: x.get('unit_price') or float('inf'))
                deals = deals[offset:offset + limit]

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


@api_bp.route('/api/deals/stats')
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

            # Distinct origins for filter dropdown
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT DISTINCT fp.origin
                FROM fact_price fp
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE d.date = ld.max_date
                  AND fp.origin IS NOT NULL AND fp.origin != ''
                ORDER BY fp.origin
            """)
            stats['origins'] = [r['origin'] for r in cur.fetchall()]

        return jsonify(stats)
    except Exception as e:
        logger.error(f"Error in /api/deals/stats: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@api_bp.route('/api/compare/<path:product_name>')
def compare_product(product_name):
    """Cross-retailer price comparison for a product"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Normalize: hyphens/underscores → spaces
            import re as _re
            product_name = product_name.replace('-', ' ').replace('_', ' ')
            product_name = _re.sub(r'\s+', ' ', product_name).strip()

            # Resolve product_name to a valid comparable_name if needed
            cur.execute("SELECT 1 FROM dim_product WHERE comparable_name = %s LIMIT 1", (product_name,))
            if not cur.fetchone():
                # Try basic French singularization
                singular = product_name
                if singular.endswith('es') and len(singular) > 3:
                    singular = singular[:-1]
                elif singular.endswith('s') and not singular.endswith('ss'):
                    singular = singular[:-1]

                for attempt in [product_name, singular]:
                    cur.execute("""
                        SELECT comparable_name FROM dim_product
                        WHERE comparable_name ILIKE %s AND comparable_name NOT LIKE '%% ou %%'
                        ORDER BY comparable_name LIMIT 1
                    """, (f'%{attempt}%',))
                    match = cur.fetchone()
                    if match:
                        product_name = match['comparable_name']
                        break

            # Current prices (only from each retailer's latest flyer)
            cur.execute("""
                WITH latest_per_retailer AS (
                    SELECT fp.retailer_id, MAX(d.date) as max_date
                    FROM fact_price fp
                    JOIN dim_date d ON fp.date_id = d.date_id
                    GROUP BY fp.retailer_id
                )
                SELECT
                    r.name as retailer,
                    fp.normalized_name as name,
                    p.category,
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
            """, (product_name,))
            current = cur.fetchall()

            for p in current:
                p['date'] = str(p['date'])
                for f in ('price', 'regular_price'):
                    if p.get(f) is not None:
                        p[f] = float(p[f])
                if p.get('discount_pct') is not None:
                    p['discount_pct'] = int(p['discount_pct'])
                p['is_estimated'] = False

            # Estimated regular prices for retailers NOT in current flyers
            current_retailers = {p['retailer'] for p in current}
            if current_retailers:
                placeholders = ','.join(['%s'] * len(current_retailers))
                cur.execute(f"""
                    SELECT DISTINCT ON (r.name)
                        r.name as retailer,
                        fp.normalized_name as name,
                        p.category,
                        COALESCE(fp.regular_price, fp.price) as price,
                        fp.regular_price,
                        fp.quantity,
                        fp.origin,
                        d.date,
                        NULL as discount_pct
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    WHERE p.comparable_name = %s
                      AND r.name NOT IN ({placeholders})
                      AND fp.price IS NOT NULL
                    ORDER BY r.name, d.date DESC
                """, (product_name, *current_retailers))
            else:
                # No current prices at all — get last known for every retailer
                cur.execute("""
                    SELECT DISTINCT ON (r.name)
                        r.name as retailer,
                        fp.normalized_name as name,
                        p.category,
                        COALESCE(fp.regular_price, fp.price) as price,
                        fp.regular_price,
                        fp.quantity,
                        fp.origin,
                        d.date,
                        NULL as discount_pct
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    WHERE p.comparable_name = %s
                      AND fp.price IS NOT NULL
                    ORDER BY r.name, d.date DESC
                """, (product_name,))

            estimated = cur.fetchall()
            for p in estimated:
                p['date'] = str(p['date'])
                p['last_seen_date'] = p['date']
                for f in ('price', 'regular_price'):
                    if p.get(f) is not None:
                        p[f] = float(p[f])
                p['discount_pct'] = None
                p['is_estimated'] = True

            # Merge current + estimated, then enrich with unit prices together
            all_prices = current + estimated
            enrich_with_unit_prices(all_prices)
            for p in all_prices:
                check_unit_price_plausibility(p)

            # Drop estimated prices that are unreliable (unit mismatch or anomaly)
            all_prices = [p for p in all_prices
                          if not p.get('is_estimated')
                          or (not p.get('unit_mismatch') and not p.get('anomaly_warning'))]

            # Price history (all dates, all retailers)
            cur.execute("""
                SELECT r.name as retailer, d.date, AVG(fp.price) as avg_price,
                       AVG(fp.regular_price) as avg_regular_price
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
                h['avg_regular_price'] = float(h['avg_regular_price']) if h.get('avg_regular_price') else None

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
            'current_prices': all_prices,
            'price_history': history,
            'related': related
        })
    except Exception as e:
        logger.error(f"Error in /api/compare: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@api_bp.route('/api/basket/compare', methods=['POST'])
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

            # Compute unit prices per product group (with lb↔kg conversion)
            product_groups = {}
            for row in rows:
                cn = row['comparable_name']
                if cn not in product_groups:
                    product_groups[cn] = []
                product_groups[cn].append(row)

            for cn, group in product_groups.items():
                enrich_with_unit_prices(group)

            # Organize by retailer — use REAL price for totals, not unit_price
            retailer_totals = {}
            retailer_items = {}
            for row in rows:
                ret = row['retailer']
                if ret not in retailer_totals:
                    retailer_totals[ret] = 0
                    retailer_items[ret] = {}
                cn = row['comparable_name']
                if cn not in retailer_items[ret] or row['price'] < retailer_items[ret][cn]['price']:
                    retailer_items[ret][cn] = row

            for ret in retailer_items:
                retailer_totals[ret] = round(sum(
                    item['price'] for item in retailer_items[ret].values()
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

            # Smart split — use REAL price for comparison
            best_per_item = {}
            for item_name in items:
                best_price = None
                best_ret = None
                for ret in retailer_items:
                    if item_name in retailer_items[ret]:
                        p = retailer_items[ret][item_name]['price']
                        if best_price is None or p < best_price:
                            best_price = p
                            best_ret = ret
                if best_ret:
                    best_per_item[item_name] = {'retailer': best_ret, 'price': best_price}

            split_total = round(sum(v['price'] for v in best_per_item.values()), 2)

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


@api_bp.route('/api/trends/heatmap')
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


@api_bp.route('/api/trends/ranking')
def get_trends_ranking():
    """Retailer ranking — overall and by category"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        category = request.args.get('category', '')

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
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


@api_bp.route('/api/trends/insights')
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

            # --- NEW INSIGHTS ---

            # 4. Biggest price drops this week vs last week
            try:
                cur.execute("""
                    WITH dates AS (
                        SELECT MAX(d.date) as latest,
                               (SELECT MAX(d2.date) FROM dim_date d2
                                JOIN fact_price fp2 ON d2.date_id = fp2.date_id
                                WHERE d2.date < (SELECT MAX(d3.date) FROM dim_date d3 JOIN fact_price fp3 ON d3.date_id = fp3.date_id)) as previous
                        FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                    ),
                    latest_prices AS (
                        SELECT p.comparable_name, p.category, AVG(fp.price) as avg_price
                        FROM fact_price fp
                        JOIN dim_product p ON fp.product_id = p.product_id
                        JOIN dim_date d ON fp.date_id = d.date_id
                        CROSS JOIN dates dt
                        WHERE d.date = dt.latest AND fp.price IS NOT NULL
                        GROUP BY p.comparable_name, p.category
                    ),
                    prev_prices AS (
                        SELECT p.comparable_name, AVG(fp.price) as avg_price
                        FROM fact_price fp
                        JOIN dim_product p ON fp.product_id = p.product_id
                        JOIN dim_date d ON fp.date_id = d.date_id
                        CROSS JOIN dates dt
                        WHERE d.date = dt.previous AND fp.price IS NOT NULL
                        GROUP BY p.comparable_name
                    )
                    SELECT lp.comparable_name, lp.category,
                           ROUND(((lp.avg_price - pp.avg_price) / pp.avg_price * 100)::numeric, 1) as pct_change,
                           ROUND(lp.avg_price::numeric, 2) as current_price
                    FROM latest_prices lp
                    JOIN prev_prices pp ON lp.comparable_name = pp.comparable_name
                    WHERE pp.avg_price > 0.5
                    ORDER BY pct_change ASC
                    LIMIT 3
                """)
                drops = cur.fetchall()
                for row in drops:
                    if float(row['pct_change']) < -5:
                        insights.append({
                            'type': 'price_drop',
                            'icon': 'arrow-trend-down',
                            'color': 'success',
                            'text': f"{row['comparable_name'].title()} ({row['category']}) a baisse de {abs(float(row['pct_change']))}% cette semaine ({row['current_price']}$)."
                        })
            except Exception:
                pass

            # 5. Most promoted category this week
            try:
                cur.execute("""
                    WITH latest_date AS (
                        SELECT MAX(d.date) as max_date
                        FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                    )
                    SELECT p.category,
                           COUNT(*) FILTER (WHERE fp.regular_price IS NOT NULL AND fp.regular_price > fp.price) as promo_count,
                           COUNT(*) as total_count,
                           ROUND(COUNT(*) FILTER (WHERE fp.regular_price IS NOT NULL AND fp.regular_price > fp.price) * 100.0 / COUNT(*)) as promo_pct
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    CROSS JOIN latest_date ld
                    WHERE d.date = ld.max_date AND fp.price IS NOT NULL AND p.category != 'Autre'
                    GROUP BY p.category
                    HAVING COUNT(*) >= 10
                    ORDER BY promo_pct DESC
                    LIMIT 1
                """)
                promo = cur.fetchone()
                if promo:
                    insights.append({
                        'type': 'promo_category',
                        'icon': 'percent',
                        'color': 'primary',
                        'text': f"Categorie la plus en promotion: {promo['category']} ({promo['promo_pct']}% des produits en solde, {promo['promo_count']}/{promo['total_count']})."
                    })
            except Exception:
                pass

            # 6. Best local deals
            try:
                cur.execute("""
                    WITH latest_date AS (
                        SELECT MAX(d.date) as max_date
                        FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                    )
                    SELECT fp.normalized_name, fp.price, r.name as retailer, fp.origin,
                           ROUND((1 - fp.price / fp.regular_price) * 100) as discount_pct
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                    JOIN dim_date d ON fp.date_id = d.date_id
                    CROSS JOIN latest_date ld
                    WHERE d.date = ld.max_date
                      AND fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                      AND (fp.origin ILIKE '%%canada%%' OR fp.origin ILIKE '%%québec%%')
                    ORDER BY discount_pct DESC
                    LIMIT 1
                """)
                local = cur.fetchone()
                if local:
                    insights.append({
                        'type': 'local_deal',
                        'icon': 'leaf',
                        'color': 'success',
                        'text': f"Meilleure aubaine locale: {local['normalized_name']} a {local['price']}$ chez {local['retailer']} (-{local['discount_pct']}%, {local['origin']})."
                    })
            except Exception:
                pass

            # 7. Retailer with most new promotions vs last week
            try:
                cur.execute("""
                    WITH dates AS (
                        SELECT MAX(d.date) as latest,
                               (SELECT MAX(d2.date) FROM dim_date d2
                                JOIN fact_price fp2 ON d2.date_id = fp2.date_id
                                WHERE d2.date < (SELECT MAX(d3.date) FROM dim_date d3 JOIN fact_price fp3 ON d3.date_id = fp3.date_id)) as previous
                        FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                    ),
                    latest_counts AS (
                        SELECT r.name, COUNT(*) as cnt
                        FROM fact_price fp
                        JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                        JOIN dim_date d ON fp.date_id = d.date_id
                        CROSS JOIN dates dt
                        WHERE d.date = dt.latest AND fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                        GROUP BY r.name
                    ),
                    prev_counts AS (
                        SELECT r.name, COUNT(*) as cnt
                        FROM fact_price fp
                        JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                        JOIN dim_date d ON fp.date_id = d.date_id
                        CROSS JOIN dates dt
                        WHERE d.date = dt.previous AND fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                        GROUP BY r.name
                    )
                    SELECT lc.name, lc.cnt as new_count, COALESCE(pc.cnt, 0) as old_count,
                           lc.cnt - COALESCE(pc.cnt, 0) as diff
                    FROM latest_counts lc
                    LEFT JOIN prev_counts pc ON lc.name = pc.name
                    ORDER BY diff DESC
                    LIMIT 1
                """)
                new_promo = cur.fetchone()
                if new_promo and new_promo['diff'] > 0:
                    insights.append({
                        'type': 'new_promos',
                        'icon': 'bullhorn',
                        'color': 'warning',
                        'text': f"{new_promo['name']} a {new_promo['diff']} nouvelles promotions cette semaine ({new_promo['new_count']} total vs {new_promo['old_count']} la semaine precedente)."
                    })
            except Exception:
                pass

            # 8. Most volatile product
            try:
                cur.execute("""
                    SELECT p.comparable_name, p.category,
                           ROUND(STDDEV(fp.price)::numeric, 2) as price_stddev,
                           ROUND(AVG(fp.price)::numeric, 2) as avg_price,
                           ROUND(MIN(fp.price)::numeric, 2) as min_price,
                           ROUND(MAX(fp.price)::numeric, 2) as max_price,
                           ROUND((STDDEV(fp.price) / AVG(fp.price) * 100)::numeric, 1) as cv_pct
                    FROM fact_price fp
                    JOIN dim_product p ON fp.product_id = p.product_id
                    WHERE fp.price IS NOT NULL AND p.category != 'Autre'
                    GROUP BY p.comparable_name, p.category
                    HAVING COUNT(DISTINCT fp.date_id) >= 5 AND AVG(fp.price) > 1
                    ORDER BY cv_pct DESC
                    LIMIT 1
                """)
                volatile = cur.fetchone()
                if volatile and float(volatile['cv_pct']) > 15:
                    insights.append({
                        'type': 'volatility',
                        'icon': 'chart-line',
                        'color': 'danger',
                        'text': f"Produit le plus volatile: {volatile['comparable_name'].title()} ({volatile['category']}) — prix entre {volatile['min_price']}$ et {volatile['max_price']}$ (variation de {volatile['cv_pct']}%)."
                    })
            except Exception:
                pass

        return jsonify({'insights': insights})
    except Exception as e:
        logger.error(f"Error in /api/trends/insights: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@api_bp.route('/api/health')
def health_check():
    """Health check endpoint"""
    conn = get_db_connection()
    if conn is not None:
        conn.close()
        return jsonify({'status': 'healthy', 'database': 'connected'}), 200
    else:
        return jsonify({'status': 'unhealthy', 'database': 'disconnected'}), 503


@api_bp.route('/api/trends/price-changes')
def price_changes():
    """Week-over-week price changes — biggest drops and increases."""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT DISTINCT d.date
                FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                ORDER BY d.date DESC
                LIMIT 2
            """)
            date_rows = cur.fetchall()
            if len(date_rows) < 2:
                return jsonify({'baisses': [], 'hausses': [], 'latest_date': None, 'previous_date': None})

            latest_date = date_rows[0]['date']
            previous_date = date_rows[1]['date']

            # Fetch all prices + quantities for both weeks
            cur.execute("""
                SELECT p.comparable_name, p.category,
                       fp.normalized_name as name,
                       fp.price, fp.quantity,
                       r.name as retailer,
                       d.date
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE d.date IN (%s, %s) AND fp.price IS NOT NULL AND p.category != 'Autre'
            """, (latest_date, previous_date))
            rows = cur.fetchall()

            # Group by comparable_name, then by week
            from collections import defaultdict
            by_product = defaultdict(lambda: {'latest': [], 'previous': [], 'category': '', 'name': ''})
            for r in rows:
                cn = r['comparable_name']
                entry = {
                    'price': float(r['price']),
                    'quantity': r['quantity'],
                    'category': r['category'],
                    'retailer': r['retailer'],
                }
                by_product[cn]['category'] = r['category']
                by_product[cn]['name'] = r['name']
                if r['date'] == latest_date:
                    by_product[cn]['latest'].append(entry)
                else:
                    by_product[cn]['previous'].append(entry)

            baisses = []
            hausses = []
            for cn, data in by_product.items():
                if not data['latest'] or not data['previous']:
                    continue

                # Tag each entry with its week before enriching together
                all_items = []
                for p in data['latest']:
                    p['_week'] = 'latest'
                    all_items.append(p)
                for p in data['previous']:
                    p['_week'] = 'previous'
                    all_items.append(p)

                # Enrich ALL items together so they share the same dominant unit
                enriched = enrich_with_unit_prices(list(all_items))

                # Split back by week, exclude mismatches
                latest_valid = [p for p in enriched if p['_week'] == 'latest' and not p.get('unit_mismatch') and p.get('unit_price')]
                prev_valid = [p for p in enriched if p['_week'] == 'previous' and not p.get('unit_mismatch') and p.get('unit_price')]
                if not latest_valid or not prev_valid:
                    continue

                best_latest = min(latest_valid, key=lambda x: x['unit_price'])
                best_prev = min(prev_valid, key=lambda x: x['unit_price'])

                up_latest = best_latest['unit_price']
                up_prev = best_prev['unit_price']
                if up_prev < 0.30:
                    continue

                pct = round((up_latest - up_prev) / up_prev * 100, 1)
                if abs(pct) <= 1 or abs(pct) > 60:
                    continue

                unit_label = best_latest.get('unit_label', '')

                item = {
                    'comparable_name': cn,
                    'name': data['name'],
                    'category': data['category'],
                    'retailers': list(set(p['retailer'] for p in data['latest'])),
                    'latest_price': round(best_latest['price'], 2),
                    'previous_price': round(best_prev['price'], 2),
                    'latest_unit_price': round(up_latest, 2),
                    'previous_unit_price': round(up_prev, 2),
                    'unit_label': unit_label,
                    'latest_quantity': best_latest.get('quantity', ''),
                    'previous_quantity': best_prev.get('quantity', ''),
                    'pct_change': pct,
                    'abs_change': round(best_latest['price'] - best_prev['price'], 2)
                }
                if pct < -1:
                    baisses.append(item)
                elif pct > 1:
                    hausses.append(item)

            baisses.sort(key=lambda x: x['pct_change'])
            hausses.sort(key=lambda x: x['pct_change'], reverse=True)

        return jsonify({
            'baisses': baisses[:50],
            'hausses': hausses[:50],
            'latest_date': str(latest_date),
            'previous_date': str(previous_date),
            'total_baisses': len(baisses),
            'total_hausses': len(hausses)
        })
    except Exception as e:
        logger.error(f"Error in /api/trends/price-changes: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@api_bp.route('/api/historique/product/<path:product_name>')
def historique_product(product_name):
    """Price history for a product across all retailers and weeks."""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Fetch normalized_name for display
            cur.execute("""
                SELECT fp.normalized_name FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                WHERE p.comparable_name = %s LIMIT 1
            """, (product_name,))
            dn = cur.fetchone()
            display_name = dn['normalized_name'] if dn else product_name

            # Full price history
            cur.execute("""
                SELECT r.name as retailer, d.date, fp.price, fp.regular_price
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE p.comparable_name = %s AND fp.price IS NOT NULL
                ORDER BY d.date, r.name
            """, (product_name,))
            rows = cur.fetchall()

            if not rows:
                return jsonify({'product_name': product_name, 'display_name': display_name, 'history': [], 'current': None, 'good_deal': None, 'avg_all_weeks': None})

            # Compute overall average
            all_prices = [float(r['price']) for r in rows]
            avg_all = round(sum(all_prices) / len(all_prices), 2) if all_prices else None

            # Current cheapest price
            cur.execute("""
                WITH latest_date AS (
                    SELECT MAX(d.date) as max_date
                    FROM dim_date d JOIN fact_price fp ON d.date_id = fp.date_id
                )
                SELECT fp.price, r.name as retailer, d.date
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                CROSS JOIN latest_date ld
                WHERE p.comparable_name = %s AND d.date = ld.max_date AND fp.price IS NOT NULL
                ORDER BY fp.price ASC
                LIMIT 1
            """, (product_name,))
            current = cur.fetchone()

            # Good deal indicator
            good_deal = None
            if current and avg_all:
                current_price = float(current['price'])
                pct_vs_avg = round((1 - current_price / avg_all) * 100, 1)
                if pct_vs_avg >= 15:
                    good_deal = {'verdict': 'excellent', 'pct': pct_vs_avg, 'text': f"Excellent prix! {pct_vs_avg}% sous la moyenne"}
                elif pct_vs_avg >= 5:
                    good_deal = {'verdict': 'good', 'pct': pct_vs_avg, 'text': f"Bon prix. {pct_vs_avg}% sous la moyenne"}
                elif pct_vs_avg >= -5:
                    good_deal = {'verdict': 'average', 'pct': pct_vs_avg, 'text': "Prix dans la moyenne"}
                else:
                    good_deal = {'verdict': 'bad', 'pct': pct_vs_avg, 'text': f"Prix eleve. {abs(pct_vs_avg)}% au-dessus de la moyenne"}

            history = []
            for r in rows:
                history.append({
                    'retailer': r['retailer'],
                    'date': str(r['date']),
                    'price': float(r['price']),
                    'regular_price': float(r['regular_price']) if r['regular_price'] else None
                })

        return jsonify({
            'product_name': product_name,
            'display_name': display_name,
            'history': history,
            'avg_all_weeks': avg_all,
            'current': {
                'price': float(current['price']),
                'retailer': current['retailer'],
                'date': str(current['date'])
            } if current else None,
            'good_deal': good_deal
        })
    except Exception as e:
        logger.error(f"Error in /api/historique/product: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@api_bp.route('/api/historique/category-trends')
def historique_category_trends():
    """Category-level inflation trends over all observed weeks."""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT p.category, d.date, ROUND(AVG(fp.price)::numeric, 2) as avg_price
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE fp.price IS NOT NULL AND p.category != 'Autre'
                GROUP BY p.category, d.date
                ORDER BY p.category, d.date
            """)
            rows = cur.fetchall()

            # Group by category
            from collections import defaultdict
            cat_data = defaultdict(list)
            for r in rows:
                cat_data[r['category']].append({'date': str(r['date']), 'avg_price': float(r['avg_price'])})

            trends = []
            for cat, points in cat_data.items():
                if len(points) >= 2:
                    first_avg = points[0]['avg_price']
                    last_avg = points[-1]['avg_price']
                    pct_change = round((last_avg - first_avg) / first_avg * 100, 1) if first_avg > 0 else 0
                    trends.append({
                        'category': cat,
                        'first_avg': first_avg,
                        'last_avg': last_avg,
                        'pct_change': pct_change,
                        'history': points
                    })

            trends.sort(key=lambda x: x['pct_change'], reverse=True)

        return jsonify({'trends': trends})
    except Exception as e:
        logger.error(f"Error in /api/historique/category-trends: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


@api_bp.route('/api/calendrier/product/<path:product_name>')
def calendrier_product(product_name):
    """Promotion calendar for a product — when was it on sale at each retailer."""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Fetch normalized_name for display
            cur.execute("""
                SELECT fp.normalized_name FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                WHERE p.comparable_name = %s LIMIT 1
            """, (product_name,))
            dn = cur.fetchone()
            display_name = dn['normalized_name'] if dn else product_name

            cur.execute("""
                SELECT r.name as retailer, d.date, fp.price, fp.regular_price,
                       CASE WHEN fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                            THEN true ELSE false END as on_promo,
                       CASE WHEN fp.regular_price IS NOT NULL AND fp.regular_price > fp.price
                            THEN ROUND((1 - fp.price / fp.regular_price) * 100)::int
                            ELSE NULL END as discount_pct
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.retailer_id = r.retailer_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE p.comparable_name = %s AND fp.price IS NOT NULL
                ORDER BY d.date, r.name
            """, (product_name,))
            rows = cur.fetchall()

            if not rows:
                return jsonify({'product_name': product_name, 'display_name': display_name, 'dates': [], 'retailers': [], 'grid': {}, 'prediction': None})

            grid = {}
            dates = set()
            promo_count = 0
            total_entries = 0

            for r in rows:
                ret = r['retailer']
                date = str(r['date'])
                dates.add(date)
                if ret not in grid:
                    grid[ret] = {}
                grid[ret][date] = {
                    'on_promo': r['on_promo'],
                    'price': float(r['price']),
                    'discount_pct': r['discount_pct']
                }
                if r['on_promo']:
                    promo_count += 1
                total_entries += 1

            sorted_dates = sorted(dates)

            prediction = None
            if total_entries > 0:
                promo_pct = round(promo_count / total_entries * 100)
                prediction = {
                    'promo_count': promo_count,
                    'total_observations': total_entries,
                    'promo_pct': promo_pct,
                    'text': f"Ce produit est en promotion {promo_pct}% du temps ({promo_count} fois sur {total_entries} observations)."
                }

            def formatPrice(n):
                return f"{n:.2f}".replace('.', ',') + '$'

            # Enriched analysis: best price ever, current status, recommendation
            all_prices = [grid[ret][date]['price'] for ret in grid for date in grid[ret]]
            best_price_ever = min(all_prices) if all_prices else None
            promo_discounts = [grid[ret][date]['discount_pct'] for ret in grid for date in grid[ret]
                               if grid[ret][date].get('on_promo') and grid[ret][date].get('discount_pct')]
            avg_discount = round(sum(promo_discounts) / len(promo_discounts)) if promo_discounts else None

            # Check if currently on sale (latest date)
            latest_date = sorted_dates[-1] if sorted_dates else None
            currently_on_sale = False
            current_best_price = None
            current_best_retailer = None
            if latest_date:
                for ret in grid:
                    cell = grid[ret].get(latest_date)
                    if cell:
                        if current_best_price is None or cell['price'] < current_best_price:
                            current_best_price = cell['price']
                            current_best_retailer = ret
                        if cell.get('on_promo'):
                            currently_on_sale = True

            # Build recommendation
            recommendation = None
            if best_price_ever and current_best_price:
                at_record = current_best_price <= best_price_ever * 1.02
                if currently_on_sale and at_record:
                    recommendation = {'action': 'buy', 'icon': 'cart-shopping', 'color': 'success',
                                      'text': f"Acheter maintenant! Prix au plus bas historique ({formatPrice(current_best_price)} chez {current_best_retailer})."}
                elif currently_on_sale:
                    recommendation = {'action': 'buy', 'icon': 'thumbs-up', 'color': 'success',
                                      'text': f"Bon moment pour acheter — en promotion chez {current_best_retailer} ({formatPrice(current_best_price)})."}
                elif promo_pct and promo_pct >= 40:
                    recommendation = {'action': 'wait', 'icon': 'clock', 'color': 'warning',
                                      'text': f"Attendre — ce produit est souvent en promo ({promo_pct}% du temps). Une promotion devrait arriver bientot."}
                elif promo_pct and promo_pct >= 15:
                    recommendation = {'action': 'neutral', 'icon': 'minus', 'color': 'secondary',
                                      'text': f"Moderement promu ({promo_pct}% du temps). Achetez si vous en avez besoin, sinon attendez."}
                else:
                    recommendation = {'action': 'buy', 'icon': 'basket-shopping', 'color': 'primary',
                                      'text': f"Ce produit est rarement en promotion. Achetez quand vous en avez besoin."}

        return jsonify({
            'product_name': product_name,
            'display_name': display_name,
            'dates': sorted_dates,
            'retailers': sorted(grid.keys()),
            'grid': grid,
            'prediction': prediction,
            'best_price_ever': round(best_price_ever, 2) if best_price_ever else None,
            'avg_discount_when_on_promo': avg_discount,
            'currently_on_sale': currently_on_sale,
            'current_best_price': round(current_best_price, 2) if current_best_price else None,
            'current_best_retailer': current_best_retailer,
            'recommendation': recommendation
        })
    except Exception as e:
        logger.error(f"Error in /api/calendrier/product: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()
