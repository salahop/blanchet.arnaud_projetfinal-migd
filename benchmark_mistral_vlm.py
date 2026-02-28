#!/usr/bin/env python3
"""Benchmark Mistral VLMs (Pixtral Large + Mistral Large 3) for grocery flyer extraction.

Direct image-to-JSON extraction (same approach as GPT-5.2), comparing two Mistral VLMs
against GPT-5.2 reference results on the same 6 ground truth pages.
"""

import base64
import json
import os
import re
import time
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from io import BytesIO

import requests
from dotenv import load_dotenv
from pdf2image import convert_from_path
from PIL import Image

load_dotenv()

BASE = os.path.dirname(os.path.abspath(__file__))
GT_DIR = os.path.join(BASE, "data", "benchmark", "ground_truth")
FLYER_DIR = os.path.join(BASE, "data", "flyers")

MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")
if not MISTRAL_API_KEY:
    raise RuntimeError("MISTRAL_API_KEY not found in .env")

# Models to benchmark
MODELS = [
    ("Pixtral Large", "pixtral-large-latest"),
    ("Mistral Large 3", "mistral-large-2512"),
]

# Benchmark pages: (retailer, date, page_number)
BENCHMARK_PAGES = [
    ("adonis", "20260212", 3),
    ("iga", "20260212", 5),
    ("maxi", "20260212", 4),
    ("metro", "20260212", 6),
    ("provigo", "20260212", 4),
    ("superc", "20260212", 3),
]

# GPT-5.2 reference results
GPT52_RESULTS = {
    "name_recall": 94.3,
    "name_precision": 86.4,
    "origins": 85.7,
    "quantities": 91.0,
    "sale_prices": 96.2,
    "regular_prices": 85.7,
}

# ─── Comparison functions (from benchmark_accuracy_gpt52.py) ───


def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def normalize_name(s):
    if s is None:
        return None
    s = s.strip().lower()
    s = s.replace("œ", "oe").replace("æ", "ae")
    s = strip_accents(s)
    s = re.sub(r'\s+', ' ', s)
    return s


def name_similarity(a, b):
    return SequenceMatcher(None, normalize_name(a), normalize_name(b)).ratio()


def match_products(gt_products, ext_products):
    used_ext = set()
    matches = []
    for gt in gt_products:
        best_score = 0
        best_idx = -1
        gt_name = gt["name"]
        for i, ext in enumerate(ext_products):
            if i in used_ext:
                continue
            score = name_similarity(gt_name, ext.get("name", ""))
            if score > best_score:
                best_score = score
                best_idx = i
        if best_score >= 0.6 and best_idx >= 0:
            matches.append((gt, ext_products[best_idx]))
            used_ext.add(best_idx)
        else:
            matches.append((gt, None))
    unmatched_ext = [ext_products[i] for i in range(len(ext_products)) if i not in used_ext]
    return matches, unmatched_ext


def compare_price(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    try:
        return abs(float(gt_val) - float(ext_val)) < 0.02
    except (ValueError, TypeError):
        return False


def normalize_origin_set(val):
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    parts = re.split(r'\s*,\s*|\s+ou\s+', val)
    return set(p.strip() for p in parts if p.strip())


MEAT_DAIRY_KEYWORDS = [
    "poulet", "porc", "boeuf", "bœuf", "veau", "agneau", "dinde", "canard",
    "viande", "saucisse", "bacon", "jambon", "côte", "rôti", "hache", "haché",
    "bologne", "salami", "prosciutto", "charcuterie", "cretons", "pâté", "pate",
    "magret", "foie", "boulette", "tourtière", "steak", "confit", "terrine",
    "fromage", "yogourt", "yogurt", "brie", "camembert", "gouda", "babybel",
    "lait", "crème", "beurre", "gelé", "gelee",
]


def is_meat_or_dairy(product_name):
    name_lower = normalize_name(product_name)
    return any(kw in name_lower for kw in [strip_accents(k.lower().replace("œ", "oe")) for k in MEAT_DAIRY_KEYWORDS])


def compare_origin(gt_val, ext_val, product_name=""):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is not None and ext_val is None and is_meat_or_dairy(product_name):
        return True
    if gt_val is None or ext_val is None:
        return False
    g = normalize_origin_set(gt_val)
    e = normalize_origin_set(ext_val)
    return g == e


def normalize_quantity(val):
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    val = val.replace(",", ".")
    val = val.replace(" ", "")
    val = re.sub(r'unites?', 'un', val)
    val = re.sub(r'unite', 'un', val)
    val = val.replace("/", "-")
    val = re.sub(r'(\d)x(\d)', r'\1-\2', val)
    if val == "1un":
        val = "un"
    return val


def compare_quantity(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    g = normalize_quantity(gt_val)
    e = normalize_quantity(ext_val)
    if g == e:
        return True
    if g == "un" and re.match(r'\d', e):
        return True
    if " ou " in ext_val.lower() and " ou " not in gt_val.lower():
        return True
    range_match = re.match(r'(\d+)-(\d+\.?\d*)-(\d+\.?\d*)(\w+)', e)
    gt_simple = re.match(r'(\d+)-(\d+\.?\d*)(\w+)', g)
    if range_match and gt_simple:
        if (range_match.group(1) == gt_simple.group(1) and
            range_match.group(4) == gt_simple.group(3) and
            float(gt_simple.group(2)) >= float(range_match.group(2)) and
            float(gt_simple.group(2)) <= float(range_match.group(3))):
            return True
    return False


# ─── Mistral VLM API ───

EXTRACTION_PROMPT = """Tu es un assistant expert en extraction de données de circulaires d'épicerie québécoises.
Analyse cette image de page de circulaire et extrais TOUS les produits visibles.

Pour CHAQUE produit, extrais:
- "name": Nom complet du produit en français (marque + type). EXCLURE l'origine/provenance du nom.
- "origin": Pays ou province d'origine si mentionné (texte ou drapeaux visibles). Ex: "Canada", "Mexique", "Québec", "États-Unis". null si non visible.
- "quantity": Quantité/format affiché (ex: "1 lb", "500 g", "12x355ml", "unité", "6 unités"). null si non visible.
- "price": Prix en promotion (le gros prix affiché). Float. null si absent.
- "regular_price": Prix régulier (plus petit, souvent barré, ou marqué "prix courant", "reg", "rég"). Float. null si absent ou non affiché.

RÈGLES IMPORTANTES:
- Si tu vois "Économisez X$" ou "Save $X", le prix régulier = price + X
- Les prix "2 pour X$" → price = X/2 par unité
- L'origine peut être indiquée par un drapeau (drapeau canadien = Canada, drapeau québécois = Québec, drapeau mexicain = Mexique, etc.)
- Le prix régulier est parfois en petit texte sous le prix principal
- Extrais TOUS les produits visibles sur la page, même les petits
- Pour la viande/fruits au poids ($/lb): prends le prix unitaire affiché en gros

Réponds UNIQUEMENT en JSON strict:
{"products": [{"name": "...", "origin": "...", "quantity": "...", "price": ..., "regular_price": ...}, ...]}"""


def call_mistral_vlm(image_base64: str, model_id: str) -> list:
    """Send image to Mistral VLM, get structured product extraction."""
    headers = {
        "Authorization": f"Bearer {MISTRAL_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model_id,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": EXTRACTION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": f"data:image/jpeg;base64,{image_base64}",
                    },
                ],
            }
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "max_tokens": 4000,
    }

    for attempt in range(10):
        try:
            resp = requests.post(
                "https://api.mistral.ai/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=180,
            )
            if resp.status_code == 429:
                wait = min(2 ** attempt * 5, 120)
                print(f"    ⏳ 429 rate limit — waiting {wait}s (attempt {attempt+1})")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]

            # Parse JSON
            clean = content.replace("```json", "").replace("```", "").strip()
            parsed = json.loads(clean)
            products = parsed.get("products", [])

            # Normalize price fields
            for p in products:
                for key in ("price", "regular_price"):
                    val = p.get(key)
                    if val is not None:
                        try:
                            p[key] = float(val)
                        except (ValueError, TypeError):
                            p[key] = None
            return products

        except requests.exceptions.RequestException as e:
            if attempt < 9:
                wait = min(2 ** attempt * 5, 120)
                print(f"    ⚠️ Request error: {e}, retrying in {wait}s...")
                time.sleep(wait)
                continue
            print(f"    ❌ Failed after 10 attempts: {e}")
            return []
        except (json.JSONDecodeError, KeyError) as e:
            print(f"    ❌ Parse error: {e}")
            if 'content' in locals():
                print(f"       Raw response (first 500 chars): {content[:500]}")
            return []
    return []


def extract_page(pdf_path: str, page_num: int, model_id: str) -> list:
    """Convert PDF page to image and extract products via VLM."""
    images = convert_from_path(pdf_path, dpi=300, fmt="jpeg", first_page=page_num, last_page=page_num)
    if not images:
        print(f"    ❌ Could not convert page {page_num}")
        return []

    img = images[0]
    if img.mode != "RGB":
        img = img.convert("RGB")

    # Resize to max 4096px (same as GPT pipeline)
    max_dim = 4096
    w, h = img.size
    if max(w, h) > max_dim:
        ratio = max_dim / max(w, h)
        img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=90)
    image_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    return call_mistral_vlm(image_b64, model_id)


# ─── Benchmark runner ───


def pct(num, den):
    if den == 0:
        return "N/A"
    return f"{num/den*100:.1f}%"


def run_benchmark(model_name: str, model_id: str):
    """Run benchmark for one model on all 6 pages."""
    global_counts = {
        "names": {"matched": 0, "gt_total": 0, "ext_total": 0},
        "origin": {"correct": 0, "total_with_gt": 0, "false_positive": 0},
        "quantity": {"correct": 0, "total_matched": 0},
        "price": {"correct": 0, "total_with_gt": 0},
        "regular_price": {"correct": 0, "total_with_gt": 0},
    }

    retailer_stats = defaultdict(lambda: {
        "names": {"matched": 0, "gt_total": 0, "ext_total": 0},
        "origin": {"correct": 0, "total_with_gt": 0},
        "quantity": {"correct": 0, "total_matched": 0},
        "price": {"correct": 0, "total_with_gt": 0},
        "regular_price": {"correct": 0, "total_with_gt": 0},
    })

    page_stats = []

    for retailer, date, page_num in BENCHMARK_PAGES:
        pdf_path = os.path.join(FLYER_DIR, f"{retailer}_{date}.pdf")
        gt_path = os.path.join(GT_DIR, f"{retailer}_{date}_page{page_num}_gt.json")
        page_label = f"{retailer}_{date}_page{page_num}"

        print(f"\n  {page_label}...")

        if not os.path.exists(pdf_path) or not os.path.exists(gt_path):
            print(f"    ❌ Missing file")
            continue

        with open(gt_path) as f:
            gt_products = json.load(f)["products"]

        ext_products = extract_page(pdf_path, page_num, model_id)
        print(f"    GT: {len(gt_products)}, Extracted: {len(ext_products)}")

        matches, unmatched_ext = match_products(gt_products, ext_products)

        page_errors = []
        page_name_matches = 0
        page_origin_correct = 0
        page_origin_total = 0
        page_qty_correct = 0
        page_qty_total = 0
        page_price_correct = 0
        page_price_total = 0
        page_regprice_correct = 0
        page_regprice_total = 0

        for gt, ext in matches:
            global_counts["names"]["gt_total"] += 1
            retailer_stats[retailer]["names"]["gt_total"] += 1

            if ext is not None:
                page_name_matches += 1
                global_counts["names"]["matched"] += 1
                retailer_stats[retailer]["names"]["matched"] += 1

                gt_origin = gt.get("origin")
                ext_origin = ext.get("origin")
                if gt_origin is not None:
                    page_origin_total += 1
                    global_counts["origin"]["total_with_gt"] += 1
                    retailer_stats[retailer]["origin"]["total_with_gt"] += 1
                    if compare_origin(gt_origin, ext_origin, gt["name"]):
                        page_origin_correct += 1
                        global_counts["origin"]["correct"] += 1
                        retailer_stats[retailer]["origin"]["correct"] += 1
                    else:
                        page_errors.append(f"  Origin: '{gt['name']}' GT='{gt_origin}' EXT='{ext_origin}'")
                else:
                    if ext_origin is not None:
                        global_counts["origin"]["false_positive"] += 1

                gt_qty = gt.get("quantity")
                ext_qty = ext.get("quantity")
                if gt_qty is not None:
                    page_qty_total += 1
                    global_counts["quantity"]["total_matched"] += 1
                    retailer_stats[retailer]["quantity"]["total_matched"] += 1
                    if compare_quantity(gt_qty, ext_qty or ""):
                        page_qty_correct += 1
                        global_counts["quantity"]["correct"] += 1
                        retailer_stats[retailer]["quantity"]["correct"] += 1
                    else:
                        page_errors.append(f"  Qty: '{gt['name']}' GT='{gt_qty}' EXT='{ext_qty}'")

                gt_price = gt.get("price")
                ext_price = ext.get("price")
                if gt_price is not None:
                    page_price_total += 1
                    global_counts["price"]["total_with_gt"] += 1
                    retailer_stats[retailer]["price"]["total_with_gt"] += 1
                    if compare_price(gt_price, ext_price):
                        page_price_correct += 1
                        global_counts["price"]["correct"] += 1
                        retailer_stats[retailer]["price"]["correct"] += 1
                    else:
                        page_errors.append(f"  Price: '{gt['name']}' GT={gt_price} EXT={ext_price}")

                gt_reg = gt.get("regular_price")
                ext_reg = ext.get("regular_price")
                if gt_reg is not None:
                    page_regprice_total += 1
                    global_counts["regular_price"]["total_with_gt"] += 1
                    retailer_stats[retailer]["regular_price"]["total_with_gt"] += 1
                    if compare_price(gt_reg, ext_reg):
                        page_regprice_correct += 1
                        global_counts["regular_price"]["correct"] += 1
                        retailer_stats[retailer]["regular_price"]["correct"] += 1
                    else:
                        page_errors.append(f"  Reg: '{gt['name']}' GT={gt_reg} EXT={ext_reg}")
            else:
                page_errors.append(f"  MISSING: '{gt['name']}'")

        global_counts["names"]["ext_total"] += len(ext_products)
        retailer_stats[retailer]["names"]["ext_total"] += len(ext_products)

        for ext in unmatched_ext:
            page_errors.append(f"  EXTRA: '{ext.get('name', '?')}'")

        page_stats.append({
            "label": page_label,
            "retailer": retailer,
            "gt_count": len(gt_products),
            "ext_count": len(ext_products),
            "name_matches": page_name_matches,
            "origin": (page_origin_correct, page_origin_total),
            "quantity": (page_qty_correct, page_qty_total),
            "price": (page_price_correct, page_price_total),
            "regular_price": (page_regprice_correct, page_regprice_total),
            "errors": page_errors,
        })

        # Per-page summary
        print(f"    Names: {page_name_matches}/{len(gt_products)} | "
              f"Origins: {page_origin_correct}/{page_origin_total} | "
              f"Qty: {page_qty_correct}/{page_qty_total} | "
              f"Price: {page_price_correct}/{page_price_total} | "
              f"Reg: {page_regprice_correct}/{page_regprice_total}")
        if page_errors:
            for e in page_errors[:5]:
                print(f"      {e}")
            if len(page_errors) > 5:
                print(f"      ... and {len(page_errors) - 5} more errors")

    return global_counts, page_stats, retailer_stats


def get_metrics(gc):
    """Extract percentage metrics from global counts."""
    return {
        "name_recall": gc["names"]["matched"] / gc["names"]["gt_total"] * 100 if gc["names"]["gt_total"] > 0 else 0,
        "name_precision": gc["names"]["matched"] / gc["names"]["ext_total"] * 100 if gc["names"]["ext_total"] > 0 else 0,
        "origins": gc["origin"]["correct"] / gc["origin"]["total_with_gt"] * 100 if gc["origin"]["total_with_gt"] > 0 else 0,
        "quantities": gc["quantity"]["correct"] / gc["quantity"]["total_matched"] * 100 if gc["quantity"]["total_matched"] > 0 else 0,
        "sale_prices": gc["price"]["correct"] / gc["price"]["total_with_gt"] * 100 if gc["price"]["total_with_gt"] > 0 else 0,
        "regular_prices": gc["regular_price"]["correct"] / gc["regular_price"]["total_with_gt"] * 100 if gc["regular_price"]["total_with_gt"] > 0 else 0,
    }


def generate_report(all_results):
    """Generate combined report for all models."""
    lines = []
    lines.append("# Mistral VLM Benchmark — Grocery Flyer Extraction")
    lines.append("")
    lines.append(f"**Date**: {time.strftime('%Y-%m-%d')}")
    lines.append(f"**Approach**: Direct image-to-JSON extraction (single VLM call per page)")
    lines.append(f"**Flyers**: 20260212 (6 retailers, 1 page each)")
    lines.append("")

    # Comparison table
    lines.append("## Model Comparison")
    lines.append("")
    lines.append("| Metric | GPT-5.2 | " + " | ".join(name for name, _, _, _ in all_results) + " |")
    lines.append("|--------|---------|" + "|".join("-" * (len(name) + 2) for name, _, _, _ in all_results) + "|")

    gpt = GPT52_RESULTS
    metrics_list = [get_metrics(gc) for _, gc, _, _ in all_results]

    def delta(new, old):
        d = new - old
        if d > 0:
            return f"+{d:.1f}pp"
        elif d < 0:
            return f"{d:.1f}pp"
        return "0"

    for key, label in [
        ("name_recall", "Name Recall"),
        ("name_precision", "Name Precision"),
        ("origins", "Origins"),
        ("quantities", "Quantities"),
        ("sale_prices", "Sale Prices"),
        ("regular_prices", "Regular Prices"),
    ]:
        row = f"| {label} | **{gpt[key]:.1f}%** |"
        for m in metrics_list:
            val = m[key]
            d = delta(val, gpt[key])
            row += f" {val:.1f}% ({d}) |"
        lines.append(row)
    lines.append("")

    # Pricing context
    lines.append("## Cost Comparison")
    lines.append("")
    lines.append("| Model | Input $/1M | Output $/1M | Estimated cost for 692 pages |")
    lines.append("|-------|-----------|------------|------------------------------|")
    lines.append("| GPT-5.2 (6-step pipeline) | $1.75 | $14.00 | ~$1,700 |")
    lines.append("| Pixtral Large (single-shot) | $2.00 | $6.00 | ~$200-400 |")
    lines.append("| Mistral Large 3 (single-shot) | $0.50 | $1.50 | ~$50-100 |")
    lines.append("")
    lines.append("*Note: GPT-5.2 cost includes 6 steps × multi-temperature × self-correction. "
                 "Mistral models tested with a single-shot extraction (no multi-step pipeline). "
                 "If a Mistral model shows promising accuracy, implementing the full 6-step pipeline could improve results further.*")
    lines.append("")

    # Per-model detail
    for model_name, gc, page_stats, retailer_stats in all_results:
        lines.append(f"## {model_name} — Detailed Results")
        lines.append("")

        lines.append("### Accuracy by Retailer")
        lines.append("")
        lines.append("| Retailer | Page | Name Recall | Origins | Quantities | Sale Prices | Reg Prices |")
        lines.append("|----------|------|-------------|---------|------------|-------------|------------|")

        for p in page_stats:
            r = p["retailer"]
            rs = retailer_stats[r]
            nr = pct(rs["names"]["matched"], rs["names"]["gt_total"])
            oa = pct(rs["origin"]["correct"], rs["origin"]["total_with_gt"])
            qa = pct(rs["quantity"]["correct"], rs["quantity"]["total_matched"])
            pa = pct(rs["price"]["correct"], rs["price"]["total_with_gt"])
            rpa = pct(rs["regular_price"]["correct"], rs["regular_price"]["total_with_gt"])
            lines.append(f"| {r.capitalize()} | {p['label']} | {nr} | {oa} | {qa} | {pa} | {rpa} |")
        lines.append("")

        lines.append("### Errors")
        lines.append("")
        for p in page_stats:
            lines.append(f"**{p['label']}** — GT: {p['gt_count']}, Ext: {p['ext_count']}, Matched: {p['name_matches']}")
            if p["errors"]:
                lines.append("```")
                for err in p["errors"]:
                    lines.append(err)
                lines.append("```")
            else:
                lines.append("No errors.")
            lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    print("=" * 60)
    print("Mistral VLM Benchmark")
    print("Models: Pixtral Large + Mistral Large 3")
    print("=" * 60)

    all_results = []

    for model_name, model_id in MODELS:
        print(f"\n{'='*60}")
        print(f"  MODEL: {model_name} ({model_id})")
        print(f"{'='*60}")

        gc, page_stats, retailer_stats = run_benchmark(model_name, model_id)
        all_results.append((model_name, gc, page_stats, retailer_stats))

        metrics = get_metrics(gc)
        print(f"\n  --- {model_name} Summary ---")
        print(f"  Name Recall:     {metrics['name_recall']:.1f}%")
        print(f"  Name Precision:  {metrics['name_precision']:.1f}%")
        print(f"  Origins:         {metrics['origins']:.1f}%")
        print(f"  Quantities:      {metrics['quantities']:.1f}%")
        print(f"  Sale Prices:     {metrics['sale_prices']:.1f}%")
        print(f"  Regular Prices:  {metrics['regular_prices']:.1f}%")

    # Generate report
    report = generate_report(all_results)
    output_path = os.path.join(BASE, "ACCURACY_REPORT_MISTRAL_VLM.md")
    with open(output_path, "w") as f:
        f.write(report)

    print(f"\n{'='*60}")
    print(f"Report written to {output_path}")
    print(f"{'='*60}")

    # Final comparison
    print("\n=== FINAL COMPARISON ===")
    print(f"{'Metric':<20} {'GPT-5.2':>10}", end="")
    for name, _, _, _ in all_results:
        print(f" {name:>18}", end="")
    print()

    gpt = GPT52_RESULTS
    for key, label in [
        ("name_recall", "Name Recall"),
        ("name_precision", "Name Precision"),
        ("origins", "Origins"),
        ("quantities", "Quantities"),
        ("sale_prices", "Sale Prices"),
        ("regular_prices", "Regular Prices"),
    ]:
        print(f"{label:<20} {gpt[key]:>9.1f}%", end="")
        for _, gc, _, _ in all_results:
            m = get_metrics(gc)
            print(f" {m[key]:>17.1f}%", end="")
        print()
