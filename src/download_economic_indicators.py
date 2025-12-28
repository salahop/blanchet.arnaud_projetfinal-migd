#!/usr/bin/env python3
"""
Script pour télécharger les indicateurs économiques canadiens depuis Statistique Canada.
Focalisé sur l'IPC (Global, Alimentaire) et autres métriques pour l'analyse de l'inflation.

Source: Service de données Web (WDS) de Statistique Canada
"""

import json
import logging
import requests
from pathlib import Path
from datetime import datetime

# Configuration du logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Configuration
OUTPUT_DIR = Path("data/economic_indicators")
OUTPUT_FILE = OUTPUT_DIR / "statcan_indicators.json"

# Endpoint API StatCan
# Note: The "getDataFromVectorsAndLatestNPeriods" endpoint is notoriously finicky.
# Switching to "getDataFromVectorsAndReferencePeriod" which is often more stable,
# or checking if the URL is correct.
# Actually, let's try the GET method if POST fails, but WDS is mostly POST.
# Let's try a simpler endpoint to verify connectivity: "getCubeMetadata"
API_URL = "https://www150.statcan.gc.ca/t1/wds/rest/getDataFromVectorsAndLatestNPeriods"

# Vecteurs à récupérer
# Table 18-10-0004-01: Indice des prix à la consommation (IPC), mensuel, non désaisonnalisé
# Table 33-10-0163-01: Taux de change mensuels moyens
INDICATORS = {
    "v41690973": "IPC_Ensemble",                    # CPI All-items
    "v41690974": "IPC_Aliments",                    # CPI Food
    "v41690975": "IPC_Aliments_magasin",            # CPI Food purchased from stores (Best benchmark)
    "v41690976": "IPC_Aliments_restaurant",         # CPI Food purchased from restaurants
    "v41691170": "IPC_Essence",                     # CPI Gasoline (Transport costs)
    "v111666275": "Taux_Change_USD_CAD",            # Exchange Rate USD to CAD (Monthly Avg)
    "v65201210": "PIB_Mensuel_Total"                # GDP Monthly (All industries, Chained 2017 dollars)
}

def fetch_statcan_data(months=120):
    """
    Récupère les N derniers mois de données pour les vecteurs définis.
    Par défaut: 120 mois (10 ans) pour l'historique.
    """
    logger.info(f"Téléchargement des données StatCan (derniers {months} mois)...")
    
    # Préparation de la requête
    # Ensure vector IDs are integers if the API expects them, but documentation says strings "v..."
    # Let's try to debug the payload by printing it if it fails.
    payload_obj = [{"vectorId": int(v[1:]) if v.startswith('v') else v, "latestN": months} for v in INDICATORS.keys()]
    
    # Reverting to standard headers but ensuring payload is correct
    headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }
    
    try:
        # The API might expect vectorId as numeric without 'v'? 
        # Documentation says: vectorId (int) - The vector identifier.
        # So "v41690973" should be 41690973.
        response = requests.post(API_URL, data=json.dumps(payload_obj), headers=headers, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        results = []
        
        for item in data:
            status = item.get("status")
            if status != "SUCCESS":
                logger.warning(f"Échec récupération vecteur: {status}")
                continue
            
            vector_id = item.get("object", {}).get("vectorId")
            # The API returns int (e.g. 41690973), but our keys are "v41690973"
            v_key = f"v{vector_id}"
            series_name = INDICATORS.get(v_key, v_key)
            
            points = item.get("object", {}).get("vectorDataPoint", [])
            
            for point in points:
                results.append({
                    "date": point.get("refPer"),
                    "value": point.get("value"),
                    "indicator": series_name,
                    "vector_id": vector_id,
                    "release_date": point.get("releaseTime")
                })
                
        return results

    except Exception as e:
        logger.error(f"Erreur lors du téléchargement: {e}")
        return []

def save_data(data):
    """Sauvegarde les données en JSON"""
    if not data:
        logger.warning("Aucune donnée à sauvegarder.")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    # Tri par date puis par indicateur
    data.sort(key=lambda x: (x['date'], x['indicator']))
    
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        
    logger.info(f"✓ Sauvegardé {len(data)} points de données dans {OUTPUT_FILE}")

def main():
    # Récupérer 12 mois d'historique pour permettre des comparaisons court terme
    data = fetch_statcan_data(months=12)
    save_data(data)

if __name__ == "__main__":
    main()
