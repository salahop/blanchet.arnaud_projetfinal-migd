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
- **Normalisation cross-détaillants** (Mistral Large 3) : catégorisation, noms normalisés riches en marques, `comparable_name` taxonomique pour correspondance maximale, prix unitaires, statistiques de quantité/prix
- **Détection de faux rabais** par comparaison de prix unitaires ($/kg, $/L, $/unité) entre détaillants, avec groupement par type d'unité et filtres d'outliers
- **Tableau de bord Flask** responsive avec 9 pages : aubaines, comparateur, panier, tendances, explorateur (drill-down 3 niveaux), calendrier des promotions, Mon Mart, normalisation, admin
- **Panier d'épicerie intelligent** : choix du détaillant par produit, quantités ajustables, prix réguliers estimés pour les produits hors circulaire, calcul d'économies, indicateur de meilleur prix
- **Chatbot IA** intégré (GPT-4.1-mini, function calling, 10 outils) pour naviguer et interagir en langage naturel
- **Système de feedback** : splash page avec sondage intégré (7 fonctionnalités, étoiles 1-5), signalement de deals inexacts par les utilisateurs, consultation admin via API
- **Benchmarking** automatisé avec comparaison floue contre des fichiers de vérité terrain manuellement vérifiés
- **Pipeline hebdomadaire automatisé** avec Docker, quality gates, notifications email, et tracking de coûts API
- **Stockage PostgreSQL** en schéma étoile (dim_product, dim_retailer, dim_date, fact_price) + tables feedback protégées
- **Déploiement production** sur Railway avec domaine custom (www.nutriprix.ca)
- **Cahier de charges** complet (50+ exigences fonctionnelles et non fonctionnelles)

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

Les images sont divisées en sections superposées pour réduire la confusion sur les pages denses. Le pipeline utilise un DPI double : 300 DPI pour les étapes 1-4 (texte large) et 500 DPI pour les étapes 5-6 (petits caractères barrés). L'étape 5 utilise un vote majoritaire à 3 températures (0.1, 0.3, 0.5) pour filtrer les erreurs aléatoires de lecture de chiffres, suivi d'une auto-correction en deux passes. L'étape 6 utilise Anthropic Claude comme second VLM en extraction aveugle (sans biais d'ancrage) pour valider les résultats.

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
# Benchmark GPT-5.2 sur le train set (6 pages, 141 produits — instantané)
python3 scripts/benchmark_accuracy_train_data.py
# Rapport généré dans data/train_and_test_data/train/ACCURACY_REPORT.md

# Benchmark GPT-5.2 sur le test set (6 pages, 130 produits — extrait si nécessaire)
python3 scripts/benchmark_accuracy_test_data.py
# Rapport généré dans data/train_and_test_data/test/ACCURACY_REPORT.md

# Forcer la ré-extraction du test set (~$1.50, ~10 min)
python3 scripts/benchmark_accuracy_test_data.py --force
```

### Exécuter les tests

```bash
python3 -m pytest tests/ -v
```

## Résultats de précision

### Train set (6 pages, 20260212 — utilisé pendant le développement)

Benchmark GPT-5.2 sur 6 pages de circulaires du 20260212 (une par détaillant, 141 produits vérifiés manuellement). Les origines sont évaluées uniquement sur les fruits et légumes frais.

| Attribut | Rappel | Précision | F-score |
|----------|--------|-----------|---------|
| Noms | 94,3% | 86,9% | 90,5% |
| Origines (produits frais) | 92,3% | 85,7% | 88,9% |
| Quantités | 86,5% | 79,9% | 83,1% |
| Prix de vente | 97,0% | 89,5% | 93,1% |
| Prix réguliers | 93,0% | 86,0% | 89,4% |

### Test set (6 pages, 20260305 — données non vues)

Benchmark GPT-5.2 sur 6 pages de circulaires (une par détaillant, 130 produits vérifiés manuellement). Données jamais utilisées pendant le développement du pipeline. Le pipeline utilise un DPI double (300 DPI pour les étapes 1-4, 500 DPI pour les étapes 5-6) pour améliorer la lecture des petits caractères.

| Attribut | Rappel | Précision | F-score |
|----------|--------|-----------|---------|
| Noms | 97,7% | 92,7% | 95,1% |
| Origines (produits frais) | 100,0% | 87,0% | 93,0% |
| Quantités | 93,1% | 88,3% | 90,6% |
| Prix de vente | 92,3% | 91,6% | 92,0% |
| Prix réguliers | 85,5% | 92,9% | 89,0% |

Le rappel des noms est excellent sur les deux ensembles (94,3% train vs 97,7% test), ce qui confirme la robustesse du pipeline. Les scores sont uniformément élevés sauf pour Metro (page avec produits « rabais au max » dont les prix ne sont pas extraits).

GPT-5.4 a aussi été testé mais donne des résultats inférieurs (83-92% vs 92-97%) tout en étant 34% plus cher. GPT-5.2 reste le modèle optimal pour ce pipeline.

## Corpus de données

| Métrique | Valeur |
|----------|--------|
| Circulaires | 78 (6 détaillants x 13 semaines) |
| Produits normalisés | 23 408 (après splits « ou ») |
| Noms comparables uniques (taxonomie) | 3 072 |
| Noms normalisés uniques (avec marques) | ~8 500 |
| Correspondances cross-détaillants (2+) | 615 produits |
| Correspondances cross-détaillants (4+) | 239 produits |
| Correspondances cross-détaillants (6) | 136 produits |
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

Après normalisation (`data/normalized_output/{détaillant}_{date}_normalized.json`), chaque produit reçoit des champs supplémentaires. Le `normalized_name` garde les marques et détails pour l'affichage, le `comparable_name` est la racine taxonomique pour la correspondance inter-détaillants :

```json
{
  "normalized_name": "Avocat biologique",
  "comparable_name": "avocat",
  "category": "Fruits et légumes",
  "unit_price": 2.99,
  "unit_type": "$/unit",
  "qty_min": 0.15,
  "qty_max": 1.0,
  "qty_avg": 0.45,
  "qty_unit": "kg",
  "reg_price_min": 1.99,
  "reg_price_max": 5.99,
  "reg_price_avg": 3.49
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
│   ├── benchmark_accuracy_train_data.py  # Benchmark train set (instantané)
│   ├── benchmark_accuracy_test_data.py   # Benchmark test set (avec extraction GPT-5.2)
│   ├── evaluate_normalization.py
│   └── evaluate_advanced.py
├── tests/                         # Tests unitaires et d'intégration
│   ├── test_normalization.py      # 93 tests (singularisation, parsing, prix unitaires, stats, etc.)
│   ├── test_load_db.py
│   ├── test_pipeline_e2e.py
│   └── test_viz_service.py
├── docs/                          # Documentation et rapports
│   ├── JOURNAL.md                 # Journal chronologique complet (~1800 lignes)
│   ├── CAHIER_DE_CHARGES.md       # Cahier de charges (50+ exigences, 600 lignes)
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
│   └── templates/                 # Templates Jinja2 (9 pages)
├── data/
│   ├── flyers/                    # 72 circulaires PDF
│   ├── output/                    # 72 extractions JSON
│   ├── normalized_output/         # 72 fichiers normalisés
│   └── train_and_test_data/
│       ├── train/                 # Données d'entraînement GPT-5.2 (6 pages, 20260212)
│       │   ├── ground_truth/      # Vérité terrain (6 fichiers GT)
│       │   ├── results/           # Résultats d'extraction
│       │   ├── train_set.json     # Définition des pages du train set
│       │   └── ACCURACY_REPORT.md # Rapport de benchmark généré
│       └── test/                  # Données de test (6 pages, 20260305)
│           ├── ground_truth/      # Vérité terrain (6 fichiers GT)
│           ├── results/           # Résultats d'extraction GPT-5.2
│           ├── test_set.json      # Définition des pages du test set
│           └── ACCURACY_REPORT.md # Rapport de benchmark généré
├── config/
│   ├── docker-compose.yml         # Docker: PostgreSQL + viz-service + pipeline
│   └── pipeline_config.yaml       # Configuration du pipeline (seuils, retry, coûts)
├── Dockerfile                     # Image Docker slim pour Railway (production)
├── railway.json                   # Config Railway
├── DEPLOYMENT.md                  # Guide de déploiement production
└── CLAUDE.md                      # Contexte technique et historique
```

## Documentation

- [data/train_and_test_data/train/ACCURACY_REPORT.md](data/train_and_test_data/train/ACCURACY_REPORT.md) — Rapport de benchmark GPT-5.2 train set (6 pages, 141 produits)
- [data/train_and_test_data/test/ACCURACY_REPORT.md](data/train_and_test_data/test/ACCURACY_REPORT.md) — Rapport de benchmark GPT-5.2 test set (6 pages, 130 produits)
- [docs/JOURNAL.md](docs/JOURNAL.md) — Journal chronologique de tout le développement (~1800 lignes)
- [docs/CAHIER_DE_CHARGES.md](docs/CAHIER_DE_CHARGES.md) — Cahier de charges du système (50+ exigences, 600 lignes)
- [docs/ACCURACY_REPORT_MISTRAL_5STEP.md](docs/ACCURACY_REPORT_MISTRAL_5STEP.md) — Comparaison Mistral Large 3 vs GPT-5.2
- [docs/NORMALIZATION_CRITIQUE.md](docs/NORMALIZATION_CRITIQUE.md) — Critique académique de la normalisation (800+ lignes)
- [DEPLOYMENT.md](DEPLOYMENT.md) — Guide de déploiement sur Railway
- [CLAUDE.md](CLAUDE.md) — Contexte technique, architecture, et notes de développement

## Auteur

Arnaud Blanchet — UQAM, cours MIGD Session 7

Projet académique — Décembre 2025 – Mars 2026
