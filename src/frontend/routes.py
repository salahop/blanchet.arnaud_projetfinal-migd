#!/usr/bin/env python3
"""
Frontend routes — HTML pages served by the visualization service.

All routes render Jinja2 templates. The dashboard route queries
the database for economic indicators; all other pages are static
template renders that fetch data client-side via the API.
"""

from flask import Blueprint, render_template, redirect, url_for
from psycopg2.extras import RealDictCursor
from src.helpers import get_db_connection
import logging

logger = logging.getLogger(__name__)

frontend_bp = Blueprint('frontend', __name__)


@frontend_bp.route('/')
def home():
    """Redirect home to deals page"""
    return redirect(url_for('frontend.deals'))


@frontend_bp.route('/dashboard')
def dashboard():
    """Dashboard with economic indicators"""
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

    return render_template('dashboard.html', indicators=indicators, active_page='dashboard')


@frontend_bp.route('/analysis')
def analysis():
    """Legacy analysis page"""
    return render_template('analysis.html')


@frontend_bp.route('/deals')
def deals():
    """Aubaines page — best current deals"""
    return render_template('deals.html', active_page='deals')


@frontend_bp.route('/compare')
def compare():
    """Comparateur page — cross-retailer price comparison"""
    return render_template('compare.html', active_page='compare')


@frontend_bp.route('/basket')
def basket():
    """Panier page — shopping list cost optimizer"""
    return render_template('basket.html', active_page='basket')


@frontend_bp.route('/trends')
def trends():
    """Tendances page — price trends and insights"""
    return render_template('trends.html', active_page='trends')


@frontend_bp.route('/admin')
def admin():
    """Admin page — browse all products in the database"""
    return render_template('admin.html', active_page='admin')



@frontend_bp.route('/calendrier')
def calendrier():
    """Promotion calendar — when to buy"""
    return render_template('calendrier.html', active_page='calendrier')


@frontend_bp.route('/changements')
def changements():
    """Price changes page — week-over-week price changes"""
    return render_template('changements.html', active_page='changements')


@frontend_bp.route('/normalization')
def normalization():
    """Normalization quality dashboard"""
    return render_template('normalization.html', active_page='normalization')


@frontend_bp.route('/explorer')
def explorer():
    """Category deep-dive explorer"""
    return render_template('explorer.html', active_page='explorer')


@frontend_bp.route('/monmart')
def monmart():
    """Le coin de Mon Mart — alcoholic beverages"""
    return render_template('monmart.html', active_page='monmart')
