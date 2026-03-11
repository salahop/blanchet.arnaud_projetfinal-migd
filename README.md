# NutriPrix — Système de collecte et d'analyse de circulaires d'épiceries du Québec

Projet final du cours MIGD (Session 7) — UQAM

Un système complet pour collecter automatiquement les circulaires d'épiceries québécoises, en extraire les données produits à l'aide de modèles de vision (VLM), normaliser les noms pour comparer les prix entre magasins, et visualiser le tout dans un tableau de bord web interactif.

**Site en production** : [www.nutriprix.ca](https://www.nutriprix.ca)

## Détaillants supportés

- Adonis
- IGA
- Maxi
- Metro
- Provigo
- Super C

## Fonctionnalités

- **Téléchargement automatique** des circulaires PDF depuis les sites web des 6 détaillants
- **Extraction par VLM** (GPT-5.2) en 6 étapes : noms, origines, quantités, prix de vente, prix réguliers, validation croisée
- **Normalisation cross-détaillants** (Mistral Large 3) : catégorisation, noms normalisés, prix unitaires, correspondance inter-magasins
- **Tableau de bord Flask** responsive avec 10 pages : aubaines, comparateur, panier, tendances, historique, calendrier des promotions, changements de prix, normalisation, admin, indicateurs économiques
- **Panier d'épicerie intelligent** : choix du détaillant par produit, quantités ajustables, prix réguliers estimés pour les produits hors circulaire, calcul d'économies, indicateur de meilleur prix
- **Chatbot IA** intégré (GPT-4.1-mini, function calling, 10 outils) pour naviguer et interagir en langage naturel
- **Benchmarking** automatisé avec comparaison floue contre des fichiers de vérité terrain manuellement vérifiés
- **Pipeline hebdomadaire automatisé** avec Docker, quality gates, notifications email, et tracking de coûts API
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
| 5 | Extraction des prix réguliers (vote multi-température + auto-correction en 2 passes) |
| 6 | Validation : déduplication, ré-extraction des origines/prix manquants, ensemble cross-provider |

Les images sont divisées en sections superposées pour réduire la confusion sur les pages denses. L'étape 5 utilise un vote majoritaire à 3 températures (0.1, 0.3, 0.5) pour filtrer les erreurs aléatoires de lecture de chiffres, suivi d'une auto-correction en deux passes. L'étape 6 utilise Anthropic Claude comme second VLM en extraction aveugle (sans biais d'ancrage) pour valider les résultats.

## Prérequis

- Python 3.12+
- Clé API OpenAI (GPT-5.2, pour l'extraction VLM)
- Clé API Anthropic (Claude Sonnet, pour la vérification croisée à l'étape 6)
- Clé API Mistral (Mistral Large 3, pour la normalisation)
- poppler (pour pdf2image — `brew install poppler` sur macOS)
- Docker et Docker Compose (optionnel, pour le déploiement local avec PostgreSQL)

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

# Configurer les clés API (ou créer un fichier .env)
export OPENAI_API_KEY="sk-..."
export ANTHROPIC_API_KEY="sk-ant-..."
export MISTRAL_API_KEY="..."
```

## Utilisation

### Télécharger les circulaires

```bash
python3 src/download_flyers.py
```

### Extraire les données des circulaires

```bash
# Dry run — voir ce qui serait extrait
python3 run_batch_extraction.py --dry-run

# Extraire toutes les circulaires manquantes (4 pages en parallèle par défaut)
python3 run_batch_extraction.py

# Concurrence plus élevée (8 pages en parallèle)
python3 run_batch_extraction.py --concurrency 8

# Extraire un seul détaillant
python3 run_batch_extraction.py --retailer metro
```

### Normaliser les produits

```bash
# Normaliser tous les fichiers manquants (appels API Mistral)
python3 normalize_outputs.py

# Re-lancer uniquement le post-traitement local (gratuit, ~5 secondes)
python3 normalize_outputs.py --reprocess
```

### Charger les données dans PostgreSQL

```bash
# Démarrer PostgreSQL + viz-service avec Docker
docker compose -f config/docker-compose.yml up -d

# Charger les données normalisées dans la BD
docker compose -f config/docker-compose.yml exec viz-service python3 src/load_db.py
```

### Lancer le tableau de bord (sans Docker)

```bash
python3 src/viz_service.py
# Ouvrir http://localhost:5000
```

### Avec Docker (local)

```bash
docker compose -f config/docker-compose.yml up -d
# Ouvrir http://localhost:5001
```

### Pipeline hebdomadaire automatisé

```bash
# Lancer le pipeline complet (download → extraction → normalisation → BD → smoke tests)
docker compose -f config/docker-compose.yml run --rm pipeline python run_weekly_pipeline.py --skip-notify

# Lancer une seule étape
docker compose -f config/docker-compose.yml run --rm pipeline python run_weekly_pipeline.py --step extraction --skip-notify

# Dry run
docker compose -f config/docker-compose.yml run --rm pipeline python run_weekly_pipeline.py --dry-run
```

### Exécuter le benchmark

```bash
# Benchmark GPT-5.2 (utilise les résultats pré-extraits, instantané)
python3 scripts/benchmark_accuracy_gpt52.py

# Benchmark Mistral Large 3 (utilise le cache si disponible)
python3 scripts/benchmark_mistral_5step.py
```

### Exécuter les tests

```bash
python3 -m pytest tests/ -v
```

## Résultats de précision

Benchmark GPT-5.2 sur 6 pages de circulaires du 20260212 (une par détaillant, 141 produits vérifiés manuellement). Les origines sont évaluées uniquement sur les fruits et légumes frais.

| Attribut | Précision |
|----------|-----------|
| Rappel des noms | 94,3% |
| Précision des noms | 86,9% |
| Origines (produits frais) | 92,3% |
| Quantités | 91,7% |
| Prix de vente | 97,0% |
| Prix réguliers | 95,2% |

Détails par détaillant :

| Détaillant | Noms | Origines | Quantités | Prix vente | Prix rég. |
|------------|------|----------|-----------|------------|-----------|
| Adonis | 100% | 96,8% | 87,1% | 100% | 96,8% |
| IGA | 95,5% | N/A | 81,0% | 95,2% | 100% |
| Maxi | 88,0% | 100% | 95,5% | 100% | N/A |
| Metro | 94,7% | N/A | 94,4% | 94,4% | 94,1% |
| Provigo | 90,5% | N/A | 100% | 100% | N/A |
| Super C | 95,7% | 85,0% | 95,5% | 90,9% | 90,9% |

GPT-5.4 a aussi été testé mais donne des résultats inférieurs (83-92% vs 92-97%) tout en étant 34% plus cher. GPT-5.2 reste le modèle optimal pour ce pipeline.

## Corpus de données

| Métrique | Valeur |
|----------|--------|
| Circulaires | 72 (6 détaillants x 12 semaines) |
| Produits extraits | ~15 300 |
| Produits normalisés | ~18 200 (après splits « ou ») |
| Noms comparables uniques | ~5 000 |
| Correspondances cross-détaillants (4+) | ~436 produits |
| Produits avec prix unitaire | ~95% |

## Format de sortie

Les données extraites sont sauvegardées en JSON, un fichier par circulaire (`data/output/{détaillant}_{date}.json`) :

```json
{
  "retailer": "adonis",
  "date": "20260212",
  "total_pages": 10,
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

Après normalisation (`data/normalized_output/{détaillant}_{date}_normalized.json`), chaque produit reçoit des champs supplémentaires :

```json
{
  "normalized_name": "Avocat",
  "comparable_name": "avocat",
  "category": "Fruits et légumes",
  "unit_price": 2.99,
  "unit_type": "$/unit"
}
```

## Structure du projet

```
projetfinal-migd/
├── run_weekly_pipeline.py         # Orchestrateur du pipeline hebdomadaire
├── run_batch_extraction.py        # Extraction batch (concurrence par page)
├── normalize_outputs.py           # Normalisation (Mistral LLM + post-traitement local)
├── requirements.txt               # Dépendances complètes
├── requirements-web.txt           # Dépendances slim pour production (pas de torch)
├── scripts/                       # Benchmarking et évaluation
│   ├── benchmark_accuracy_gpt52.py
│   ├── benchmark_mistral_5step.py
│   ├── evaluate_normalization.py
│   └── evaluate_advanced.py
├── tests/                         # Tests unitaires et d'intégration
│   ├── test_normalization.py      # 75 tests (singularisation, parsing, prix unitaires, etc.)
│   ├── test_load_db.py
│   ├── test_pipeline_e2e.py
│   └── test_viz_service.py
├── docs/                          # Documentation et rapports
│   ├── JOURNAL.md                 # Journal chronologique complet (~1300 lignes)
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
│   ├── ocr_llm.py                 # Interface VLM multi-provider (OpenAI, Anthropic, Mistral)
│   ├── download_flyers.py         # Téléchargeur de circulaires (6 détaillants)
│   ├── helpers.py                 # Utilitaires partagés (connexion BD, prix unitaires)
│   ├── viz_service.py             # App factory Flask (3 blueprints)
│   ├── load_db.py                 # Chargeur PostgreSQL incrémental (dual: local + production)
│   ├── api/                       # Blueprint API
│   │   ├── routes.py              # Endpoints JSON (/api/deals, /api/compare, etc.)
│   │   ├── chat.py                # Chatbot NutriPrix (OpenAI function calling, 10 outils)
│   │   └── normalization.py       # Métriques de qualité de normalisation
│   ├── frontend/                  # Blueprint Frontend (routes HTML)
│   ├── pipeline/                  # Modules d'automatisation
│   │   ├── quality_gates.py       # Validation entre étapes
│   │   ├── notifications.py      # Notifications email (SMTP)
│   │   └── smoke_tests.py        # Tests HTTP + pytest
│   └── templates/                 # Templates Jinja2 (10 pages)
├── data/
│   ├── flyers/                    # 72 circulaires PDF
│   ├── output/                    # 72 extractions JSON
│   ├── normalized_output/         # 72 fichiers normalisés
│   └── benchmark/                 # Vérité terrain (6 fichiers GT)
├── config/
│   ├── docker-compose.yml         # Docker: PostgreSQL + viz-service + pipeline
│   └── pipeline_config.yaml       # Configuration du pipeline (seuils, retry, coûts)
├── Dockerfile                     # Image Docker slim pour Railway (production)
├── railway.json                   # Config Railway
├── DEPLOYMENT.md                  # Guide de déploiement production
└── CLAUDE.md                      # Contexte technique et historique
```

## Documentation

- [docs/JOURNAL.md](docs/JOURNAL.md) — Journal chronologique de tout le développement (~1300 lignes)
- [docs/ACCURACY_REPORT_GPT52.md](docs/ACCURACY_REPORT_GPT52.md) — Rapport de précision détaillé GPT-5.2 avec erreurs par page
- [docs/ACCURACY_REPORT_MISTRAL_5STEP.md](docs/ACCURACY_REPORT_MISTRAL_5STEP.md) — Comparaison Mistral Large 3 vs GPT-5.2
- [docs/NORMALIZATION_CRITIQUE.md](docs/NORMALIZATION_CRITIQUE.md) — Critique académique de la normalisation (800+ lignes)
- [DEPLOYMENT.md](DEPLOYMENT.md) — Guide de déploiement sur Railway
- [CLAUDE.md](CLAUDE.md) — Contexte technique, architecture, et notes de développement

## Auteur

Arnaud Blanchet — UQAM, cours MIGD Session 7

Projet académique — Décembre 2025 – Mars 2026
