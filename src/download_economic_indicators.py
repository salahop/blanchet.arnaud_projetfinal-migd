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
BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "data" / "economic_indicators"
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
        # Increased timeout to 120s as StatCan API can be slow
        response = requests.post(API_URL, data=json.dumps(payload_obj), headers=headers, timeout=120)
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

def save_data(new_data):
    """Sauvegarde les données en JSON en mode append (concaténation sans doublons)"""
    if not new_data:
        logger.warning("Aucune donnée à sauvegarder.")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    existing_data = []
    if OUTPUT_FILE.exists():
        try:
            with open(OUTPUT_FILE, 'r', encoding='utf-8') as f:
                content = f.read()
                if content.strip():
                    existing_data = json.loads(content)
        except Exception as e:
            logger.warning(f"Impossible de lire le fichier existant {OUTPUT_FILE}: {e}")
            existing_data = []

    # Création d'un dictionnaire pour dédoublonner (clé: indicateur + date)
    data_map = {}
    
    # Charger les données existantes
    for item in existing_data:
        key = (item.get('indicator'), item.get('date'))
        data_map[key] = item
        
    # Ajouter/Mettre à jour avec les nouvelles données
    added_count = 0
    updated_count = 0
    
    for item in new_data:
        key = (item.get('indicator'), item.get('date'))
        if key not in data_map:
            data_map[key] = item
            added_count += 1
        elif data_map[key] != item:
             # Mise à jour si les données sont différentes (ex: révision StatCan)
             data_map[key] = item
             updated_count += 1
            
    # Reconvertir en liste
    final_data = list(data_map.values())
    
    # Tri par date puis par indicateur
    final_data.sort(key=lambda x: (x.get('date', ''), x.get('indicator', '')))
    
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(final_data, f, indent=2, ensure_ascii=False)
        
    logger.info(f"✓ Sauvegardé {len(final_data)} points au total (+{added_count} nouveaux, {updated_count} mis à jour) dans {OUTPUT_FILE}")

def main():
    # Par défaut, on demande 12 mois.
    # Comme le script gère maintenant l'append, on peut demander juste les derniers mois
    # pour mettre à jour, sans avoir besoin de tout re-télécharger à chaque fois.
    data = fetch_statcan_data(months=12)
    save_data(data)

if __name__ == "__main__":
    main()
