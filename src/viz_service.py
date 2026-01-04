#!/usr/bin/env python3
"""
Data Visualization Service - Flask web interface to view PostgreSQL data
Provides REST API and web dashboard for flyer data
"""

from flask import Flask, render_template, jsonify, request
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime
import os
import logging
import requests
import json

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Configuration
DB_HOST = os.getenv("POSTGRES_HOST", "localhost")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "app_db")
DB_USER = os.getenv("POSTGRES_USER", "app_user")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD", "app_password")
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")

INDICATOR_DESCRIPTIONS = {
    "CPI": "Indice des prix à la consommation (IPC) - Mesure l'évolution du niveau moyen des prix.",
    "GDP": "Produit intérieur brut (PIB) - Indicateur principal de l'activité économique.",
    "Unemployment Rate": "Taux de chômage - Pourcentage de la population active sans emploi.",
    "Interest Rate": "Taux directeur - Taux d'intérêt fixé par la Banque du Canada.",
    "Inflation Rate": "Taux d'inflation - Variation annuelle de l'IPC.",
    "Retail Sales": "Ventes au détail - Indicateur de la consommation des ménages.",
    "Housing Starts": "Mises en chantier - Indicateur du marché immobilier.",
    "Exchange Rate": "Taux de change (CAD/USD) - Valeur du dollar canadien.",
    "Stock Market Index": "Indice boursier (TSX) - Performance du marché boursier canadien."
}

def get_mistral_interpretation(indicator_name, history, growth_rate, current_value):
    """Get AI interpretation from Mistral"""
    if not MISTRAL_API_KEY:
        return "Configuration API manquante.", "Configuration API manquante."
    
    try:
        history_values = [h['value'] for h in history]
        year_growth = 0
        if len(history) >= 12:
            start = history[0]['value']
            end = history[-1]['value']
            if start != 0:
                year_growth = ((end - start) / start) * 100

        prompt = f"""
        Tu es un expert économiste vulgarisateur. Analyse l'indicateur '{indicator_name}' au Canada pour un citoyen ordinaire.
        
        Données:
        - Actuel: {current_value}
        - Variation 1 mois: {growth_rate}%
        - Variation 1 an: {year_growth:.2f}%
        - Tendance 12 mois: {history_values}
        
        Tâche: Retourne un objet JSON strict avec deux clés:
        1. "month": Interprétation de la variation mensuelle (max 2 phrases). Explique concrètement ce que cela signifie pour le portefeuille des gens.
        2. "year": Interprétation de la tendance annuelle (max 2 phrases). Donne une perspective globale simple.
        
        Contexte: Réponds impérativement en FRANÇAIS. Sois pédagogique, clair et évite le jargon complexe. Ne répète pas juste les chiffres, donne du sens.
        """
        
        headers = {
            "Authorization": f"Bearer {MISTRAL_API_KEY}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "mistral-tiny",
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.4
        }
        
        response = requests.post("https://api.mistral.ai/v1/chat/completions", headers=headers, json=payload)
        if response.status_code != 200:
            logger.error(f"Mistral API Error: {response.text}")
            return "Service indisponible.", "Service indisponible."
            
        content = response.json()['choices'][0]['message']['content']
        data = json.loads(content)
        return data.get('month', 'Non disponible'), data.get('year', 'Non disponible')
        
    except Exception as e:
        logger.error(f"Mistral Exception: {e}")
        return "Erreur d'analyse.", "Erreur d'analyse."

@app.route('/api/analysis/interpret', methods=['POST'])
def interpret_indicator():
    """Endpoint for async AI interpretation"""
    try:
        data = request.json
        name = data.get('name')
        history = data.get('history')
        growth_rate = data.get('growth_rate')
        current_value = data.get('current_value')
        
        month, year = get_mistral_interpretation(name, history, growth_rate, current_value)
        return jsonify({'month': month, 'year': year})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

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
                # Fetch latest economic indicators using DISTINCT ON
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
                
                # Format date for display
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


@app.route('/api/analysis/data')
def get_analysis_data():
    """Get data for analysis charts"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # 1. Retailer Price Evolution (Average price per date per retailer)
            cur.execute("""
                SELECT r.retailer_name, d.date, AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_retailer r ON fp.store_id = r.store_id
                JOIN dim_date d ON fp.date_id = d.date_id
                GROUP BY r.retailer_name, d.date
                ORDER BY d.date
            """)
            retailer_data = cur.fetchall()
            
            # 2. All Economic Indicators (Last 12 points for each)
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
            
            # Process indicators into a structured format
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

            # Calculate growth rates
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
                
                # Initialize interpretation fields (will be filled by async calls)
                info['interpretation_month'] = None
                info['interpretation_year'] = None

            # 3. Category Average Prices (Most recent date)
            cur.execute("""
                SELECT p.category, AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                WHERE fp.date_id = (SELECT MAX(date_id) FROM fact_price)
                GROUP BY p.category
                ORDER BY avg_price DESC
            """)
            category_data = cur.fetchall()
            
            # 4. Detailed Category Analysis (Retailer x Category x Date)
            cur.execute("""
                SELECT 
                    r.retailer_name, 
                    p.category, 
                    d.date, 
                    AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_retailer r ON fp.store_id = r.store_id
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_date d ON fp.date_id = d.date_id
                GROUP BY r.retailer_name, p.category, d.date
                ORDER BY d.date
            """)
            detailed_analysis = cur.fetchall()

            # 5. Category Inflation Data (Category x Date, all retailers combined)
            cur.execute("""
                SELECT 
                    p.category, 
                    d.date, 
                    AVG(fp.price) as avg_price
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_date d ON fp.date_id = d.date_id
                GROUP BY p.category, d.date
                ORDER BY d.date
            """)
            category_inflation_data = cur.fetchall()

            # Format dates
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
            # Total products
            cur.execute("SELECT COUNT(*) as count FROM fact_price")
            total_products = cur.fetchone()['count']
            
            # Retailers
            cur.execute("SELECT DISTINCT retailer_name FROM dim_retailer")
            retailers = [r['retailer_name'] for r in cur.fetchall()]
            
            # Dates
            cur.execute("""
                SELECT DISTINCT d.date 
                FROM dim_date d
                JOIN fact_price fp ON d.date_id = fp.date_id
                ORDER BY d.date DESC
            """)
            dates = [str(d['date']) for d in cur.fetchall()]
            
            # Last updated
            cur.execute("SELECT MAX(extracted_at) as last_updated FROM fact_price")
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
        # Get query parameters
        retailer = request.args.get('retailer')
        date = request.args.get('date')
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 50))
        offset = (page - 1) * limit
        
        query = """
            SELECT 
                p.product_name as name,
                p.category,
                p.unit_standard as unit,
                fp.price,
                fp.confidence,
                r.retailer_name as retailer,
                d.date
            FROM fact_price fp
            JOIN dim_product p ON fp.product_id = p.product_id
            JOIN dim_retailer r ON fp.store_id = r.store_id
            JOIN dim_date d ON fp.date_id = d.date_id
            WHERE 1=1
        """
        params = []
        
        if retailer:
            query += " AND r.retailer_name = %s"
            params.append(retailer)
        if date:
            query += " AND d.date = %s"
            params.append(date)
            
        # Count query
        count_query = f"SELECT COUNT(*) as total FROM ({query}) as subquery"
        
        # Data query
        query += " ORDER BY fp.extracted_at DESC LIMIT %s OFFSET %s"
        data_params = params + [limit, offset]
        
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Get total count
            cur.execute(count_query, params)
            total = cur.fetchone()['total']
            
            # Get data
            cur.execute(query, data_params)
            products = cur.fetchall()
            
            # Convert date objects to string and Decimals to float
            for p in products:
                p['date'] = str(p['date'])
                if p.get('price') is not None:
                    p['price'] = float(p['price'])
                if p.get('confidence') is not None:
                    p['confidence'] = float(p['confidence'])
                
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
    """Get list of retailers in database"""
    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT DISTINCT retailer_name FROM dim_retailer ORDER BY retailer_name")
            retailers = [r['retailer_name'] for r in cur.fetchall()]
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
                JOIN dim_retailer r ON fp.store_id = r.store_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE r.retailer_name = %s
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
                SELECT DISTINCT product_name
                FROM dim_product
                WHERE product_name ILIKE %s
                LIMIT 10
            """, (f'%{query_text}%',))
            suggestions = [row['product_name'] for row in cur.fetchall()]
            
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
                    p.product_name as name,
                    p.category,
                    p.unit_standard as unit,
                    fp.price,
                    fp.confidence,
                    r.retailer_name as retailer,
                    d.date,
                    fp.raw_text
                FROM fact_price fp
                JOIN dim_product p ON fp.product_id = p.product_id
                JOIN dim_retailer r ON fp.store_id = r.store_id
                JOIN dim_date d ON fp.date_id = d.date_id
                WHERE fp.raw_text ILIKE %s OR p.product_name ILIKE %s
                ORDER BY fp.extracted_at DESC
                LIMIT 100
            """, (f'%{query_text}%', f'%{query_text}%'))
            results = cur.fetchall()
            
            for p in results:
                p['date'] = str(p['date'])
                if p.get('price') is not None:
                    p['price'] = float(p['price'])
                if p.get('confidence') is not None:
                    p['confidence'] = float(p['confidence'])
                
        return jsonify({'results': results})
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
