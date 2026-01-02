#!/usr/bin/env python3
"""
Script d'initialisation de la base de données PostgreSQL et de chargement des données JSON.
Ce script crée le schéma relationnel (3NF) et importe les données des circulaires et indicateurs économiques.
"""

import json
import os
import logging
import re
import psycopg2
from psycopg2.extras import execute_values
from pathlib import Path
from datetime import datetime

# Configuration du logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Configuration de la base de données
# Valeurs par défaut correspondant au docker-compose.yml
DB_HOST = os.getenv("POSTGRES_HOST", "localhost")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "app_db")
DB_USER = os.getenv("POSTGRES_USER", "app_user")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD", "app_password")

# Chemins des données
DATA_DIR = Path("data")
FLYERS_OUTPUT_DIR = DATA_DIR / "output"
ECON_INDICATORS_FILE = DATA_DIR / "economic_indicators" / "statcan_indicators.json"

def get_db_connection():
    """Établit une connexion à la base de données PostgreSQL."""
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
        logger.error(f"Erreur de connexion à la base de données: {e}")
        return None

def create_schema(conn):
    """Crée le schéma de la base de données (tables, index, contraintes)."""
    with conn.cursor() as cur:
        logger.info("Création du schéma de base de données...")

        # 1. dim_date
        cur.execute("""
            CREATE TABLE IF NOT EXISTS dim_date (
                date_id INT PRIMARY KEY, -- Format YYYYMMDD
                date DATE NOT NULL,
                semaine INT,
                mois INT,
                annee INT,
                trimestre INT
            );
        """)

        # 2. dim_retailer
        cur.execute("""
            CREATE TABLE IF NOT EXISTS dim_retailer (
                store_id SERIAL PRIMARY KEY,
                retailer_name VARCHAR(100) UNIQUE NOT NULL,
                source_type VARCHAR(50) DEFAULT 'flyer'
            );
        """)

        # 3. dim_product
        # On utilise (product_name, unit_standard) comme clé unique logique pour éviter les doublons
        cur.execute("""
            CREATE TABLE IF NOT EXISTS dim_product (
                product_id SERIAL PRIMARY KEY,
                product_name VARCHAR(255) NOT NULL,
                category VARCHAR(100),
                sub_category VARCHAR(100),
                unit_standard VARCHAR(50),
                pricing_basis VARCHAR(50),
                UNIQUE(product_name, unit_standard) 
            );
        """)

        # 4. fact_price
        cur.execute("""
            CREATE TABLE IF NOT EXISTS fact_price (
                price_id SERIAL PRIMARY KEY,
                product_id INT REFERENCES dim_product(product_id),
                store_id INT REFERENCES dim_retailer(store_id),
                date_id INT REFERENCES dim_date(date_id),
                price DECIMAL(10, 2),
                unit_price_standard DECIMAL(10, 2), -- Prix normalisé si possible
                raw_text TEXT,
                confidence DECIMAL(5, 4),
                page_num INT,
                extracted_at TIMESTAMP,
                UNIQUE(product_id, store_id, date_id, page_num) -- Évite les doublons exacts
            );
        """)

        # 5. fact_economic_indicators (Extension pour les données StatCan)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS fact_economic_indicators (
                indicator_id SERIAL PRIMARY KEY,
                date_id INT REFERENCES dim_date(date_id),
                indicator_name VARCHAR(100) NOT NULL,
                value DECIMAL(20, 4),
                vector_id VARCHAR(50),
                release_date TIMESTAMP,
                UNIQUE(date_id, vector_id)
            );
        """)

        # Index pour la performance
        cur.execute("CREATE INDEX IF NOT EXISTS idx_fact_price_date ON fact_price(date_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_fact_price_product ON fact_price(product_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_fact_price_store ON fact_price(store_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_dim_product_name ON dim_product(product_name);")

        conn.commit()
        logger.info("Schéma créé avec succès.")

def get_or_create_date(conn, date_obj):
    """Récupère ou crée une entrée dans dim_date."""
    date_id = int(date_obj.strftime('%Y%m%d'))
    
    with conn.cursor() as cur:
        # Vérifier si la date existe
        cur.execute("SELECT date_id FROM dim_date WHERE date_id = %s", (date_id,))
        res = cur.fetchone()
        if res:
            return date_id
        
        # Sinon, l'insérer
        semaine = date_obj.isocalendar()[1]
        mois = date_obj.month
        annee = date_obj.year
        trimestre = (mois - 1) // 3 + 1
        
        cur.execute("""
            INSERT INTO dim_date (date_id, date, semaine, mois, annee, trimestre)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (date_id) DO NOTHING
        """, (date_id, date_obj, semaine, mois, annee, trimestre))
        conn.commit()
        return date_id

def get_or_create_retailer(conn, retailer_name):
    """Récupère ou crée un détaillant."""
    retailer_name = retailer_name.lower().strip()
    with conn.cursor() as cur:
        cur.execute("SELECT store_id FROM dim_retailer WHERE retailer_name = %s", (retailer_name,))
        res = cur.fetchone()
        if res:
            return res[0]
        
        cur.execute("""
            INSERT INTO dim_retailer (retailer_name, source_type)
            VALUES (%s, 'flyer')
            RETURNING store_id
        """, (retailer_name,))
        conn.commit()
        return cur.fetchone()[0]

def get_or_create_product(conn, product_data):
    """Récupère ou crée un produit."""
    name = product_data.get('name', 'Unknown').strip()
    category = product_data.get('category', 'Uncategorized')
    unit = product_data.get('unit') # Peut être None
    
    # Normalisation simple
    if unit:
        unit = unit.lower().strip()
    else:
        unit = 'unknown'

    with conn.cursor() as cur:
        cur.execute("""
            SELECT product_id FROM dim_product 
            WHERE product_name = %s AND unit_standard = %s
        """, (name, unit))
        res = cur.fetchone()
        if res:
            return res[0]
        
        cur.execute("""
            INSERT INTO dim_product (product_name, category, unit_standard)
            VALUES (%s, %s, %s)
            RETURNING product_id
        """, (name, category, unit))
        conn.commit()
        return cur.fetchone()[0]

def load_flyer_data(conn):
    """Charge les données des fichiers JSON de circulaires."""
    json_files = sorted(FLYERS_OUTPUT_DIR.glob("*.json"))
    # Exclude non-flyer JSON files (like economic indicators)
    json_files = [f for f in json_files if not f.name.startswith('statcan')]
    if not json_files:
        logger.warning("Aucun fichier JSON de circulaire trouvé.")
        return

    logger.info(f"Chargement de {len(json_files)} fichiers de circulaires...")
    
    total_inserted = 0
    
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                products = json.load(f)
            
            if not products:
                continue

            # Extraire la date et le détaillant du premier produit ou du nom de fichier
            # Format attendu dans le JSON: 'date': '20251217'
            first_prod = products[0]
            date_str = first_prod.get('date')
            retailer_name = first_prod.get('retailer')
            
            if not date_str or not retailer_name:
                logger.warning(f"Métadonnées manquantes dans {json_file.name}, saut.")
                continue

            # Conversion date
            try:
                date_obj = datetime.strptime(date_str, '%Y%m%d')
            except ValueError:
                logger.warning(f"Format de date invalide {date_str} dans {json_file.name}")
                continue

            # IDs de dimension
            date_id = get_or_create_date(conn, date_obj)
            store_id = get_or_create_retailer(conn, retailer_name)

            # Préparation des insertions fact_price
            for p in products:
                product_id = get_or_create_product(conn, p)
                
                price = p.get('price')
                confidence = p.get('confidence')
                raw_text = p.get('raw_text')
                page_num = p.get('page')
                extracted_at = p.get('extracted_at')

                # Nettoyage prix (parfois string ou float)
                if isinstance(price, str):
                    try:
                        price = float(re.sub(r'[^\d.]', '', price))
                    except:
                        price = None
                
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO fact_price (
                            product_id, store_id, date_id, price, raw_text, confidence, page_num, extracted_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (product_id, store_id, date_id, page_num) DO UPDATE
                        SET price = EXCLUDED.price,
                            confidence = EXCLUDED.confidence,
                            extracted_at = EXCLUDED.extracted_at
                    """, (product_id, store_id, date_id, price, raw_text, confidence, page_num, extracted_at))
            
            conn.commit()
            total_inserted += len(products)
            logger.info(f"  ✓ {json_file.name}: {len(products)} produits chargés.")

        except Exception as e:
            logger.error(f"Erreur lors du traitement de {json_file.name}: {e}")
            conn.rollback()

    logger.info(f"Total produits insérés: {total_inserted}")

def load_economic_indicators(conn):
    """Charge les indicateurs économiques de StatCan."""
    if not ECON_INDICATORS_FILE.exists():
        logger.warning("Fichier d'indicateurs économiques introuvable.")
        return

    logger.info("Chargement des indicateurs économiques...")
    try:
        with open(ECON_INDICATORS_FILE, 'r', encoding='utf-8') as f:
            indicators = json.load(f)
        
        count = 0
        for ind in indicators:
            # Format date: "2024-11-01"
            date_str = ind.get('date')
            try:
                date_obj = datetime.strptime(date_str, '%Y-%m-%d')
            except ValueError:
                continue

            date_id = get_or_create_date(conn, date_obj)
            
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO fact_economic_indicators (
                        date_id, indicator_name, value, vector_id, release_date
                    ) VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (date_id, vector_id) DO UPDATE
                    SET value = EXCLUDED.value,
                        release_date = EXCLUDED.release_date
                """, (
                    date_id,
                    ind.get('indicator'),
                    ind.get('value'),
                    str(ind.get('vector_id')),
                    ind.get('release_date')
                ))
            count += 1
        
        conn.commit()
        logger.info(f"✓ {count} indicateurs économiques chargés.")

    except Exception as e:
        logger.error(f"Erreur lors du chargement des indicateurs: {e}")
        conn.rollback()

def main():
    conn = get_db_connection()
    if not conn:
        logger.error("Impossible de se connecter à la base de données. Vérifiez que le conteneur Postgres est lancé.")
        return

    try:
        create_schema(conn)
        load_flyer_data(conn)
        load_economic_indicators(conn)
    finally:
        conn.close()
        logger.info("Connexion fermée.")

if __name__ == "__main__":
    main()
