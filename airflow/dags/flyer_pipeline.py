"""
DAG: Pipeline de circulaires — Téléchargement, extraction, normalisation et chargement BD.

Exécution hebdomadaire le jeudi.
Quatre étapes séquentielles :
  1. Télécharger les nouvelles circulaires PDF
  2. Extraire les produits via VLM (GPT-5.2)
  3. Normaliser les noms pour comparaison inter-détaillants
  4. Charger les données normalisées dans PostgreSQL
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator

PROJECT_DIR = "/opt/airflow/project"

default_args = {
    "owner": "airflow",
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="flyer_pipeline",
    default_args=default_args,
    description="Téléchargement, extraction, normalisation et chargement BD des circulaires",
    schedule_interval="0 8 * * 4",  # Every Thursday at 8am
    start_date=datetime(2026, 2, 1),
    catchup=False,
    tags=["flyers", "extraction", "normalization", "database"],
) as dag:

    download_flyers = BashOperator(
        task_id="download_flyers",
        bash_command=f"python {PROJECT_DIR}/src/download_flyers.py",
    )

    extract_products = BashOperator(
        task_id="extract_products",
        bash_command=f"python {PROJECT_DIR}/run_batch_extraction.py --concurrency 4",
        execution_timeout=timedelta(hours=4),
    )

    normalize_products = BashOperator(
        task_id="normalize_products",
        bash_command=f"python {PROJECT_DIR}/normalize_outputs.py --concurrency 4",
        execution_timeout=timedelta(minutes=30),
    )

    load_database = BashOperator(
        task_id="load_database",
        bash_command=f"python {PROJECT_DIR}/src/load_db.py --reset",
        execution_timeout=timedelta(minutes=10),
    )

    download_flyers >> extract_products >> normalize_products >> load_database
