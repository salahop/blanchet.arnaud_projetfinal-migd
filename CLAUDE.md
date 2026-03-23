# CLAUDE.md - Project Context & Development Log

This file documents the project context, architecture decisions, and development history for Claude Code sessions.

## Project Overview

**Flyer Collection & Analysis System** - A complete system for collecting, extracting (via VLM/OCR), and visualizing grocery flyer data from Quebec supermarkets.

### Supported Retailers
- Adonis
- Maxi
- IGA
- Metro
- Super C
- Provigo

## Architecture

### Key Components

1. **Flyer Downloader** (`src/download_flyers.py`) - Downloads PDF flyers from retailer websites
2. **VLM Extraction Pipeline** (`src/extraction/orchestrator.py`) - 6-step extraction using Vision Language Models
3. **Normalization** (`normalize_outputs.py`) - Mistral Large 3 LLM + extensive local post-processing for cross-retailer product matching
3b. **Normalization Evaluation** (`scripts/evaluate_normalization.py`, `scripts/evaluate_advanced.py`, `tests/test_normalization.py`) - Gold standard evaluation, ablation study, baselines, bootstrap CIs, unit tests
4. **Database Loader** (`src/load_db.py`) - Incremental loader with file hash tracking into PostgreSQL star schema
5. **Visualization Service** (`src/viz_service.py`) - Flask web dashboard with 10 pages (Blueprint architecture: api, frontend, normalization, chat)
6. **Chatbot** (`src/api/chat.py`) - NutriPrix assistant overlay using OpenAI GPT-4.1-mini with function calling (10 tools)
7. **Weekly Pipeline Orchestrator** (`run_weekly_pipeline.py`) - Automated end-to-end pipeline with quality gates, retry, cost tracking, and notifications
8. **Benchmarking** (`scripts/benchmark_accuracy_train_data.py`, `scripts/benchmark_accuracy_test_data.py`) - Train/test accuracy evaluation against ground truth (recall, precision, F-score)
9. **PostgreSQL** - Star schema (dim_product, dim_retailer, dim_date, fact_price)

### VLM Extraction Pipeline (6 Steps)

The main extraction pipeline uses OpenAI GPT-5.2 as primary VLM, with Anthropic Claude as fallback for Step 6 cross-verification. Uses dual DPI: 300 DPI for steps 1-4 (large text) and 500 DPI for steps 5-6 (small crossed-out text):

| Step | File | DPI | Purpose |
|------|------|-----|---------|
| 1 | `src/extraction/step1_extract_names.py` | 300 | Extract ALL product names (100% recall) |
| 2 | `src/extraction/step2_extract_origins.py` | 300 | Extract country of origin for fresh produce |
| 3 | `src/extraction/step3_extract_quantities.py` | 300 | Extract quantities (lb, kg, unit, etc.) |
| 4 | `src/extraction/step4_extract_prices.py` | 300 | Extract sale prices |
| 5 | `src/extraction/step5_extract_regular_prices.py` | 500 | Extract regular/crossed-out prices (multi-temp + 2-pass validation) |
| 6 | `src/extraction/step6_validate.py` | 500 | Validation & correction step |

### Step 5 Extraction Details

Step 5 uses two key techniques for accuracy:
- **Multi-temperature majority vote**: Runs extraction at temperatures 0.1, 0.3, 0.5 and takes majority vote (filters random digit confusion)
- **2-pass self-correction**: A second VLM call verifies suspicious values (>50% discount)

### Step 6 Validation Tasks

The validation step performs 3 tasks:
1. **Duplicate Detection** - Finds products with similar names (>85% similarity), uses VLM to verify if truly duplicates, removes the one with fewer attributes
2. **Missing Origins Re-extraction** - For fresh produce (fruits, vegetables, meat, fish) without an origin, attempts a second extraction pass. If OpenAI fails, tries Anthropic Claude as fallback
3. **Missing Regular Prices Re-extraction** - If some products have regular prices but others don't, attempts to extract the missing ones. Uses blind Anthropic extraction (no anchoring bias) with conservative disagreement resolution via median-discount proximity

## Key Files

```
projetfinal-migd/
├── run_weekly_pipeline.py         # Weekly pipeline orchestrator (download→extract→normalize→load→test)
├── run_batch_extraction.py        # Batch extraction for all flyers (page-level concurrency)
├── normalize_outputs.py           # Product normalization (Mistral LLM + local post-processing)
├── scripts/                       # Benchmarking & evaluation scripts
│   ├── benchmark_accuracy_train_data.py  # Train set benchmark (6 pages, recall/precision/F-score)
│   ├── benchmark_accuracy_test_data.py   # Test set benchmark (6 pages, with GPT-5.2 re-extraction)
│   ├── evaluate_normalization.py      # Gold standard evaluation (price ratio heuristics, PR curves)
│   └── evaluate_advanced.py           # Advanced evaluation (ablation, baselines, bootstrap CIs)
├── tests/                         # Unit & integration tests
│   ├── test_normalization.py      # 75 unit tests, 10 classes
│   ├── test_load_db.py            # DB loader tests
│   ├── test_pipeline_e2e.py       # End-to-end pipeline tests
│   └── test_viz_service.py        # Viz service API tests
├── docs/                          # Reports & documentation
│   ├── JOURNAL.md                 # Full development journal
│   ├── CAHIER_DE_CHARGES.md       # System requirements specification (600 lines, 50+ exigences)
│   ├── ACCURACY_REPORT_GPT52.md   # GPT-5.2 benchmark results (historical, report now in train/)
│   ├── ACCURACY_REPORT_MISTRAL_5STEP.md # Mistral Large 3 5-step benchmark results
│   └── NORMALIZATION_CRITIQUE.md  # Academic critique of normalization (800+ lines, 4 parts)
├── config/
│   ├── docker-compose.yml         # Docker: PostgreSQL + viz-service + pipeline
│   ├── pipeline_config.yaml       # Pipeline thresholds, retry, cost, SMTP, smoke tests
│   ├── Dockerfile                 # Pipeline container (poppler + Python deps)
│   ├── Dockerfile.airflow         # Airflow container
│   └── Dockerfile.viz             # Viz-service container
├── src/
│   ├── pipeline/                  # Pipeline automation modules
│   │   ├── __init__.py
│   │   ├── notifications.py       # Email via SMTP (smtplib, zero deps)
│   │   ├── quality_gates.py       # Validation functions per step
│   │   └── smoke_tests.py         # HTTP endpoint checks + pytest runner
│   ├── extraction/                # VLM extraction pipeline
│   │   ├── orchestrator.py        # Main extraction orchestrator (6 steps)
│   │   ├── step1_extract_names.py
│   │   ├── step2_extract_origins.py
│   │   ├── step3_extract_quantities.py
│   │   ├── step4_extract_prices.py
│   │   ├── step5_extract_regular_prices.py
│   │   └── step6_validate.py
│   ├── ocr_llm.py                 # VLM interface (OpenAI, Anthropic, Mistral) with 429 retry
│   ├── download_flyers.py         # Flyer downloader
│   ├── helpers.py                  # Shared utilities (DB connection, parse_quantity, unit prices)
│   ├── load_db.py                 # PostgreSQL star schema loader
│   ├── viz_service.py             # Flask app factory (~33 lines, registers blueprints)
│   ├── api/                       # API Blueprint
│   │   ├── __init__.py
│   │   ├── routes.py              # All /api/* JSON endpoints (deals, compare, trends, etc.)
│   │   ├── chat.py                # Chatbot blueprint /api/chat (OpenAI function calling, 10 tools)
│   │   └── normalization.py       # /api/normalization/metrics (quality dashboard data)
│   ├── frontend/                  # Frontend Blueprint
│   │   ├── __init__.py
│   │   └── routes.py              # All HTML page routes
│   ├── templates/                 # Jinja2 templates
│   │   ├── base.html              # Base layout with sidebar navigation (9 pages)
│   │   ├── deals.html             # Aubaines — deal cards with market/origin badges
│   │   ├── compare.html           # Comparateur — cross-retailer price comparison
│   │   ├── basket.html            # Mon Panier — shopping list optimizer
│   │   ├── trends.html            # Tendances — heatmap, ranking, 14+ insights
│   │   ├── historique.html        # Historique — price history, good-deal indicator
│   │   ├── calendrier.html        # Quand acheter — promotion calendar grid
│   │   ├── changements.html       # Changements de prix — week-over-week price changes
│   │   ├── normalization.html     # Normalisation — quality metrics dashboard
│   │   ├── admin.html             # Admin BD — product browser
│   │   ├── dashboard.html         # Tableau de bord (standalone layout)
│   │   └── analysis.html          # Legacy analysis (standalone layout)
│   └── download_economic_indicators.py  # Economic data
├── data/
│   ├── flyers/                    # PDF flyers (e.g., adonis_20260205.pdf)
│   ├── output/                    # Extracted JSON files (one merged file per flyer)
│   ├── normalized_output/         # Normalized products (category, normalized_name, unit_price, splits)
│   └── train_and_test_data/
│       ├── train/                 # Train data (20260212, 6 pages, used during development)
│       │   ├── ground_truth/      # Manually verified GT files
│       │   ├── results/           # GPT-5.2 extraction results
│       │   ├── train_set.json     # Page definitions loaded by benchmark script
│       │   └── ACCURACY_REPORT.md # Generated benchmark report
│       └── test/                  # Test data (20260305, 6 pages, held-out)
│           ├── ground_truth/      # Manually verified GT files
│           ├── results/           # GPT-5.2 extraction results
│           ├── test_set.json      # Page definitions loaded by benchmark script
│           └── ACCURACY_REPORT.md # Generated benchmark report
├── Dockerfile                     # Production Docker image for Railway (slim, requirements-web.txt)
├── railway.json                   # Railway config (DOCKERFILE builder)
├── .railwayignore                 # Excludes data/, .venv/, docs/, scripts/, tests/ from upload
├── requirements-web.txt           # Slim web deps for production (no torch)
├── Procfile                       # Fallback start command for PaaS platforms
├── DEPLOYMENT.md                  # Production deployment guide
└── CLAUDE.md                      # This file
```

## Web Dashboard

### Pages

| Page | URL | Description |
|------|-----|-------------|
| Aubaines | `/deals` | Deal cards with emoji headers, discount badges, market/faux-rabais badges, origin badges, sorting (discount/market/unit price/faux rabais), category, retailer & origin filters, search |
| Comparateur | `/compare` | Search a product, see current + estimated regular prices at all 6 retailers, selectable cards, price history chart, related products, substitutes, market intelligence |
| Mon Panier | `/basket` | Build a shopping list with retailer choice, estimated regular prices for non-sale items, savings vs regular price, better-price indicator |
| Tendances | `/trends` | Category x retailer heatmap, retailer ranking (overall & by category), 14+ auto-generated insights |
| Explorateur | `/explorer` | 3-level drill-down: category → comparable products → individual products (normalized_names) with prices, discount badges, estimated prices |
| Quand acheter? | `/calendrier` | Promotion calendar with search, product cards, weekly grid (retailers x dates), frequency prediction, price history chart |
| Mon Mart | `/monmart` | Personalized grocery dashboard: best deals by category, price alerts, shopping suggestions |
| Normalisation | `/normalization` | Normalization quality metrics: cross-retailer stats, precision estimate, false merges, category distribution |
| Admin BD | `/admin` | Browse all products with search, category/retailer/date filters, pagination |

### Key API Endpoints

| Endpoint | Description |
|----------|-------------|
| `/api/deals?page=&limit=&category=&retailer=&sort=&search=&origin=` | Paginated deals with fair_price, vs_market_pct, unit_price, origin filter |
| `/api/deals/stats` | Hero stats, category, retailer & origin breakdowns |
| `/api/compare/<product_name>` | Cross-retailer prices (current + estimated regular), history, related products. `is_estimated` flag on estimated prices |
| `/api/suggestions?q=` | Autocomplete suggestions across ALL products in DB (not just current week) |
| `/api/basket/compare` (POST) | Compare basket cost, smart split |
| `/api/trends/heatmap` | Category x retailer avg prices |
| `/api/trends/ranking?category=` | Retailer ranking |
| `/api/trends/insights` | 14+ auto-generated text insights (ranking, categories, inflation, price drops, local deals, promos, volatility) |
| `/api/historique/product/<name>` | Per-product price history, good-deal indicator vs average |
| `/api/historique/category-trends` | Category-level inflation over all observed weeks |
| `/api/calendrier/product/<name>` | Promotion calendar grid (retailers x dates), frequency prediction |
| `/api/normalization/metrics` | Normalization quality metrics (cross-retailer, precision, false merges) |
| `/api/admin/products?page=&limit=&search=&category=&retailer=&date=` | Product browser |
| `/api/chat` (POST) | Chatbot endpoint — OpenAI GPT-4.1-mini with 10 function calling tools |

### Cross-Retailer Fair Price (Layer 1)

The deals page computes a "fair price" for each product using the cross-retailer median:

```sql
PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY fp.price) -- median across 3+ retailers
```

Each deal shows:
- `fair_price`: median price across retailers carrying the product (null if <3 retailers)
- `vs_market_pct`: `ROUND((1 - price / median_price) * 100)` — positive = below market, negative = above
- Market badge: green (15%+ below), teal (0-14% below), red (above market)

Three sort modes:
- **Plus gros rabais**: by `discount_pct DESC` (advertised discount)
- **Meilleur vs marche**: by `vs_market_pct DESC` (genuinely cheapest vs market)
- **Faux rabais**: by `vs_market_pct ASC` (above-market despite "on sale")

### Unit Price Normalization

`parse_quantity()` in `src/helpers.py` parses quantity strings into `(count, unit_type)` for fair cross-retailer comparison. `enrich_with_unit_prices()` determines the dominant unit type and flags mismatches.

### Docker

```bash
# Start services (PostgreSQL + viz-service)
docker compose -f config/docker-compose.yml up -d

# Restart viz-service after code changes
docker compose -f config/docker-compose.yml restart viz-service

# Load/reload data into PostgreSQL
docker compose -f config/docker-compose.yml exec viz-service python3 src/load_db.py

# Run the weekly pipeline (on-demand, one-shot)
docker compose -f config/docker-compose.yml run --rm pipeline python run_weekly_pipeline.py --skip-notify

# Run a single pipeline step
docker compose -f config/docker-compose.yml run --rm pipeline python run_weekly_pipeline.py --step extraction --skip-notify

# Run smoke tests only
docker compose -f config/docker-compose.yml run --rm pipeline python run_weekly_pipeline.py --step smoke_tests --skip-notify

# Dry run (show what would happen)
docker compose -f config/docker-compose.yml run --rm pipeline python run_weekly_pipeline.py --dry-run
```

## Running the Extraction

Scans all PDFs, skips already-extracted flyers, processes missing pages with page-level concurrency, and merges per-page files into one JSON per flyer.

```bash
# Dry run - show what would be extracted
python3 run_batch_extraction.py --dry-run

# Extract all missing flyers (default: 4 concurrent pages)
python3 run_batch_extraction.py

# Higher concurrency (8 pages in parallel)
python3 run_batch_extraction.py --concurrency 8

# Extract a specific retailer only
python3 run_batch_extraction.py --retailer metro

# Clean all outputs and re-extract everything
python3 run_batch_extraction.py --clean
```

## Running the Normalization

After extraction, normalize products for cross-retailer comparison. Two phases: LLM-based (Mistral Large 3 for category + normalized_name + splitting) then extensive local post-processing (singularization, de-generalization, brand stripping, fuzzy grouping, unit prices).

```bash
# Dry run - show what would be normalized
python3 normalize_outputs.py --dry-run

# Normalize all missing files
python3 normalize_outputs.py

# Force re-normalize a specific retailer
python3 normalize_outputs.py --retailer metro --force

# Re-run ONLY local post-processing (no API calls, free, ~5 seconds)
python3 normalize_outputs.py --reprocess
```

### Normalization Pipeline Details

**Phase 1 — LLM normalization** (Mistral Large 3 text-only, batches of 30):
- **16 French supermarket categories** assigned to each product (including "Animaux")
- **Normalized names**: Generic product names with preserved subtypes (cheese types, yogourt varieties, meat cuts, fat percentages)
- **Product splitting**: Multi-product "ou" entries split when truly different products; variants kept together
- **Empty name recovery**: Fallback to brand-stripped original name when LLM returns empty strings

**Phase 2 — Local post-processing** (free, deterministic, ~5 seconds):
- **Singularization**: Deterministic French singularization rules (regular -s, -eaux→-eau, -aux→-al, -es→-e, invariable words)
- **De-generalization**: Rule-based enrichment of over-generic names (17 categories: yogourt→grec/à boire/skyr, fromage→cheddar/feta/mozzarella, etc.)
- **Unit prices**: `parse_weight_kg()`, `parse_volume_litre()`, `compute_unit_price()` → $/kg, $/L, or $/unit
- **comparable_name**: Taxonomy-level root for maximum cross-retailer matching via `make_comparable()`:
  1. Strip ALL brands (both BRANDS_TO_STRIP and BRANDS_TO_KEEP)
  2. Match against COMPOUND_PRODUCTS (longest prefix, ~40 entries like "macaroni au fromage")
  3. Match against PRODUCT_ROOTS (any word, ~80 entries like "fromage", "yogourt")
  4. Fallback to BRAND_ROOT_MAP (~30 entries like "Heineken"→"biere")
- **Quantity/price stats**: `compute_quantity_stats()` and `compute_regular_price_stats()` add min/max/avg fields per comparable_name
- Use `--reprocess` to re-run this phase without LLM calls

### Product Name Hierarchy (Three-Tier)

| Field | Purpose | Example |
|-------|---------|---------|
| `name` | Original extracted name | "Filet de saumon de l'Atlantique régulier ou mariné" |
| `normalized_name` | Brand-rich display name (LLM + kept brands) | "Filet de saumon de l'Atlantique mariné" |
| `comparable_name` | Taxonomy-level root for max matching | "saumon" |
| `unit_price` | Normalized price ($/kg, $/L, or raw) | 13.18 |
| `unit_type` | Unit type for price comparison | "$/kg" |

The three tiers serve different purposes:
- **`category`** (16 categories): Broad grouping for UI filters (e.g., "Viandes et volailles")
- **`comparable_name`** (taxonomy root): Maximum cross-retailer matching — a consumer looking for "any cheese" sees all options (e.g., "fromage")
- **`normalized_name`** (brand-rich display): Exact product identification with brand, format, descriptors (e.g., "Fromage cheddar Black Diamond")

`comparable_name` is computed by `make_comparable()` using: COMPOUND_PRODUCTS (longest prefix match, ~40 entries) → PRODUCT_ROOTS (any-word match, ~80 entries) → BRAND_ROOT_MAP (fallback for brand-only names, ~30 entries).

### Normalization Results (2026-03-16)

| Metric | Value |
|--------|-------|
| Normalized products | 23,437 (13 weeks, 78 files) |
| Unique comparable_names | 2,770 |
| Unique normalized_names | ~8,500 |
| Cross-retailer (comparable, 2+) | 615 products |
| Cross-retailer (comparable, 4+) | 239 products |
| Cross-retailer (comparable, 6) | 136 products |
| Products with unit prices | ~95% |
| Empty normalized names | 0 (100% recovered) |

### Normalization Evaluation

```bash
# Gold standard evaluation (price ratio heuristics)
python3 scripts/evaluate_normalization.py

# Advanced evaluation suite
python3 scripts/evaluate_advanced.py --ablation     # Ablation study (8 configs)
python3 scripts/evaluate_advanced.py --baselines    # Baseline comparisons (exact, Jaccard, TF-IDF)
python3 scripts/evaluate_advanced.py --temporal     # 10-week price trends
python3 scripts/evaluate_advanced.py --bootstrap    # Bootstrap confidence intervals
python3 scripts/evaluate_advanced.py --all          # Everything

# Unit tests
python3 -m pytest tests/ -v
```

## Running the Benchmark

```bash
# Train set benchmark (6 pages, reads from pre-extracted files, instant)
python3 scripts/benchmark_accuracy_train_data.py
# Outputs: data/train_and_test_data/train/ACCURACY_REPORT.md + console summary

# Test set benchmark (6 pages, extracts with GPT-5.2 if needed, ~$1.50 first run)
python3 scripts/benchmark_accuracy_test_data.py
# Outputs: data/train_and_test_data/test/ACCURACY_REPORT.md + console summary

# Force re-extraction of test set (ignores cache)
python3 scripts/benchmark_accuracy_test_data.py --force
```

Both benchmarks load pages from their respective `train_set.json` / `test_set.json` and compare extraction results against ground truth. They compute recall, precision, and F-score for all attributes (names, origins, quantities, sale prices, regular prices), both overall and per page. The test set script integrates GPT-5.2 extraction (caches results for subsequent runs). It uses fuzzy matching:
- **Names**: SequenceMatcher with 0.6 threshold, accent/ligature normalization (œ→oe), containment bonus (≥3 words, 0.75), word-subset bonus (0.70), Jaccard word-overlap bonus (≥3 shared words, ≥0.4 Jaccard → 0.50+0.40*J)
- **Origins**: Evaluated only for fresh fruits & vegetables (word-boundary keyword matching, excludes prepared foods). Set-based comparison (order-independent, "ou" ≡ ","), accent-stripped
- **Quantities**: Normalized spaces, commas→dots, unit synonyms (unités=unité=un), x≡/≡- separators. GT "unité" matches any specific measurement. EXT with "ou" variants accepted when GT has none. Equivalences: bare count = count+un ("6" = "6un"), multi-pack weight = count ("6/70g" = "6un")
- **Prices**: Tolerance of $0.02

## Output Format

Per-page files (`{retailer}_{date}_page{N}.json`) are created during extraction, then merged into a single file per flyer (`{retailer}_{date}.json`) when all pages complete:

```json
{
  "retailer": "adonis",
  "date": "20260205",
  "total_pages": 10,
  "products": [
    {
      "name": "Avocats",
      "origin": "Mexique",
      "quantity": "6 unité",
      "price": 3.99,
      "regular_price": 5.99,
      "retailer": "adonis",
      "date": "20260205",
      "page": 3,
      "_section_bounds": { "top": 0, "bottom": 3666, ... }
    }
  ],
  "_validation_completed": true
}
```

### Normalized Output Format

`data/normalized_output/{retailer}_{date}_normalized.json`:

```json
{
  "retailer": "adonis",
  "date": "20260212",
  "total_pages": 10,
  "products": [
    {
      "name": "Avocat",
      "normalized_name": "Avocat",
      "comparable_name": "avocat",
      "category": "Fruits et légumes",
      "origin": "Mexique",
      "quantity": "unité",
      "price": 2.99,
      "regular_price": 5.99,
      "unit_price": 2.99,
      "unit_type": "$/unit",
      "retailer": "adonis",
      "date": "20260212",
      "page": 1,
      "_split_from": "Avocats ou oranges"
    }
  ],
  "_normalization_completed": true
}
```

Note: `_section_bounds` is stripped. `_split_from` only present on split products. `unit_price`/`unit_type` added for fair cross-retailer price comparison. Use `comparable_name` for cross-retailer matching, `normalized_name` for display.

## Accuracy Metrics

### GPT-5.2 vs Mistral Large 3 (20260212 flyers, 6 pages, 141 GT products)

Origins are evaluated only for fresh fruits & vegetables (not meat, dairy, beer, etc.).

| Attribute | GPT-5.2 (6-step) | Mistral L3 (5-step) | Delta |
|-----------|:----------------:|:-------------------:|:-----:|
| Name Recall | 94.3% | **95.7%** | **+1.4pp** |
| Name Precision | **86.9%** | 85.4% | -1.5pp |
| Origins (produce) | **92.3%** | 90.4% | -1.9pp |
| Quantities | 91.7% | **91.9%** | **+0.2pp** |
| Sale Prices | **97.0%** | 94.0% | -3.0pp |
| Regular Prices | **95.2%** | **95.2%** | 0.0pp |

Mistral Large 3 is **~3.6x cheaper** (~$55 vs ~$200 for 692 pages).

### Accuracy by Retailer — GPT-5.2 vs Mistral L3

| Retailer | Attribute | GPT-5.2 | Mistral L3 | Delta |
|----------|-----------|:-------:|:----------:|:-----:|
| Maxi | Name Recall | 88.0% | **92.0%** | +4.0pp |
| Provigo | Name Recall | 90.5% | **95.2%** | +4.7pp |
| IGA | Quantities | 81.0% | **85.7%** | +4.7pp |
| Super C | Reg Prices | 90.9% | **95.5%** | +4.6pp |
| Metro | Sale Prices | **94.4%** | 88.9% | -5.5pp |
| Provigo | Sale Prices | **100.0%** | 94.7% | -5.3pp |
| Adonis | Origins | **96.8%** | 93.5% | -3.3pp |

### Key Strategies for Accuracy

1. **Dual DPI** - 300 DPI for steps 1-4 (large text), 500 DPI for steps 5-6 (small crossed-out text). Step 3 stays at 300 DPI (500 DPI caused digit confusion)
2. **Section-based processing** - Images are split into overlapping sections to reduce confusion
3. **Multi-temperature majority vote** - Step 5 runs at 3 temperatures, majority filters random digit noise
4. **2-pass self-correction** - Step 5 verifies suspicious values with a second VLM call
5. **Blind cross-provider ensemble** - Step 6 uses Anthropic without showing extracted values (prevents anchoring bias)
6. **Image enhancement** - Contrast (1.5x) and sharpness (2x) for re-extraction in step 6
7. **Provider-specific compression** - 4.5MB limit for Anthropic calls, 19MB for OpenAI

## Full Extraction Results (2026-03-11)

All 72 flyers (6 retailers x 12 weeks) extracted successfully. 18,228 normalized products total.

| Retailer | Flyers | Products |
|----------|--------|----------|
| Adonis | 12 | ~2,600 |
| IGA | 12 | ~3,000 |
| Maxi | 12 | ~2,400 |
| Metro | 12 | ~3,700 |
| Provigo | 12 | ~2,100 |
| Super C | 12 | ~2,800 |
| **Total** | **72** | **~18,200** |

## Development History

### 2026-03-22 - Unit-price fair price comparison, quantity parser fix

- **Fair price switched to unit_price comparison** (`src/api/routes.py`): Previously compared raw shelf prices across retailers for the same `normalized_name`, producing implausible faux rabais (e.g., Mangue rouge: 1 unit at 2.50$ vs 2kg box at 7.99$ = -220%). Now compares `unit_price` ($/kg, $/L, $/unit) instead of `price`. Groups by `(normalized_name, unit_group)` where `unit_group` merges $/kg and $/L as `$/mass_vol` (density ≈ 1). Products with incompatible unit types ($/unit vs $/kg) are never compared
- **Outlier filters for fair price** (`src/api/routes.py`): Cross-retailer median CTE (`nn_fair`) adds `HAVING MAX(unit_price) / MIN(unit_price) <= 4` spread filter to exclude groups with bad unit_price parses (e.g., ambiguous "12-15/355 ml"). Historical average CTE (`nn_hist`) adds `HAVING STDDEV(unit_price) / AVG(unit_price) <= 0.5` CV filter to exclude products with unstable pricing
- **vs_market_pct capped ±80%** (`src/api/routes.py`): `GREATEST(-80, LEAST(80, ...))` prevents extreme display percentages from remaining edge cases
- **Decimal serialization fix** (`src/api/routes.py`): `unit_price` from SQL `NUMERIC` column was returned as Python `Decimal` (serialized as string in JSON) when `parse_quantity()` couldn't parse the quantity. Added `unit_price` to the float conversion loop. This was causing deals to not display at all (JS template literal failed silently on string unit_price)
- **parse_quantity "un." support** (`src/helpers.py`): Added `un.` and `un` as aliases for `unité` in both single-unit and N-unit patterns. "5un." now correctly parses as `(5.0, 'unité')` enabling unit price calculation for products like avocats

### 2026-03-22 - Feedback system (splash page + deal flagging), cahier de charges

- **Splash page with survey** (`src/templates/base.html`): Modal overlay on first visit (localStorage check) with 3-step flow: welcome → 7-feature star rating survey → thank you. Rates Aubaines, Comparateur, Mon Panier, Tendances, Quand acheter?, Explorateur, Le coin de Mon Mart (1-5 stars each) + overall rating + free-text comment. Interactive star buttons in pure CSS/JS (no external lib). Stored in `feedback_survey` table (PostgreSQL). z-index 20000
- **Deal flag reporting** (`src/templates/deals.html`): Flag button (fa-flag, red, opacity 0.5 → 1 on card hover) next to add-to-basket on every deal card. Opens modal pre-filled with product name, retailer, price. Dropdown for issue type: "Prix incorrect", "Quantite incorrecte", "Mauvais produit / nom incorrect", "Autre". Optional description field. Stored in `feedback_deal_flags` table (PostgreSQL)
- **5 feedback API endpoints** (`src/api/routes.py`): `POST /api/feedback/survey` (submit), `GET /api/feedback/survey/results` (admin, with averages), `POST /api/feedback/deal-flag` (submit), `GET /api/feedback/deal-flags` (admin, filterable by `?resolved=`), `PATCH /api/feedback/deal-flags/<id>/resolve` (mark resolved with note)
- **Protected feedback tables** (`src/load_db.py`): `feedback_survey` and `feedback_deal_flags` created with `CREATE TABLE IF NOT EXISTS` in SCHEMA_SQL but deliberately NOT included in DROP_SQL — user feedback data is irrecoverable and must survive `--reset`
- **Cahier de charges** (`docs/CAHIER_DE_CHARGES.md`): 600-line requirements specification documenting all system exigences: 50+ functional requirements (collection, extraction, normalization, BD, 10 web pages, chatbot, pipeline, evaluation), non-functional requirements (performance, reliability, accuracy thresholds, security, deployment, responsive), full API reference, glossary

### 2026-03-20 - Chatbot deals→basket fix, hyphen normalization, Explorer/MonMart/Calendrier pages

- **Chatbot deals→basket flow fixed** (`src/api/chat.py`): When user asked for best deals then "add to cart", the chatbot was adding WRONG products — it passed generic `comparable_name` (e.g., "pain") instead of specific `normalized_name` (e.g., "Pain tranché"), causing the basket to find a random product in that category at a random retailer. Fix: `_add_all_to_basket` now includes `name` (normalized_name), `comparable_name`, and `retailer`. `_tool_add_to_basket` prioritizes the specific `name` for basket actions. Tool definition updated to accept `name` as primary field
- **Hyphen normalization mismatch fixed** (`src/api/chat.py`, `src/api/routes.py`, `src/templates/base.html`, `src/templates/basket.html`): `_normalize_name()` converted hyphens to spaces ("essuie-tout" → "essuie tout") but DB `comparable_name` stores hyphens. This caused exact match failures even when the LLM correctly passed the DB value. Fix: `_resolve_comparable_name()` now tries raw name first (preserves hyphens), adds `REPLACE(comparable_name, '-', ' ')` flexible matching. Frontend `addToBasketGlobal` and `addItem` no longer strip hyphens. `/api/compare` endpoint also handles hyphen/space mismatches
- **Chatbot anti-substitution rules** (`src/api/chat.py`): Removed aggressive `_resolve_product_name()` that fell back to individual word matching (caused "crème glacée vanille" → "vanille"). New `_resolve_comparable_name()` uses safe strategies: raw exact → normalized exact → flexible hyphen → reverse ILIKE → normalized_name match. System prompt explicitly forbids auto-substitution, requires user confirmation for partial matches
- **Explorer page** (`src/templates/explorer.html`, `src/api/routes.py`): New 3-level drill-down page: category dropdown → comparable products grid → individual products (normalized_names) with prices, retailers, discount badges, estimated price indicators. New endpoint `/api/explorer/products/<comparable_name>`
- **Mon Mart page** (`src/templates/monmart.html`): Personalized grocery dashboard with best deals by category, price alerts, shopping suggestions
- **Calendrier page redesign** (`src/templates/calendrier.html`): Merged historique functionality, added product cards with price history chart, improved promotion calendar grid
- **Removed pages**: Deleted `changements.html` (price changes) and `dashboard.html` (economic indicators) — functionality consolidated elsewhere
- **Per-unit pricing for prepared foods** (`src/helpers.py`): Added `aile de poulet` and `pain` to `PER_UNIT_PRODUCTS` for correct $/unit comparison instead of $/kg
- **Results**: 23,408 products loaded, chatbot now correctly adds exact deal products to basket with correct retailer and price
- **Mon Mart mobile fix** (`src/templates/monmart.html`): Hero stats cards overflowed on mobile (text/numbers breaking out of containers). Changed from `flex` row to `grid-template-columns: 1fr 1fr` (2x2 grid) on screens <768px, reduced font sizes, added `white-space: nowrap` + `text-overflow: ellipsis`

### 2026-03-16 - DB parity fix, lb/kg correction for meat/seafood, orphan cleanup

- **unit_price/unit_type stored in fact_price** (`src/load_db.py`): Added `unit_price NUMERIC(10,4)` and `unit_type TEXT` columns to `fact_price` schema. Production DB was recomputing unit prices via `parse_quantity()` instead of using pre-computed values from normalized JSON, causing precision estimate divergence (local vs production). Now both environments read the same stored values
- **Orphan dim_product cleanup** (`src/load_db.py`): After each load, deletes `dim_product` rows not referenced by any `fact_price` record. Previous normalizations accumulated ~12,000 stale entries per DB
- **Normalization API uses stored unit_price** (`src/api/normalization.py`): `_load_from_db()` now SELECTs `fp.unit_price, fp.unit_type` directly instead of recomputing. Removed `parse_quantity` import
- **Improved lb/kg regular price correction** (`normalize_outputs.py`): `fix_lb_kg_regular_prices()` now detects lb/kg confusion in meat/seafood categories ("Viandes et volailles", "Poissons et fruits de mer") even when quantity doesn't contain "lb". Uses ratio range [2.2, 2.95] with minimum 5% corrected discount to avoid false positives. Fixes 9 additional products (e.g., Maple Leaf Prime chicken $30.99 → $14.06 regular price)
- **Results**: 133 total lb/kg corrections (124 existing lb-based + 9 new non-lb meat/seafood). Both DBs now show identical metrics: 90.6% precision, 23,437 products, 2,770 comparable names

### 2026-03-16 - Brand-rich normalization, taxonomy comparable_name, quantity/price stats, deploy skill

- **Brand-rich `normalized_name`** (`normalize_outputs.py`): Changed LLM prompt from "strip to generic" to "keep maximum detail". `normalized_name` now preserves brands, formats, descriptors (e.g., "Fromage cheddar Black Diamond" instead of "Fromage cheddar"). Removed `strip_brands_from_products()` calls from both `normalize_file()` and `reprocess_local()`. Removed `enrich_generic_with_brand()` recovery blocks (no longer needed)
- **Taxonomy-level `comparable_name`** (`normalize_outputs.py`): Rewrote `make_comparable()` with root-product extraction for maximum cross-retailer matching. Three-tier hierarchy: category → comparable_name (taxonomy root like "fromage") → normalized_name (brand-rich display). New data structures: `COMPOUND_PRODUCTS` (~40 multi-word entries like "macaroni au fromage", "beurre d'amande"), `PRODUCT_ROOTS` (~80 single-word roots like "fromage", "yogourt", "biere"), `BRAND_ROOT_MAP` (~30 brand→root mappings for brand-only products like "Heineken"→"biere"). Apostrophe-safe matching: match form uses spaces, display form preserves apostrophes
- **Quantity & price stats** (`normalize_outputs.py`): Added `compute_quantity_stats()` and `compute_regular_price_stats()` — compute min/max/avg per `comparable_name` across all data, enrich each product with `qty_min`, `qty_max`, `qty_avg`, `qty_unit`, `reg_price_min`, `reg_price_max`, `reg_price_avg`
- **Dedup fix** (`normalize_outputs.py`): Changed deduplication grouping from `comparable_name` to `normalized_name` to prevent cascading product loss (taxonomy-level names were merging different products from same retailer/date)
- **Normalization dashboard** (`src/api/normalization.py`, `src/templates/normalization.html`): Dual cross-retailer stats showing both `comparable_name` (taxonomy) and `normalized_name` (specific product) breakdowns side by side. Precision now computed on `normalized_name` groups (more meaningful). False merges table uses `normalized_name`
- **Custom skills** (`.claude/skills/`): Created `/deploy` skill (load DBs + Railway deploy + restart viz + update CLAUDE.md/JOURNAL.md/README.md) and `/push` skill (commit + push to origin, create branch if needed)
- **Results**: 23,437 products (13 weeks), 2,770 unique comparable names, 615 at 2+, 336 at 3+, 239 at 4+, 189 at 5+, 136 at all 6 retailers

### 2026-03-15 - Dual DPI pipeline, new test set, project cleanup

- **Dual DPI in main orchestrator** (`src/extraction/orchestrator.py`): Ported dual-DPI extraction from test scripts to the main pipeline. Steps 1-4 use 300 DPI (large text: names, origins, quantities, sale prices). Steps 5-6 use 500 DPI (small text: regular prices, validation). Step 3 (quantities) stays at 300 DPI — 500 DPI caused digit confusion in testing. Section bounds are automatically scaled between resolutions
- **New test set 20260305**: Replaced old 14-page test set (20260205+20260122, GPT-4o era) with 6 fresh pages from 20260305 (one per retailer, 130 GT products). New GT files verified against current flyers. IGA GT fixes: $/lb vs $/kg regular prices, Scène+ price confusion
- **Benchmark matching improvements** (`scripts/benchmark_accuracy_test_data.py`): Added Jaccard word-overlap bonus for compound "ou" products (≥3 shared words, ≥0.4 Jaccard). Containment bonus now requires ≥3 words in shorter name. Added prepared food keyword exclusion for origin evaluation. Added quantity equivalences: bare count = count+un, multi-pack weight = count
- **Test results**: Names 95.1%, Origins 93.0%, Quantities 90.6%, Sale Prices 92.0%, Regular Prices 89.0% (F-scores)
- **CropFirst cleanup**: Deleted all CropFirst artifacts — `run_cropfirst_pipeline.py`, `run_batch_cropfirst.py`, `run_auto_cropfirst.py`, `src/ocr_pipeline/` module, `config/cropfirst_*.txt` prompts, `scripts/benchmark_accuracy_cropfirst.py`, `scripts/extract_single_page.py`, `scripts/extract_test_pages_improved.py`, `scripts/compare_*.py`. Deleted `data/output_raw/`, `data/output_ocr/`, `data/ocr_sections/`, old result directories (results_cropfirst, results_gpt4o, results_improved). Cleaned up stale `__pycache__/` and `.DS_Store` files
- **13th week data** (20260312): Running extraction pipeline with updated dual-DPI orchestrator

### 2026-03-09 - Yogurt normalization fix, GPT-5.4 benchmark, prompt cache investigation

- **Yogurt normalization fix** (`normalize_outputs.py`): Yogurt products were appearing only as "yogourt nature" without brand or fat percentage. Root causes: yogurt brands (Liberté, Danone, Oikos, Activia, Iögo, Olympic, Yoplait, Riviera, etc.) were in BRANDS_TO_STRIP instead of BRANDS_TO_KEEP; no DEGENERALIZE_RULES for yogurt; LLM prompt examples showed stripping brands. Fix: moved 12+ yogurt brands to BRANDS_TO_KEEP, added 20 yogurt de-generalization patterns (fat %, greek, drinkable, probiotic, etc.), added 4 yogurt-specific LLM prompt examples. Reprocessed all 72 normalized files
- **GPT-5.4 benchmark** (tested and rejected): Ran full 6-page benchmark with GPT-5.4 on feature branch. Results: FAIL on all metrics — Name Recall 92.2% (ref 94.3%), Origins 78.4% (ref 92.3%), Quantities 86.9% (ref 91.7%), Sale Prices 83.7% (ref 97.0%), Regular Prices 85.2% (ref 95.2%). Also 34% more expensive ($0.283/page vs $0.212/page). GPT-5.2 remains optimal
- **Prompt cache optimization investigation**: Explored restructuring OpenAI API calls to share image prefix across 6 extraction steps (each step sends same image with different prompt). Tested moving extraction instructions from `system` to `user` role with image as shared prefix. Result: FAIL — Name Recall dropped to 91.5%, Sale Prices to 93.8%. Metro and Provigo severely affected (-15.8pp, -22.2pp). GPT models follow system instructions more strictly than user content. Reverted
- **Token usage tracking**: Added class-level token counters to `LLMOCRExtractor` (input, output, cached tokens, call count) with `reset_token_counters()` and `get_token_usage()` methods. Confirmed OpenAI automatic prefix caching is already active (~15% of input tokens cached)
- **Finding**: OpenAI auto-caching already provides ~15% token savings. Cross-step image caching would require architectural changes that degrade accuracy. GPT-5.2 remains the best price/performance model for this pipeline

### 2026-03-05 - Mobile responsive design, pipeline fixes, new features

- **Full mobile responsive** (all 10 pages): Added CSS `@media` queries for screens <768px across all templates. Sidebar collapses to bottom tab bar on mobile. Deal cards, basket, compare, trends heatmap, historique, calendrier, normalization — all adapt to small screens
- **Basket quantity support** (`src/templates/basket.html`): Users can now adjust item quantities (spinner). Better-price indicator updated to use unit prices for accurate comparison
- **Price changes page** (`src/templates/changements.html`): New page showing week-over-week price changes with unified unit comparison, normalization DB fallback for products missing from current week
- **Leaf favicon**: Updated favicon from cart emoji to leaf design
- **Pipeline fixes** (`run_batch_extraction.py`, `run_weekly_pipeline.py`): Fixed extraction bugs, added price corrections for known anomalies, region/date display on mobile header
- **Mobile header**: Region and date chips moved to dedicated second row for better mobile layout
- **12th week data** (20260305): Extracted and loaded, bringing total to 72 flyers and ~18,200 normalized products

### 2026-03-04 - Production deployment on Railway, responsive fixes, favicon, custom domain

- **Railway deployment**: Deployed Flask viz-service to Railway (https://nutriprix-production.up.railway.app). Slim Docker image (~50MB) using `requirements-web.txt` (6 deps, no torch/sentence_transformers). Dockerfile at project root uses `${PORT:-5000}` for Railway port injection
- **Dual database loading** (`src/load_db.py`): `main()` now loads into both local Docker DB and Railway production DB simultaneously. `get_production_connection()` reads `PRODUCTION_DATABASE_URL` from environment. Incremental loading (SHA-256 hashes) works independently on each DB
- **DATABASE_URL support** (`src/helpers.py`): `get_db_connection()` now supports single `DATABASE_URL` env var (Railway/Render pattern) with fallback to individual `POSTGRES_*` vars (Docker local)
- **Home redirects to deals** (`src/frontend/routes.py`): `/` now redirects to `/deals`. Dashboard moved to `/dashboard`
- **Responsive CSS fixes** (`src/templates/base.html`, `src/templates/deals.html`): Removed `overflow-x: hidden` from body, added it to `.main-content` with `min-width: 0`. Filters bar uses `flex-wrap: wrap` instead of `overflow-x: auto`. Search box flexible (`flex-shrink: 1`, `min-width: 140px`). Deals grid uses `minmax(min(270px, 100%), 1fr)`. Hero stats use `flex: 1 1 120px`
- **Favicon**: SVG inline favicon (teal rounded square with cart emoji) added to `base.html` and `analysis.html`
- **Custom domain**: `www.nutriprix.ca` configured as Railway custom domain with CNAME via Squarespace DNS
- **Deployment files**: `Dockerfile` (root), `railway.json`, `.railwayignore`, `requirements-web.txt`, `Procfile`, `DEPLOYMENT.md`

### 2026-03-04 - NutriPrix Chatbot, basket alignment & better-price indicator, robust product search

- **NutriPrix Chatbot** (`src/api/chat.py`, `src/templates/base.html`): New overlay chatbot (bottom-right FAB) powered by OpenAI GPT-4.1-mini with function calling. 10 tools: `search_products`, `get_price`, `add_to_basket`, `get_deals`, `get_price_history`, `get_promotion_calendar`, `compare_basket`, `get_trends`, `get_retailer_ranking`, `navigate_to`. Conversation history (20 messages) managed client-side. Quick action chips for common tasks. Max 5 tool-call rounds per request. Cost ~$0.002-0.005 per turn
- **Robust product name resolution** (`src/api/chat.py`): Shared `_resolve_product_name()` used by all 10 tools. 4-step resolution: exact match → ILIKE substring → multi-word AND (with word dropout) → individual words. `_normalize_name()` handles lowercase, hyphens→spaces, accent stripping, French singularization
- **Multi-word AND search** (`src/api/chat.py`): Long queries like "Pain tranché biologique Première Moisson" now work even if some words are absent from `comparable_name`. Tries all words with AND, then drops one word at a time. Applied to both `_resolve_product_name` and `_tool_search`
- **Deal→basket retailer preservation**: System prompt updated to pass `comparable_name` AND `retailer` from deals directly to `add_to_basket` without redundant `search_products` calls. `_hint` fields in tool results reinforce this
- **Suggestions return displayName** (`src/api/routes.py`): `/api/suggestions` now returns `{value: comparable_name, label: normalized_name}` for proper casing in autocomplete and basket
- **Hyphen normalization everywhere**: `addToBasketGlobal()`, `addItem()`, `/api/compare/<name>` all normalize hyphens→spaces and collapse whitespace
- **Basket 6-column grid alignment** (`src/templates/basket.html`): Replaced grouped meta+price columns with 6 individual fixed-width columns (checkbox 20px | name 1fr | retailer 110px | qty 58px | price 70px | delete 24px). Each element in its own grid cell for vertical alignment across rows
- **Better-price indicator** (`src/templates/basket.html`): When a cheaper retailer exists, shows "↓ X$ chez Y (-Z$)" below the item row, clickable to open retailer picker
- **displayName support** (`src/templates/basket.html`, `historique.html`, `calendrier.html`): Products show `normalized_name` (proper casing) instead of `comparable_name` (lowercase)

### 2026-03-04 - Estimated regular prices, retailer choice in basket/compare, savings calculator, bakery unit fix

- **Estimated regular prices for all products** (`src/api/routes.py`, `src/templates/compare.html`, `src/templates/basket.html`): DB has 5,780 unique products but only ~1,233 in current flyers. Now shows **estimated regular prices** for products not in current circulaires using last known `COALESCE(regular_price, price)`. Suggestions search all 5,780 products. Compare endpoint returns both current + estimated prices with `is_estimated` flag and `last_seen_date`. UI shows dashed-border cards with "Prix estimé" badge for estimated prices. Basket shows clock icon for estimated items and count in summary
- **Retailer choice in basket** (`src/templates/basket.html`, `src/templates/base.html`): When adding a product from search, inline retailer picker shows all available prices sorted by unit price. User picks their store. `addToBasketGlobal(name, retailer)` with localStorage persistence. Change retailer button on each basket item. Dedup on name only (one entry per product, updates retailer if different)
- **Selectable cards in compare** (`src/templates/compare.html`): Click to select a card (visual check circle), then "Ajouter au panier" adds the selected retailer. Auto-selects best price card
- **Savings calculator** (`src/templates/basket.html`): Green savings card shows estimated savings vs regular price using `regular_price` from API response
- **Bakery per-unit pricing** (`src/helpers.py`): Added `PER_UNIT_CATEGORIES` set — forces "Boulangerie et pâtisserie" products to use $/unit comparison instead of $/kg (bread is compared per loaf, not per kilogram)
- **Always show unit price** (`src/templates/compare.html`, `src/templates/basket.html`): Unit price parenthetical shown even when equal to item price (e.g., bread: "2,00$ (2,00$ / l'unité)")

### 2026-03-03 - Slash parsing fix, unit-aware false merge detection, compare UI overhaul, suggestions cleanup

- **Slash parsing fix** (`src/helpers.py`, `normalize_outputs.py`): `48/355 ml` was parsed as 0.355L instead of 17.04L. Added ratio heuristic: `val1/val2 >= 0.3` → variant sizes (take max), `< 0.3` → pack × unit (multiply). Fixes Molson Export ($198/L → $4.14/L), pain panini ($92/kg → $2.56/kg). Added multi-pack weight handler for `6/54g` patterns
- **Unit-aware false merge detection** (`src/api/normalization.py`): `_compute_metrics()` now groups items by `unit_type` before computing price ratios. $/kg and $/L merged as equivalent (`$/mass_vol`, density ≈ 1.0). `has_unit_mismatch` only true when $/unit coexists with $/kg or $/L. Precision estimate improved from 79.5% to 84.8%
- **Normalization dashboard updated** (`src/templates/normalization.html`): Added "Unités" column to false merges table with orange "mixte" badge and tooltip when units are incompatible
- **Compare page: show item prices** (`src/templates/compare.html`): Cards now show actual store price in large text, quantity below, and normalized unit price ($/kg, $/L) in a small pill for comparison. Previously showed normalized price in large text which was confusing for consumers (e.g., $35/kg instead of $7.00 for gouda)
- **Suggestions filtered to current week** (`src/api/routes.py`): `/api/suggestions` now joins with `fact_price` + `latest_per_retailer` CTE to only suggest products available in current flyers. Eliminates stale products like "barre a l'avoine" that have no current prices
- **"ou" products excluded from suggestions**: Added `NOT LIKE '% ou %'` filter to exclude split product residuals (e.g., "avocats ou orange") from autocomplete
- **kg↔L unit conversion** (`src/helpers.py`): Added `('kg', 'L'): 1.0` and `('L', 'kg'): 1.0` to `UNIT_CONVERSIONS` for comparing liquid/solid products on a common basis
- **Post-extraction quantity corrections** (`normalize_outputs.py`): `fix_quantity_mismatches()` corrects quantities when both price ratio (>2x) AND regular price confirm multi-pack hypothesis. `compute_unit_price()` now handles "N unité" counts (e.g., "5 unité" @ $2.99 → $0.60/unit)
- **New tests** (`tests/test_normalization.py`): 3 new tests for slash pack parsing (volume, weight, unit price). Total: 78 tests passing

### 2026-03-02 - Extraction Reverted to GPT-5.2, Normalization Improvements & UI Updates

- **Extraction switched back from Mistral to GPT-5.2**: Mistral extraction quality was noticeably lower than GPT-5.2. Changed `orchestrator.py` steps 1-6 from `"mistral"` back to `"openai"`, page classifier also reverted. Updated `config/pipeline_config.yaml` extraction_provider to `openai`
- **Step 6 configuration**: GPT-5.2 as primary, Anthropic Claude as fallback (for origin re-extraction and blind ensemble verification) — unchanged from before
- **Mistral kept for normalization only**: `normalize_outputs.py` still uses Mistral Large 3 for text-only LLM normalization (cheaper, adequate quality for text tasks)
- **20260226 data re-extracted**: Deleted all 12 output/normalized files and re-ran full extraction pipeline with GPT-5.2. 99 pages extracted in 60.7 min, 1,434 products
- **Normalization: bread and juice brands preserved**: Added PAINS and JUS/NECTARS brand-keeping exceptions in LLM prompt (same pattern as cereals). Moved 11 bread brands (Pom, Villaggio, Bon Matin, St-Méthode, Dempster's, Country Harvest, Première Moisson, Wonder) and 10 juice brands (Tropicana, Oasis, Minute Maid, Del Monte, Mott's, Nestlé, SunRype) from BRANDS_TO_STRIP to BRANDS_TO_KEEP
- **Juice de-generalization rules**: Added 'jus' (12 fruit type patterns) and 'nectar' (4 patterns) to DEGENERALIZE_RULES to prevent over-generic "Jus" names
- **Cross-retailer impact**: Keeping brands increases unique comparable_names (+26.6%) but reduces cross-retailer matches (trade-off: precision vs comparability). Products at 4+ retailers: 468 (all weeks), 37 (week 20260226)
- **Flyer validity period in header**: Replaced today's date with "Circulaire du [start] au [end]" in `base.html` header. Fetches latest flyer date from `/api/deals/stats`, adds 6 days for end date. Auto-updates when new flyers are loaded

### 2026-03-01 - Blueprint Separation, Normalization Dashboard & 6 New Consumer Features

- **API/Frontend Blueprint separation**: Split monolithic `viz_service.py` (~1,400 lines) into modular Flask Blueprints:
  - `src/helpers.py` (164 lines): Shared utilities (`get_db_connection()`, `parse_quantity()`, `enrich_with_unit_prices()`)
  - `src/api/routes.py` (~1,650 lines): All `/api/*` JSON endpoints
  - `src/api/normalization.py` (161 lines): `/api/normalization/metrics` with 5-min TTL cache
  - `src/frontend/routes.py` (111 lines): All HTML page routes
  - `src/viz_service.py` reduced to 33-line app factory registering 3 blueprints
- **Normalization quality dashboard** (`/normalization`): New page showing cross-retailer matching stats, precision estimate, false merge candidates, category distribution doughnut chart
- **Feature 5 — Faux rabais tooltip**: Added `title` attributes to faux-rabais ribbon and market badge showing fair price and % comparison
- **Feature 3 — Unit price sort on deals**: Added "Meilleur prix unitaire" sort option. Since `unit_price` is computed in Python (not a DB column), fetches all deals, enriches, sorts by `unit_price ASC`, then slices for pagination
- **Feature 2 — Provenance filter + badges on deals**: Added origin filter dropdown (local/imported/has_origin/country), visual origin badges with country flag emojis (26 countries mapped), `origins` list in `/api/deals/stats`
- **Feature 4 — 14+ auto-generated insights**: Added 5 new insight queries to `/api/trends/insights`: biggest price drops this week, most promoted category, best local deals, retailer with most new promos, most volatile product. Each wrapped in individual try/except for resilience
- **Feature 1 — Historique des prix page** (`/historique`): New page with product search, good-deal indicator (excellent/good/average/bad vs 11-week average), Chart.js line chart per retailer with dashed average line, category inflation horizontal bars (green=deflation, red=inflation). Two new API endpoints: `/api/historique/product/<name>` and `/api/historique/category-trends`
- **Feature 6 — Quand acheter promotion calendar** (`/calendrier`): New page with product search, promotion frequency prediction card, CSS grid calendar (retailers as rows, dates as columns — green=on sale, gray=not on sale, empty=not available). New API endpoint: `/api/calendrier/product/<name>`
- **Navigation expanded**: base.html sidebar now has 9 pages (added Historique, Quand acheter?, Normalisation)
- **All 97 tests pass** with zero regressions, 32 routes registered

### 2026-03-01 - Weekly Pipeline Automation & Mistral Extraction Switch

- **Branch `automatisation`** created for all automation work
- **Incremental `load_db.py`**: Added `_load_metadata` table with SHA-256 file hashing for delta loading. Replaced blanket `DELETE FROM fact_price` with per-file hash comparison (skip unchanged, delete+reinsert for new/modified). Added compound index `idx_fact_price_retailer_date`
- **Weekly pipeline orchestrator** (`run_weekly_pipeline.py`): Chains download → extraction → normalization → DB load → smoke tests with `StepResult` dataclass, `CostTracker`, and `run_with_retry()`. CLI flags: `--dry-run`, `--step`, `--skip-notify`, `--skip-smoke`, `--test-notify`. Exit codes: 0=success, 1=warning, 2=failure, 3=config error
- **Quality gates** (`src/pipeline/quality_gates.py`): Validates each step against configurable thresholds (min products, unit price coverage, row divergence, etc.)
- **Email notifications** (`src/pipeline/notifications.py`): SMTP via `smtplib` (zero deps). Env vars: `PIPELINE_SMTP_USER`, `PIPELINE_SMTP_PASS`, `PIPELINE_ALERT_EMAIL`
- **Smoke tests** (`src/pipeline/smoke_tests.py`): HTTP endpoint checks + pytest runner. `PIPELINE_VIZ_URL` env var for Docker networking
- **Pipeline config** (`config/pipeline_config.yaml`): Thresholds, retry policy, cost budgets, SMTP settings, smoke test endpoints
- **Download scripts modified**: All 6 downloader classes return structured result dicts `{retailer, files_created, success, error}`. `save_pdf()` returns filename or `None`
- **Mistral 429 retry**: Added infinite retry with exponential backoff to `_call_mistral()` in `ocr_llm.py` (was missing, unlike OpenAI/Anthropic)
- **Extraction switched to Mistral Large 3**: Changed default model from `pixtral-large-latest` to `mistral-large-2512` in `ocr_llm.py`. Orchestrator steps 1-6 switched from `"openai"` to `"mistral"`. Added `elif provider == "mistral"` to all 6 step files (steps 1-5 were falling through to OpenAI!)
- **Docker pipeline service**: Added `pipeline` service to `docker-compose.yml` with profiles, volume mounts, and `PIPELINE_VIZ_URL=http://viz-service:5000`. Updated `Dockerfile` to include orchestrator files
- **Merge race condition fix**: `run_batch_extraction.py` now uses glob-based page file cleanup instead of range-based iteration, preventing orphaned page files from Docker volume sync timing
- **First automated pipeline run**: Week 20260226 extracted with Mistral in Docker. 72 pages, 40 min, $5.00 total ($3.60 extraction + $1.40 normalization). All 5 HTTP smoke tests + pytest pass

### 2026-02-28 - Normalization Migration to Mistral & Academic Critique

- **Deals UI improvements** (Feb 26): Major visual overhaul of `/deals` page — improved product cards, better responsive design
- **NORMALIZATION_CRITIQUE.md**: 800+ line academic critique identifying 7 critical issues: semantically destructive descriptor stripping, catastrophic fuzzy merges (0.85 threshold), taxonomy inconsistency, incoherent singularization, GPT/Mistral divergence, circular evaluation methodology, two-phase pipeline destroying semantic information
- **Normalization migrated from GPT-5.2 to Mistral Large 3** (`mistral-large-2512`): ~4x cheaper, comparable quality with improved local post-processing
- **normalize_mistral.py created then consolidated into normalize_outputs.py**: Single pipeline file now uses Mistral for LLM phase
- **Fuzzy threshold raised 0.85→0.90**: Eliminates most false merges (chat/chien, radis/raisin, pamplemousse rose/rouge) at cost of ~10 cross-retailer matches
- **14 new confusable blacklist pairs** (20 total): pomme de terre variants, concombre types, boeuf mi-maigre/maigre, croustille brands, fromage fondu/à fondue
- **Conservative descriptor stripping**: Removed patterns for product-defining words (haché, surgelé, fumé, cru, cuit, pané, frit, entier, tranché, mélangé, farci, grillé, rôti, en sachet/pot/boîte)
- **French singularization**: Deterministic rules for -s, -eaux→-eau, -aux→-al, -es→-e with invariable word list
- **De-generalization rules**: 17 categories of rule-based subtype enrichment (yogourt 1→15+ subtypes, fromage 1→15+, pizza -91% in generic bucket)
- **Unit prices**: `parse_weight_kg()`, `parse_volume_litre()`, `compute_unit_price()` — 95% of products get unit prices
- **Empty name recovery**: Fallback for complex "ou" entries where Mistral returns empty strings
- **New "Animaux" category** added (16 total)
- **evaluate_normalization.py**: Gold standard evaluation via price ratio heuristics, PR curve sweep, CSV export
- **evaluate_advanced.py**: Ablation study (8 configs), baseline comparisons (exact/Jaccard/TF-IDF), temporal analysis (10 weeks), bootstrap CIs (2000 resamples)
- **test_normalization.py**: 54 unit tests across 10 test classes
- **Cleanup**: Deleted `benchmark_mistral_ocr3.py`, `benchmark_mistral_vlm.py`, `ACCURACY_REPORT_MISTRAL_OCR3.md`, `ACCURACY_REPORT_MISTRAL_VLM.md`, `NORMALIZATION_ANALYSIS.md`, `analyze_normalized.py`, `analyze_retailer_overlap.py`, `data/normalized_output_mistral/`
- **Results**: 4,978 unique comparable_names (+19.2%), 436 at 4+ retailers, 123 at 6 retailers, 0 empty names, 16,346 unit prices computed

### 2026-02-27 - Mistral Large 3 Benchmark & Temperature Bug Fix

- **Mistral temperature bug fix** (`src/ocr_llm.py`): `_call_mistral()` was hardcoding `temperature: 0` and ignoring the parameter passed from `_call_llm()`. Also `_call_llm()` wasn't forwarding `max_tokens` and `temperature` to `_call_mistral()`. This meant Step 5's multi-temperature majority vote (0.1, 0.3, 0.5) was running 3 identical calls at temperature 0, wasting API calls with no accuracy benefit
- **Re-ran Mistral Large 3 5-step benchmark** with the fix: Name Recall improved +2.1pp (93.6% → 95.7%, now beats GPT-5.2), Quantities +1.0pp (90.9% → 91.9%, now beats GPT-5.2), Regular Prices tied at 95.2%
- **Origin evaluation changed to produce-only**: `benchmark_accuracy_train_data.py` evaluates origins only for fresh fruits & vegetables (not meat, dairy, beer, etc.). Uses `FRESH_FRUIT_VEG_KEYWORDS` + `is_fresh_fruit_or_vegetable()` with word-boundary regex matching to prevent false positives (e.g., "ail" no longer matches "ailes de poulet")
- **Extraction caching** added to `benchmark_mistral_5step.py`: saves extraction results to `data/benchmark/mistral_5step_cache/` to avoid re-running expensive API calls. Use `--force` to re-extract
- **Updated accuracy reports**: `ACCURACY_REPORT_MISTRAL_5STEP.md` now includes per-retailer per-attribute side-by-side comparison with GPT-5.2
- **Key finding**: Mistral Large 3 with the same 5-step pipeline achieves 95-97% of GPT-5.2 accuracy at ~3.6x lower cost. The pipeline architecture matters more than the model choice

### 2026-02-23 - Web Dashboard, Fair Price & Normalization Fix

- **PostgreSQL star schema**: Created `src/load_db.py` with dim_product, dim_retailer, dim_date, fact_price tables. Docker compose with PostgreSQL + viz-service
- **Dashboard redesign**: Material Design 3 inspired, base.html with sidebar navigation, 5 consumer pages
- **Deals page** (`/deals`): Hero stats, deal cards with product emoji headers (~90 product mappings), category-colored gradient backgrounds, discount badges, category/retailer dropdown filters, pagination
- **Compare page** (`/compare`): Product search with autocomplete, cross-retailer price cards with unit price normalization, price history Chart.js line chart, related products
- **Basket page** (`/basket`): Shopping list builder, cross-retailer cost comparison, "smart split" optimization (cheapest item per retailer)
- **Trends page** (`/trends`): Category x retailer heatmap (Chart.js matrix), retailer ranking bar chart (overall & by category filter), auto-generated text insights (cheapest retailer, per-category leaders, inflation trends)
- **Admin page** (`/admin`): Refactored product browser with search, multi-filter (category/retailer/date), fixed-column table, pagination
- **parse_quantity()**: Unit price normalization — parses quantity strings (lb, kg, g, ml, L, unité, multi-packs), determines dominant unit type, flags mismatches for fair cross-retailer comparison
- **Cross-retailer fair price (Layer 1)**: `PERCENTILE_CONT(0.5)` median across 3+ retailers, `vs_market_pct` computation, market badges on deal cards (great/good/above thresholds)
- **Sort options**: "Plus gros rabais" (discount %), "Meilleur vs marche" (below market), "Faux rabais" (above market despite "on sale")
- **Category filter**: Changed from horizontal pills to dropdown select
- **Cereal brand exception**: Modified normalization prompt to always keep brand names for cereals (prevents "Céréales Kellogg's" → "Céréale")
- Finding: ~40% of deals with market comparison data are priced ABOVE the market median despite being advertised as "on sale"

### 2026-02-22 - Product Normalization Pipeline (later migrated to Mistral on 2026-02-28)

- Created `normalize_outputs.py` for cross-retailer product comparison
- **Phase 1 (LLM)**: GPT-5.2 text-only calls — category assignment, name normalization, product splitting
- **Phase 2 (Local)**: `comparable_name` via lowercase + accent stripping + descriptor removal + fuzzy grouping
- 15 French supermarket categories, multi-product "ou" splitting
- `--reprocess` flag for local-only re-processing (no API calls, ~5 seconds)
- Improved LLM prompt: better brand handling, attribute preservation (milk %, K-Cup/Nespresso, fruit varieties), consistency examples → +38 at 4+ retailers (+9.2%), +11 at 6 retailers (+8.9%)
- Local post-processing fixes: confusable pair blacklist (cuisse/saucisse de poulet), context-aware rôti stripping, empty-string fallback in `make_comparable`
- **Cheaper model comparison**: GPT-4.1-mini (40.9% name divergence) and GPT-4o-mini (45.7%) both failed — poor French singularization, brand handling, and instruction following
- Original results: 13,336 → 17,349 products, 4,177 unique comparable names, 444 at 4+ retailers, 127 at all 6

### 2026-02-22 - Batch Extraction + Page-Level Concurrency

- Created `run_batch_extraction.py` for automated extraction of all flyers
- Added infinite 429 retry with exponential backoff (capped at 120s) to `ocr_llm.py` for both OpenAI and Anthropic
- Implemented page-level concurrency: individual pages from different flyers process simultaneously via ThreadPoolExecutor
- Added automatic per-flyer merging: per-page JSON files merge into a single `{retailer}_{date}.json` when all pages complete
- Thread-safe progress tracking with flyer completion detection
- Resumption support: script detects completed pages/flyers and only extracts what's missing
- Extracted all 54 flyers (606 pages, 11,644 products) in 1.9 hours at concurrency 8 with only 1 transient 429
- Accuracy fixes: improved Step 2 origin prompts for Quebec/Canada flag distinction and packaged products with visible flags, Step 5 multi-variant product handling, Step 6 expanded origin re-extraction to non-fresh products

### 2026-02-16 - GPT-5.2 Migration + Benchmarking

- Migrated all extraction steps from GPT-4o to GPT-5.2
- Fixed download resolution issue in flyer downloader
- Created ground truth files for 6 pages of 20260212 flyers (manually verified)
- Built benchmark script (now `benchmark_accuracy_train_data.py`) with fuzzy matching for fair comparison
- Added relaxation rules: meat/dairy origin tolerance, unité≡specific grams, "ou" variant acceptance

### 2026-02-05 - Step 6 Validation + Optimization

- Created step 6 with 3 validation tasks (duplicates, origins, regular prices)
- Tested 8 optimization improvements, kept 6:
  - Encoding fix, image enhancement, expanded keywords, Anthropic fallback for origins
  - Blind ensemble (fixes anchoring bias), multi-temp majority vote (biggest win: +10% reg prices)
- Reverted: DPI 400 (Anthropic 5MB limit), anchored ensemble (bias)
- Code cleanup: deleted legacy PaddleOCR, product dictionary, old validation service
- Project restructuring: moved files to `src/extraction/`

### 2026-02-02/03 - 6-Step Architecture

- Built the step-by-step extraction approach (one attribute per step)
- Step 1 achieved 98.9% F1-score on product names
- 5-step approach reached ~80% accuracy, then near 100% with 2-pass validation
- Created orchestrator for automated pipeline execution with resumption support

### 2026-01-19 - VLM Pivot

- Switched from PaddleOCR to direct VLM extraction (GPT-4o)
- Tried 4 approaches: hybrid OCR+VLM, V2 two-pass, optimized local, pure VLM
- Pure VLM with structured prompts won over hybrid approaches

### 2025-12-25 - Initial OCR System

- PaddleOCR-based extraction with LLM structuring
- Functional but poor quality on visually complex flyer pages
- Flask dashboard and Docker setup

### 2025-12-10/17 - Project Setup

- Flyer downloader for 6 Quebec retailers
- Duplicate detection, automated download scheduling

## Environment

- Python 3.12
- OpenAI GPT-5.2 for VLM extraction (primary, steps 1-6)
- OpenAI GPT-4.1-mini for chatbot (function calling, cheap)
- Anthropic Claude Sonnet for Step 6 cross-verification / fallback (blind ensemble)
- Mistral Large 3 (`mistral-large-2512`) for normalization (text-only, cheaper)
- PIL/Pillow for image processing
- pdf2image for PDF conversion
- Docker: PostgreSQL 13, Flask viz-service, pipeline runner

## Notes for Future Sessions

- The `_section_bounds` field in products tracks which section of the page they came from (helps with re-extraction)
- Fresh produce keywords are defined in `src/extraction/step6_validate.py` for origin re-extraction
- The `_validation_completed` marker indicates all 6 steps have run
- Regular prices may legitimately be missing (some products/flyers don't show them)
- Anthropic API has a 5MB image limit — use provider-specific compression
- Never show extracted values to a verifying LLM (anchoring bias)
- Multi-temp sampling filters random digit confusion but not systematic VLM limitations
- See `docs/JOURNAL.md` for the full chronological development narrative
- Benchmark data is split into train (`data/train_and_test_data/train/`, 20260212, 6 pages used for GPT-5.2 development) and test (`data/train_and_test_data/test/`, 20260305, 6 pages, held-out). GT files named `{retailer}_{date}_page{N}_gt.json`. Train script loads `train_set.json`, test script loads `test_set.json`. The test script integrates extraction (extracts with GPT-5.2 if results are missing or `--force` is used, caches results)
- **429 rate limits**: `ocr_llm.py` retries 429s infinitely with exponential backoff (5s, 10s, 20s... capped at 120s). Running 2+ retailers concurrently can trigger heavy rate limiting; page-level concurrency within one batch run at concurrency 8 is safe
- **Batch extraction**: `run_batch_extraction.py` uses page-level parallelism (not flyer-level). Each page is an independent thread pool task. Flyers merge automatically when all their pages complete
- **Quota vs rate limit**: A 429 "quota exceeded" error won't resolve with retries — requires adding OpenAI credits. The infinite retry loop will detect this but won't distinguish it from temporary rate limits
- **Normalization model**: Now uses Mistral Large 3 (`mistral-large-2512`) — cheaper than GPT-5.2 with comparable quality thanks to improved local post-processing. GPT-4.1-mini and GPT-4o-mini produce 40-46% name divergence and are not viable
- **Confusable blacklist**: `normalize_outputs.py` has 20 product pairs blocked from fuzzy merging despite high similarity (>0.90). Add new pairs to `CONFUSABLE_BLACKLIST`
- **Empty-string safety**: `make_comparable()` has a fallback — if regex stripping removes the entire name, the original is kept. Additionally, LLM empty name recovery falls back to brand-stripped original
- **Fuzzy threshold**: Now 0.90 (was 0.85). Cross-category matching uses 0.95. Lower thresholds create false merges (chat/chien, radis/raisin)
- **De-generalization**: 17 rule-based categories in `normalize_outputs.py` enrich over-generic LLM names. Add new rules to the degeneralization maps when new generic bucket issues are found
- **Unit prices**: `unit_price` and `unit_type` fields on each normalized product. `parse_weight_kg()` and `parse_volume_litre()` handle kg/g/lb/oz and L/ml respectively
- **Normalization evaluation**: Use `scripts/evaluate_normalization.py` for quick precision estimates, `scripts/evaluate_advanced.py --all` for full academic evaluation suite
- **docs/NORMALIZATION_CRITIQUE.md**: Comprehensive academic critique document — reference for understanding design decisions and known limitations
- **Docker compose**: Use `docker compose -f config/docker-compose.yml` — the compose file is in `config/`, not the project root
- **Cereal brand exception**: The normalization prompt has a cereal-specific rule to always keep brand names
- **Fair price threshold**: Only products at 3+ retailers get a fair_price (below that, median is unreliable). The `fair_prices` CTE uses `HAVING COUNT(DISTINCT r.name) >= 3`
- **vs_market_pct**: Positive = below market (good deal), negative = above market (false rebate). Formula: `ROUND((1 - price / median_price) * 100)`
- **dashboard.html and analysis.html**: These two pages have standalone layouts (not using base.html) with their own sidebar. All other pages use `base.html`
- **Product emoji matching**: `getProductVisual()` in deals.html uses 3-tier matching: exact comparable_name → substring (longer keys first for specificity) → category fallback emoji
- **Mistral provider**: `ocr_llm.py` supports `provider="mistral"` with default model `mistral-large-2512`. Used for normalization only. The Mistral API endpoint is `https://api.mistral.ai/v1/chat/completions` with `response_format: {"type": "json_object"}`
- **GPT-5.2 is the primary extraction provider**: All 6 steps use OpenAI GPT-5.2. Step 6 also uses Anthropic for cross-verification (blind ensemble). Provider is set in `src/extraction/orchestrator.py` and `config/pipeline_config.yaml`
- **Origin evaluation**: The benchmark evaluates origins only for fresh fruits & vegetables using word-boundary regex (`\b` + keyword + `[es]?\b`). This prevents false matches like "ail" (garlic) matching "ailes de poulet" (chicken wings). Non-produce products (meat, dairy, beer, yogourt, etc.) are excluded from origin accuracy metrics
- **Weekly pipeline**: Run via `docker compose -f config/docker-compose.yml run --rm pipeline python run_weekly_pipeline.py`. Use `--skip-notify` until SMTP credentials are configured. The pipeline service uses `profiles: [pipeline]` so it doesn't start with `docker compose up`
- **Pipeline cost tracking**: Each step reports estimated API cost. Total budget is $25/week (configurable in `config/pipeline_config.yaml`). Retries count against the budget
- **Incremental DB load**: `load_db.py` now uses `_load_metadata` table with SHA-256 file hashes. Only new/modified files are loaded. First run loads everything; subsequent runs only load deltas
- **Pipeline provider switch**: To change the VLM provider, update `extraction_provider` in `config/pipeline_config.yaml` AND the provider strings in `src/extraction/orchestrator.py`. Each step file (step1-6) has `if/elif/else` branches for anthropic/mistral/openai
- **Blueprint architecture**: `viz_service.py` is now a thin app factory. All API logic is in `src/api/routes.py`, normalization metrics in `src/api/normalization.py`, HTML routes in `src/frontend/routes.py`, shared utilities in `src/helpers.py`
- **Unit price sort**: When `sort=unit_price`, the `/api/deals` endpoint fetches ALL matching deals (no SQL LIMIT), enriches with `enrich_with_unit_prices()`, sorts by `unit_price ASC` in Python, then slices for pagination. Products without unit price get `float('inf')` sort key
- **Origin filter**: `/api/deals?origin=local|imported|has_origin|<country>` — `local` matches Canada/Québec via ILIKE, `imported` excludes local, `has_origin` matches any non-null origin
- **Good deal indicator**: `/api/historique/product/<name>` compares current cheapest price to all-weeks average. Verdict thresholds: excellent (≥15% below), good (≥5%), average (±5%), bad (>5% above)
- **Promotion frequency**: `/api/calendrier/product/<name>` counts observations where `regular_price > price` as promotions. `promo_pct = round(promo_count / total_observations * 100)`
- **Normalization metrics cache**: `/api/normalization/metrics` uses a global dict with 5-min TTL. Clear by restarting the viz-service
- **Chatbot architecture**: `src/api/chat.py` registers as `chat_bp` blueprint at `/api/chat`. Uses OpenAI GPT-4.1-mini with function calling (10 tools). System prompt in `SYSTEM_PROMPT` variable. Tool definitions in `TOOLS` list. Each tool function (`_tool_*`) queries DB directly via `get_db_connection()`. Max 5 tool-call rounds per request
- **Chatbot name resolution**: All tools use shared `_resolve_product_name(cur, raw_name)` which normalizes (lowercase, hyphens→spaces, accents, singularization) then tries 4 strategies: exact match → ILIKE → multi-word AND with word dropout → individual words. `_tool_search` uses the same multi-word AND fallback
- **Chatbot cost control**: GPT-4.1-mini (~$0.40/M input, ~$1.60/M output), max_tokens 1024, 20-message history client-side, tool results truncated (max 10 deals, 15 search results). Cost ~$0.002-0.005 per conversation turn
- **Chatbot frontend actions**: `/api/chat` returns `{reply, actions[]}`. Frontend `executeChatActions()` handles `add_to_basket` (calls `addToBasketGlobal`) and `navigate` (sets `window.location.href`). Chat widget in `base.html` (FAB z-index 10000, panel z-index 10001)
- **Railway deployment**: Production at https://nutriprix-production.up.railway.app (and www.nutriprix.ca). Project ID `695651b0-ccc3-4a9f-9590-220dc35f49ba`, service `nutriprix`. Deploy with `railway up --detach`. See `DEPLOYMENT.md` for full guide
- **Dual DB loading**: `load_db.py` loads local + production when `PRODUCTION_DATABASE_URL` is set. Must `export $(grep PRODUCTION_DATABASE_URL .env | xargs)` before running since load_db.py doesn't load dotenv
- **Railway Dockerfile**: Root `Dockerfile` uses `requirements-web.txt` (slim, no torch). `${PORT:-5000}` for Railway port injection. Shell form CMD required for variable expansion
- **Custom domain**: `www.nutriprix.ca` CNAME → `pxutkt34.up.railway.app`. Railway free plan limits to 1 custom domain per service. Root domain requires A record or Cloudflare CNAME flattening (Squarespace doesn't support CNAME on `@`)
- **Home redirect**: `/` redirects to `/deals`. Dashboard at `/dashboard`. Sidebar link updated in `base.html`
- **Basket better-price indicator**: When `allPriceData[item.name]` has a cheaper retailer than the selected one, `renderItemRow` shows a clickable green line with savings. Uses the same `allPriceData` populated by `fetchBestPrice()`
- **Product name hierarchy in chatbot**: Tools return `name` (normalized_name for display) and `comparable_name` (for DB lookups/basket). System prompt instructs LLM to use `comparable_name` for `add_to_basket` and `name` for user-facing text
- **GPT-5.4 tested and rejected**: GPT-5.4 is worse on all accuracy metrics (Origins 78.4% vs 92.3%, Sale Prices 83.7% vs 97.0%) AND 34% more expensive than GPT-5.2. Do not upgrade
- **Prompt cache optimization tested and rejected**: Moving extraction prompts from `system` to `user` role to share image prefix across steps degrades accuracy (Metro -15.8pp, Provigo -22.2pp). OpenAI auto-caching already provides ~15% savings
- **Yogurt normalization**: 12+ yogurt brands in BRANDS_TO_KEEP, 20 de-generalization patterns. Same pattern as cereals, bread, juice — add brands to BRANDS_TO_KEEP and de-generalization rules for any new product category showing over-generic names
- **Mobile responsive**: All 10 pages have `@media (max-width: 768px)` styles. Sidebar collapses to bottom tab bar. Test any UI changes on mobile viewport
- **Changements page**: `/changements` shows week-over-week price changes. Uses unified unit comparison from `enrich_with_unit_prices()`
