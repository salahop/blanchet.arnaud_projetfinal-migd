# Crop-First OCR Extraction Methodology

Zero-cost extraction using Claude Code Max plan vision capabilities. Replaces GPT-5.2 API calls (~$0.21/page).

## Prerequisites

Generate images with `prepare_sections.py`:
```bash
python3 src/ocr_pipeline/prepare_sections.py data/flyers/{retailer}_{date}.pdf --page N
```
Produces: 4 layout sections (full-width, for context) + 24 crops (quarter-width 4x6 grid, primary extraction source).

## Extraction Protocol (Per Page)

### Pass 1 — Product Names + Locations (crops only)

Read all 24 crops systematically: r1c1→r1c4, r2c1→r2c4, ..., r6c1→r6c4.

For each crop, extract ONLY:
- Product names (exact text from flyer description)
- Which crop(s) the product appears in
- Note products that span multiple crops (overlap zones)

Goal: Build a **complete product checklist** before extracting attributes.

Row 1 is typically the header/banner — skip unless products are visible.

### Product Count Verification (sections)

Read the 4 layout sections (s01-s04) and count total products. Compare with Pass 1 crop count. If mismatch, identify which products were missed and re-read the relevant crops.

### Pass 2 — Attribute Extraction (crops + sections for gaps)

For each product from the checklist, extract from its crop(s):
- **Sale price** (large digits)
- **Price unit** (/lb, /100g, or null for fixed price)
- **Badge** (exact text: "45% DE RABAIS", "JUSQU'À 6,50$ DE RABAIS", etc.)
- **Regular price** (after "reg." text) — capture ranges: "reg. de 4,99 à 5,99"
- **Regular price source**: "printed" if clearly readable, "badge_math" if computed
- **Quantity** (weight/volume/count from description text)
- **Origin** — ONLY for fresh produce (fruits & vegetables). Read from flyer description text only. Do NOT read origins from product packaging imagery.

When a product's price falls in a **crop boundary gap** (visible in crop N bottom but price cut off, not visible in crop N+1 top), use the layout sections as supplementary source.

For **grouped products** (multiple products sharing one visual zone/encart):
- Each product gets its own entry
- They share the same sale price and badge
- If "reg. de X à Y" is a range, it covers ALL products in the group
- Individual reg prices may not be determinable → use badge_math or range max

### Overlap Verification

Products appearing in 2+ overlapping crops: compare all attributes across crops. Flag any inconsistencies for re-examination.

### Badge Math Validation

For every product, validate using badge discount:
- **Percentage badges** (e.g., "45% DE RABAIS"): `price / (1 - badge%) ≈ regular_price`
- **Dollar badges** (e.g., "5$ DE RABAIS"): `price + badge$ = regular_price`
- **"JUSQU'À" badges**: Validate against the MAX of the reg price range
- Tolerance: ±$0.10 for rounding

If badge math fails (>$0.50 discrepancy):
1. Re-read the specific crop(s) for that product
2. Check if the price or reg price was misread
3. If still mismatched, flag in JSON as `badge_math_mismatch`

### Write JSON

Output to `data/output_raw/{retailer}_{date}_pageN_cropfirst_2pass.json`

Each item:
```json
{
  "raw_text": "Product name from flyer",
  "price": 5.99,
  "price_unit": "/lb",
  "badge": "45% DE RABAIS",
  "regular_price": 10.99,
  "regular_price_source": "printed",
  "quantity_text": "454g",
  "origin": null,
  "badge_math_check": "5.99/0.55=10.89≈10.99 ✓"
}
```

### Cleanup

After extraction, free storage:
```bash
python3 src/ocr_pipeline/prepare_sections.py data/flyers/{retailer}_{date}.pdf --cleanup N
```

## Key Rules

1. **Origins**: ONLY for fresh fruits & vegetables. Not for meat, seafood, dairy, canned goods, dried goods, frozen products, or household items. Read from flyer description text only, never from product packaging photos.

2. **Crops are primary**: Quarter-width crops at 1.65x compression — all text readable. Sections are supplementary (6.6x compression — only for layout context and gap-filling).

3. **Never reference GPT-5.2 data** during extraction. The extraction must be fully independent.

4. **Badge text precision**: Distinguish "X% DE RABAIS" (exact) from "JUSQU'À X% DE RABAIS" (maximum). Distinguish "X$ DE RABAIS" from "JUSQU'À X$ DE RABAIS".

5. **"reg. de X à Y" ranges**: Adonis commonly uses range regular prices. Capture as the max value for the regular_price field. Note the range in the badge_math_check.

6. **Grouped zones** (e.g., Scotties/Sponge/Cashmere): Products share price and badge but may have different individual reg prices within the stated range. If individual values can't be determined, use `regular_price_source: "badge_math"`.

7. **Page-by-page workflow**: Generate → Extract → Cleanup → Next page. Keeps peak storage to ~58MB.

## Test Results (adonis_20260305 page 1)

| Metric | 2-Pass Crop-First | GPT-5.2 |
|--------|-------------------|---------|
| Product count | 29/29 (100%) | 29/29 |
| Sale prices | 29/29 (100%) | 29/29 |
| Regular prices | 27/29 (93.1%) | 29/29 |
| Origins (produce only) | 3/3 (100%) | 3/3 + 4 false positives |
| Badge math validated | 28/29 | N/A |
| Cost | $0.00 | ~$0.21/page |

Regular price misses: Sponge Towels and Cashmere in a grouped zone with Scotties — individual reg prices not distinguishable from the shared "reg. de 10,99 à 12,49" range.
