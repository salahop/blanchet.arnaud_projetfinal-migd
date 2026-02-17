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
3. **Visualization Service** (`src/viz_service.py`) - Flask web dashboard
4. **Benchmarking** (`benchmark_accuracy_gpt52.py`) - Accuracy comparison against ground truth
5. **MongoDB** - Data storage

### VLM Extraction Pipeline (6 Steps)

The main extraction pipeline uses OpenAI GPT-5.2 for high-accuracy product data extraction:

| Step | File | Purpose |
|------|------|---------|
| 1 | `src/extraction/step1_extract_names.py` | Extract ALL product names (100% recall) |
| 2 | `src/extraction/step2_extract_origins.py` | Extract country of origin for fresh produce |
| 3 | `src/extraction/step3_extract_quantities.py` | Extract quantities (lb, kg, unit, etc.) |
| 4 | `src/extraction/step4_extract_prices.py` | Extract sale prices |
| 5 | `src/extraction/step5_extract_regular_prices.py` | Extract regular/crossed-out prices (multi-temp + 2-pass validation) |
| 6 | `src/extraction/step6_validate.py` | Validation & correction step |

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
├── run_extraction.py              # CLI to run extraction pipeline
├── benchmark_accuracy_gpt52.py    # Accuracy benchmark script (fuzzy matching)
├── ACCURACY_REPORT_GPT52.md       # Latest benchmark results
├── JOURNAL.md                     # Full development journal
├── src/
│   ├── extraction/                # VLM extraction pipeline
│   │   ├── orchestrator.py        # Main extraction orchestrator (6 steps)
│   │   ├── step1_extract_names.py
│   │   ├── step2_extract_origins.py
│   │   ├── step3_extract_quantities.py
│   │   ├── step4_extract_prices.py
│   │   ├── step5_extract_regular_prices.py
│   │   └── step6_validate.py
│   ├── ocr_llm.py                 # VLM interface (OpenAI, Anthropic)
│   ├── download_flyers.py         # Flyer downloader
│   ├── viz_service.py             # Flask web dashboard
│   └── download_economic_indicators.py  # Economic data
├── data/
│   ├── flyers/                    # PDF flyers (e.g., adonis_20260205.pdf)
│   ├── output/                    # Extracted JSON files
│   └── benchmark/
│       ├── ground_truth/          # Manually verified GT files (*_gt.json)
│       └── Results/               # Extraction results for benchmark pages
└── CLAUDE.md                      # This file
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

## Running the Benchmark

```bash
python3 benchmark_accuracy_gpt52.py
# Outputs: ACCURACY_REPORT_GPT52.md + console summary
```

The benchmark compares 20260212 extraction results against manually verified ground truth files (6 retailers, 1 random page each). It uses fuzzy matching:
- **Names**: SequenceMatcher with 0.6 threshold, accent/ligature normalization (œ→oe)
- **Origins**: Set-based comparison (order-independent, "ou" ≡ ","), accent-stripped. Meat/dairy products with GT origin but null extraction are accepted
- **Quantities**: Normalized spaces, commas→dots, unit synonyms (unités=unité=un), x≡/≡- separators. GT "unité" matches any specific measurement. EXT with "ou" variants accepted when GT has none
- **Prices**: Tolerance of $0.02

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

## Accuracy Metrics

### GPT-5.2 Benchmark (20260212 flyers, 6 pages, 141 GT products)

| Attribute | Correct | Total | Accuracy |
|-----------|---------|-------|----------|
| Name Recall | 133 | 141 | **94.3%** |
| Name Precision | 133 | 154 | **86.4%** |
| Origins | 66 | 77 | **85.7%** |
| Quantities | 121 | 133 | **91.0%** |
| Sale Prices | 127 | 132 | **96.2%** |
| Regular Prices | 72 | 84 | **85.7%** |

### Comparison with Previous Benchmark (GPT-4o, 20260205)

| Attribute | GPT-4o | GPT-5.2 | Change |
|-----------|--------|---------|--------|
| Name Recall | 97.2% | 94.3% | -2.9pp |
| Name Precision | 90.9% | 86.4% | -4.5pp |
| Origins | 92.1% | 85.7% | -6.4pp |
| Quantities | 85.1% | 91.0% | **+5.9pp** |
| Sale Prices | 94.2% | 96.2% | **+2.0pp** |
| Regular Prices | 71.7% | 85.7% | **+14.0pp** |

Note: The GPT-4o benchmark was on fruit/vegetable pages only (simpler). The GPT-5.2 benchmark includes meat, dairy, beverages, and household products (harder pages with more variety).

### Accuracy by Retailer (GPT-5.2)

| Retailer | Name Recall | Origins | Quantities | Sale Prices | Reg Prices |
|----------|-------------|---------|------------|-------------|------------|
| Adonis | 100.0% | 87.1% | 90.3% | 96.8% | 96.8% |
| IGA | 95.5% | 100.0% | 85.7% | 95.2% | 92.9% |
| Maxi | 88.0% | 66.7% | 95.5% | 100.0% | N/A |
| Metro | 94.7% | 75.0% | 77.8% | 94.4% | 64.7% |
| Provigo | 90.5% | 83.3% | 100.0% | 100.0% | N/A |
| Super C | 95.7% | 85.0% | 95.5% | 90.9% | 81.8% |

### Key Strategies for Accuracy

1. **Section-based processing** - Images are split into overlapping sections to reduce confusion
2. **Multi-temperature majority vote** - Step 5 runs at 3 temperatures, majority filters random digit noise
3. **2-pass self-correction** - Step 5 verifies suspicious values with a second VLM call
4. **Blind cross-provider ensemble** - Step 6 uses Anthropic without showing extracted values (prevents anchoring bias)
5. **Image enhancement** - Contrast (1.5x) and sharpness (2x) for re-extraction in step 6
6. **Provider-specific compression** - 4.5MB limit for Anthropic calls, 19MB for OpenAI

## Development History

### 2026-02-16 - GPT-5.2 Migration + Benchmarking

- Migrated all extraction steps from GPT-4o to GPT-5.2
- Fixed download resolution issue in flyer downloader
- Created ground truth files for 6 pages of 20260212 flyers (manually verified)
- Built `benchmark_accuracy_gpt52.py` with fuzzy matching for fair comparison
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
- OpenAI GPT-5.2 for VLM extraction
- Anthropic Claude Sonnet for ensemble verification / fallback
- PIL/Pillow for image processing
- pdf2image for PDF conversion

## Notes for Future Sessions

- The `_section_bounds` field in products tracks which section of the page they came from (helps with re-extraction)
- Fresh produce keywords are defined in `src/extraction/step6_validate.py` for origin re-extraction
- The `_validation_completed` marker indicates all 6 steps have run
- Regular prices may legitimately be missing (some products/flyers don't show them)
- Anthropic API has a 5MB image limit — use provider-specific compression
- Never show extracted values to a verifying LLM (anchoring bias)
- Multi-temp sampling filters random digit confusion but not systematic VLM limitations
- See `JOURNAL.md` for the full chronological development narrative
- Benchmark ground truth files are in `data/benchmark/ground_truth/` — named `{retailer}_{date}_page{N}_gt.json`
