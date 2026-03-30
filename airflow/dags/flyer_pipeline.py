"""
DAG: Pipeline hebdomadaire de circulaires.

Exécution : chaque jeudi à 2h du matin.
Utilise l'orchestrateur unifié run_weekly_pipeline.py qui enchaîne :
  1. Téléchargement des circulaires PDF
  2. Extraction VLM (OpenAI GPT-5.2)
  3. Normalisation (Mistral LLM + post-traitement local)
  4. Chargement PostgreSQL
  5. Smoke tests (endpoints API + pytest)

L'orchestrateur gère ses propres retries, quality gates et cost tracking.
catchup=True : si le PC était éteint à 2h, le pipeline s'exécute au réveil.
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator

PROJECT_DIR = "/opt/airflow/project"

default_args = {
    "owner": "airflow",
    "retries": 0,  # run_weekly_pipeline.py gère ses propres retries
    "retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(hours=4),
}

with DAG(
    dag_id="flyer_pipeline",
    default_args=default_args,
    description="Pipeline hebdomadaire: téléchargement, extraction, normalisation et chargement BD",
    schedule_interval="0 4 * * 4",  # Chaque jeudi à 4h du matin
    start_date=datetime(2026, 3, 1),
    catchup=True,  # Exécuter les runs manqués au réveil du PC
    max_active_runs=1,  # Un seul pipeline à la fois
    tags=["flyers", "pipeline"],
) as dag:

    run_pipeline = BashOperator(
        task_id="run_weekly_pipeline",
        bash_command=f"cd {PROJECT_DIR} && python run_weekly_pipeline.py --skip-notify",
        append_env=True,
        env={
            "PYTHONPATH": PROJECT_DIR,
            "PIPELINE_VIZ_URL": "http://viz-service:5000",
        },
    )
