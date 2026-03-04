# Système de collecte et d'analyse de circulaires d'épiceries du Québec

Projet final du cours MIGD (Session 7) — UQAM

Un système complet pour collecter automatiquement les circulaires d'épiceries québécoises, en extraire les données produits à l'aide de modèles de vision (VLM), et visualiser les tendances de prix dans un tableau de bord web.

## Détaillants supportés

- Adonis
- IGA
- Maxi
- Metro
- Provigo
- Super C

## Fonctionnalités

- **Téléchargement automatique** des circulaires PDF depuis les sites web des détaillants
- **Extraction par VLM** (GPT-5.2) en 6 étapes : noms, origines, quantités, prix de vente, prix réguliers, validation
- **Normalisation cross-détaillants** (Mistral Large 3) : catégorisation, noms normalisés, prix unitaires, correspondance inter-magasins
- **Tableau de bord Flask** avec 9 pages : aubaines, comparateur, panier d'épicerie, tendances, historique, calendrier des promotions, qualité de normalisation, admin, indicateurs économiques
- **Panier d'épicerie intelligent** : choix du détaillant, prix réguliers estimés pour les produits hors circulaire, calcul d'économies vs prix régulier
- **Benchmarking** automatisé avec comparaison floue contre des fichiers de vérité terrain
- **Chatbot IA** intégré (GPT-4.1-mini, function calling, 10 outils) pour naviguer et interagir en langage naturel
- **Pipeline hebdomadaire automatisé** avec Docker, qualité gates, notifications, et tracking de coûts
- **Stockage PostgreSQL** en schéma étoile (dim_product, dim_retailer, dim_date, fact_price)
- **Déploiement production** sur Railway avec domaine custom (www.nutriprix.ca)

## Architecture du pipeline d'extraction

L'extraction se fait en 6 étapes séquentielles, chacune ciblant un seul attribut pour maximiser la précision :

| Étape | Description |
|-------|-------------|
| 1 | Extraction des noms de produits (rappel ~95%) |
| 2 | Extraction des pays d'origine (produits frais) |
| 3 | Extraction des quantités (lb, kg, g, unité) |
| 4 | Extraction des prix de vente |
| 5 | Extraction des prix réguliers (vote multi-température + auto-correction) |
| 6 | Validation : déduplication, ré-extraction des origines/prix manquants, ensemble cross-provider |

Les images sont divisées en sections superposées pour réduire la confusion sur les pages denses. L'étape 5 utilise un vote majoritaire à 3 températures (0.1, 0.3, 0.5) pour filtrer les erreurs aléatoires de lecture de chiffres, suivi d'une auto-correction en deux passes. L'étape 6 utilise Anthropic Claude comme second VLM en extraction aveugle (sans biais d'ancrage) pour valider les résultats.

## Prérequis

- Python 3.12+
- Clé API OpenAI (GPT-5.2)
- Clé API Anthropic (Claude Sonnet, pour la vérification par ensemble)
- poppler (pour pdf2image)
- Clé API Mistral (Mistral Large 3, pour la normalisation)
- Docker et Docker Compose (optionnel, pour le déploiement local)

## Installation

```bash
# Cloner le dépôt
git clone https://gitlab.info.uqam.ca/blanchet.arnaud/projetfinal-migd.git
cd projetfinal-migd

# Créer un environnement virtuel
python3 -m venv .venv
source .venv/bin/activate

# Installer les dépendances
pip install -r requirements.txt

# Configurer les clés API
export OPENAI_API_KEY="sk-..."
export ANTHROPIC_API_KEY="sk-ant-..."
```

## Utilisation

### Télécharger les circulaires

```bash
python3 src/download_flyers.py
```

### Extraire les données d'une circulaire

```bash
# Une seule page
python3 run_extraction.py --pdf data/flyers/adonis_20260212.pdf --retailer adonis --date 20260212 --page 3

# Plusieurs pages
python3 run_extraction.py --pdf data/flyers/adonis_20260212.pdf --retailer adonis --date 20260212 --pages 1 2 3

# Toutes les pages
python3 run_extraction.py --pdf data/flyers/adonis_20260212.pdf --retailer adonis --date 20260212 --all

# Mode debug
python3 run_extraction.py --pdf data/flyers/adonis_20260212.pdf --retailer adonis --date 20260212 --page 3 --debug
```

### Lancer le tableau de bord

```bash
python3 src/viz_service.py
# Ouvrir http://localhost:5000
```

### Avec Docker (local)

```bash
docker compose -f config/docker-compose.yml up -d
# Ouvrir http://localhost:5001
```

### En production (Railway)

Le site est déployé sur Railway : [www.nutriprix.ca](https://www.nutriprix.ca)

Voir [DEPLOYMENT.md](DEPLOYMENT.md) pour les instructions complètes de déploiement et de mise à jour.

### Exécuter le benchmark

```bash
python3 scripts/benchmark_accuracy_gpt52.py
# Résultats écrits dans docs/ACCURACY_REPORT_GPT52.md
```

## Format de sortie

Les données extraites sont sauvegardées dans `data/output/{détaillant}_{date}_page{N}.json` :

```json
{
  "products": [
    {
      "name": "Avocats",
      "origin": "Mexique",
      "quantity": "6 unité",
      "price": 3.99,
      "regular_price": 5.99,
      "retailer": "adonis",
      "date": "20260212",
      "page": 3
    }
  ],
  "_validation_completed": true
}
```

## Résultats de précision

Benchmark GPT-5.2 sur 6 pages de circulaires du 20260212 (une par détaillant, 141 produits vérifiés manuellement) :

| Attribut | Précision |
|----------|-----------|
| Rappel des noms | 94,3% |
| Précision des noms | 86,4% |
| Origines | 85,7% |
| Quantités | 91,0% |
| Prix de vente | 96,2% |
| Prix réguliers | 85,7% |

Détails par détaillant :

| Détaillant | Noms | Origines | Quantités | Prix vente | Prix rég. |
|------------|------|----------|-----------|------------|-----------|
| Adonis | 100% | 87,1% | 90,3% | 96,8% | 96,8% |
| IGA | 95,5% | 100% | 85,7% | 95,2% | 92,9% |
| Maxi | 88,0% | 66,7% | 95,5% | 100% | N/A |
| Metro | 94,7% | 75,0% | 77,8% | 94,4% | 64,7% |
| Provigo | 90,5% | 83,3% | 100% | 100% | N/A |
| Super C | 95,7% | 85,0% | 95,5% | 90,9% | 81,8% |

## Structure du projet

```
projetfinal-migd/
├── run_weekly_pipeline.py         # Orchestrateur principal du pipeline
├── run_batch_extraction.py        # Extraction batch de toutes les circulaires
├── normalize_outputs.py           # Normalisation (Mistral LLM + post-traitement)
├── requirements.txt
├── scripts/                       # Benchmarking et évaluation
│   ├── benchmark_accuracy_gpt52.py
│   ├── benchmark_mistral_5step.py
│   ├── evaluate_normalization.py
│   └── evaluate_advanced.py
├── tests/                         # Tests unitaires et d'intégration
│   ├── test_normalization.py
│   ├── test_load_db.py
│   ├── test_pipeline_e2e.py
│   └── test_viz_service.py
├── docs/                          # Documentation et rapports
│   ├── JOURNAL.md
│   ├── ACCURACY_REPORT_GPT52.md
│   ├── ACCURACY_REPORT_MISTRAL_5STEP.md
│   └── NORMALIZATION_CRITIQUE.md
├── src/
│   ├── extraction/                # Pipeline d'extraction VLM (6 étapes)
│   │   ├── orchestrator.py
│   │   ├── step1_extract_names.py
│   │   ├── step2_extract_origins.py
│   │   ├── step3_extract_quantities.py
│   │   ├── step4_extract_prices.py
│   │   ├── step5_extract_regular_prices.py
│   │   └── step6_validate.py
│   ├── ocr_llm.py                 # Interface VLM (OpenAI, Anthropic, Mistral)
│   ├── download_flyers.py         # Téléchargeur de circulaires
│   ├── helpers.py                 # Utilitaires partagés (connexion BD, prix unitaires)
│   ├── viz_service.py             # App factory Flask (blueprints: api, frontend, chat)
│   ├── load_db.py                 # Chargeur PostgreSQL (dual: local + production)
│   ├── api/                       # Blueprint API (routes.py, chat.py, normalization.py)
│   └── frontend/                  # Blueprint Frontend (routes.py)
├── data/
│   ├── flyers/                    # Circulaires PDF
│   ├── output/                    # Extractions JSON
│   ├── normalized_output/         # Produits normalisés
│   └── benchmark/                 # Vérité terrain et résultats
├── config/
│   └── docker-compose.yml         # Docker: PostgreSQL + viz-service + pipeline
├── Dockerfile                     # Image Docker slim pour Railway (production)
├── railway.json                   # Config Railway (builder DOCKERFILE)
├── DEPLOYMENT.md                  # Guide de déploiement production
└── CLAUDE.md                      # Contexte technique et historique
```

## Documentation

- [docs/JOURNAL.md](docs/JOURNAL.md) — Journal chronologique de tout le développement
- [docs/ACCURACY_REPORT_GPT52.md](docs/ACCURACY_REPORT_GPT52.md) — Rapport de précision détaillé avec erreurs par page
- [CLAUDE.md](CLAUDE.md) — Contexte technique, architecture, et notes pour sessions futures

## Auteur

Arnaud Blanchet — UQAM, cours MIGD Session 7

Projet académique — Décembre 2025 – Mars 2026
