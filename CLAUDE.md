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

1. **Flyer Downloader** (`download_flyers.py`) - Downloads PDF flyers from retailer websites
2. **VLM Extraction Pipeline** (`src/extraction/orchestrator.py`) - 6-step extraction using Vision Language Models
3. **OCR Service** (`ocr_service.py`) - Legacy Tesseract OCR extraction
4. **Visualization Service** (`viz_service.py`) - Flask web dashboard
5. **MongoDB** - Data storage

### VLM Extraction Pipeline (6 Steps)

The main extraction pipeline uses OpenAI GPT-5.2 for high-accuracy product data extraction:

| Step | File | Purpose |
|------|------|---------|
| 1 | `src/extraction/step1_extract_names.py` | Extract ALL product names (100% recall) |
| 2 | `src/extraction/step2_extract_origins.py` | Extract country of origin for fresh produce |
| 3 | `src/extraction/step3_extract_quantities.py` | Extract quantities (lb, kg, unit, etc.) |
| 4 | `src/extraction/step4_extract_prices.py` | Extract sale prices |
| 5 | `src/extraction/step5_extract_regular_prices.py` | Extract regular/crossed-out prices (2-pass validation) |
| 6 | `src/extraction/step6_validate.py` | Validation & correction step |

### Step 6 Validation Tasks

The validation step performs 3 tasks:
1. **Duplicate Detection** - Finds products with similar names (>85% similarity), uses VLM to verify if truly duplicates, removes the one with fewer attributes
2. **Missing Origins Re-extraction** - For fresh produce (fruits, vegetables, meat, fish) without an origin, attempts a second extraction pass
3. **Missing Regular Prices Re-extraction** - If some products have regular prices but others don't, attempts to extract the missing ones

## Key Files

```
projetfinal-migd/
├── run_extraction.py           # CLI to run extraction pipeline
├── src/
│   ├── extraction/             # VLM extraction pipeline
│   │   ├── orchestrator.py     # Main extraction orchestrator (6 steps)
│   │   ├── step1_extract_names.py
│   │   ├── step2_extract_origins.py
│   │   ├── step3_extract_quantities.py
│   │   ├── step4_extract_prices.py
│   │   ├── step5_extract_regular_prices.py
│   │   └── step6_validate.py
│   ├── ocr_llm.py              # VLM interface (OpenAI, Anthropic)
│   ├── download_flyers.py      # Flyer downloader
│   ├── viz_service.py          # Flask web dashboard
│   └── download_economic_indicators.py  # Economic data
├── data/
│   ├── flyers/                 # PDF flyers (e.g., adonis_20260205.pdf)
│   └── output/                 # Extracted JSON files
└── CLAUDE.md                   # This file
```

## Running the Extraction

```bash
# Single page
python3 run_extraction.py --pdf data/flyers/adonis_20260205.pdf --retailer adonis --date 20260205 --page 1

# Multiple pages
python3 run_extraction.py --pdf data/flyers/adonis_20260205.pdf --retailer adonis --date 20260205 --pages 1 2 3

# All pages
python3 run_extraction.py --pdf data/flyers/adonis_20260205.pdf --retailer adonis --date 20260205 --all

# Debug mode
python3 run_extraction.py --pdf data/flyers/adonis_20260205.pdf --retailer adonis --date 20260205 --page 1 --debug
```

## Output Format

Extracted data is saved to `data/output/{retailer}_{date}_page{N}.json`:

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
      "date": "20260205",
      "page": 3,
      "_section_bounds": { "top": 0, "bottom": 3666, ... }
    }
  ],
  "_validation_completed": true
}
```

## Development History

### 2026-02-03 - Step 6 Validation Added + Code Cleanup + Restructuring

**Step 6 Validation:**
- Created `step6_validate.py` with 3 validation tasks:
  1. Duplicate detection and removal
  2. Missing origins re-extraction for fresh produce
  3. Missing regular prices re-extraction
- Updated `src/orchestrator.py`:
  - Added step 6 to the pipeline
  - Updated `is_page_completed()` to check for `_validation_completed` marker
  - Updated `save_data()` to preserve validation marker
  - Updated resumption logic to handle step 6

**Results on Adonis 20260205 Page 3:**
- 31 products extracted
- 27/31 with origins (87%)
- 29/31 with regular prices (94%)
- 0 duplicates removed

**Code Cleanup - Deleted unused files:**
- `src/ocr_paddle.py` - Legacy PaddleOCR extraction (replaced by VLM)
- `src/product_dictionary.py` - Unused product dictionary
- `src/validation_service.py` - Old validation service
- `src/init_db.py` - Unused database initialization
- `src/test/orchestrator.py` - Old orchestrator (replaced by `src/orchestrator.py`)

**Project Restructuring (Phase 1):**
- Moved all 6 step files from `src/test/` to project root for cleaner structure
- Deleted `src/test/` folder
- Updated imports in `src/orchestrator.py` and all step files

**Project Restructuring (Phase 2):**
- Created `src/extraction/` subfolder for all extraction-related files
- Moved 6 step files and orchestrator.py to `src/extraction/`
- Updated all imports to use `src.extraction.` prefix
- Updated `run_extraction.py` to import from new location

### Previous Commits (from git log)

| Commit | Description |
|--------|-------------|
| `ba1f23e` | 5 step VLM with 2 pass validation for regular prices working close to 100% |
| `5c25b44` | 5 step approach with 80% accuracy |
| `ffa8bc1` | Step 1 works at 98.9% |
| `3e54d77` | Bug fix flyer downloader et extractor |
| `ef233e5` | ameliorations extraction 2 passes VLM |
| `8235f41` | Ajout flyers du 20260115 |
| `cd54118` | Ajout nouveaux indicateurs économiques |
| `fe3a315` | Ajout circulaires du 01082026 |

## Accuracy Metrics

### Current Performance (6-step pipeline)

- **Product Names**: ~99% recall
- **Origins**: ~87% for fresh produce (some packaged items correctly have no origin)
- **Quantities**: ~98%
- **Sale Prices**: ~99%
- **Regular Prices**: ~94% (when available on flyer)

### Key Strategies for Accuracy

1. **Section-based processing** - Images are split into overlapping sections to reduce confusion
2. **2-pass extraction** - Step 5 uses self-correction with a second VLM pass
3. **Ensemble verification** - Uses both OpenAI and Anthropic for suspicious values (>50% discount)
4. **Validation step** - Step 6 provides a final cleanup pass

## Environment

- Python 3.12
- OpenAI GPT-5.2 for VLM extraction
- Anthropic Claude Sonnet for ensemble verification
- PIL/Pillow for image processing
- pdf2image for PDF conversion

## Notes for Future Sessions

- The `_section_bounds` field in products tracks which section of the page they came from (helps with re-extraction)
- Fresh produce keywords are defined in `src/extraction/step6_validate.py` for origin re-extraction
- The `_validation_completed` marker indicates all 6 steps have run
- Regular prices may legitimately be missing (some products/flyers don't show them)
