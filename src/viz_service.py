#!/usr/bin/env python3
"""
Data Visualization Service - Flask web interface for flyer price analysis.
Reads from PostgreSQL (loaded by src/load_db.py).
"""

from flask import Flask, render_template, jsonify, request
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime
import os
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
    """Analysis page for inflation and comparisons"""
    return render_template('analysis.html')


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
            cur.execute("SELECT DISTINCT category FROM dim_product ORDER BY category")
            categories = [r['category'] for r in cur.fetchall()]
        return jsonify({'categories': categories})
    except Exception as e:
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
