#!/usr/bin/env python3
"""Benchmark Mistral Large 3 using the exact same 5-step extraction pipeline as GPT-5.2.

Imports the real step1-step5 functions and calls them with provider="mistral".
Monkey-patches LLMOCRExtractor to use mistral-large-2512 instead of default pixtral-large-latest.
No changes to any existing files.
"""

import json
import os
import re
import sys
import time
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from dotenv import load_dotenv
from pdf2image import convert_from_path
from PIL import Image

load_dotenv()
Image.MAX_IMAGE_PIXELS = None

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# ─── Monkey-patch: override default Mistral model to mistral-large-2512 ───
import src.ocr_llm as _ocr_module

_original_init = _ocr_module.LLMOCRExtractor.__init__

def _patched_init(self, provider="openai", api_key=None, model=None):
    if provider == "mistral" and model is None:
        model = "mistral-large-2512"
    _original_init(self, provider=provider, api_key=api_key, model=model)

_ocr_module.LLMOCRExtractor.__init__ = _patched_init

# ─── Import the real step functions (after monkey-patch) ───
from src.extraction.step1_extract_names import extract_names
from src.extraction.step2_extract_origins import extract_origins
from src.extraction.step3_extract_quantities import extract_quantities
from src.extraction.step4_extract_prices import extract_prices
from src.extraction.step5_extract_regular_prices import extract_regular_prices

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GT_DIR = os.path.join(BASE, "data", "benchmark", "ground_truth")
FLYER_DIR = os.path.join(BASE, "data", "flyers")

PROVIDER = "mistral"

BENCHMARK_PAGES = [
    ("adonis", "20260212", 3),
    ("iga", "20260212", 5),
    ("maxi", "20260212", 4),
    ("metro", "20260212", 6),
    ("provigo", "20260212", 4),
    ("superc", "20260212", 3),
]

# Reference results
GPT52_RESULTS = {
    "name_recall": 94.3, "name_precision": 86.9,
    "origins": 92.3, "quantities": 91.7,
    "sale_prices": 97.0, "regular_prices": 95.2,
}
MISTRAL_SINGLE_RESULTS = {
    "name_recall": 57.4, "name_precision": 60.0,
    "origins": 53.8, "quantities": 44.4,
    "sale_prices": 86.4, "regular_prices": 2.3,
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
        for i, ext in enumerate(ext_products):
            if i in used_ext:
                continue
            score = name_similarity(gt["name"], ext.get("name", ""))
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
    val = val.strip().lower().replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    parts = re.split(r'\s*,\s*|\s+ou\s+', val)
    return set(p.strip() for p in parts if p.strip())


FRESH_FRUIT_VEG_KEYWORDS = [
    # Fruits
    'pomme', 'orange', 'banane', 'raisin', 'fraise', 'framboise', 'bleuet', 'cerise',
    'poire', 'pêche', 'nectarine', 'abricot', 'prune', 'mangue', 'ananas', 'melon',
    'cantaloup', 'pastèque', 'kiwi', 'citron', 'lime', 'limette', 'pamplemousse',
    'clémentine', 'mandarine', 'avocat', 'grenade', 'figue', 'datte', 'litchi',
    'papaye', 'goyave', 'mûre', 'groseille', 'tangelo',
    # Légumes
    'tomate', 'concombre', 'laitue', 'salade', 'épinard', 'chou', 'brocoli',
    'chou-fleur', 'carotte', 'céleri', 'poivron', 'piment', 'oignon', 'ail',
    'échalote', 'poireau', 'asperge', 'haricot', 'pois', 'maïs', 'pomme de terre',
    'patate', 'aubergine', 'courgette', 'courge', 'citrouille', 'radis', 'navet',
    'betterave', 'fenouil', 'artichaut', 'champignon', 'persil', 'coriandre',
    'basilic', 'menthe', 'aneth', 'thym', 'romarin', 'estragon', 'ciboulette',
    'gourgane', 'fève', 'herbe', 'panais',
]


def is_fresh_fruit_or_vegetable(product_name):
    name_lower = normalize_name(product_name)
    for kw in FRESH_FRUIT_VEG_KEYWORDS:
        kw_norm = strip_accents(kw.lower().replace("œ", "oe"))
        if re.search(r'\b' + re.escape(kw_norm) + r'[es]?\b', name_lower):
            return True
    return False


def compare_origin(gt_val, ext_val, product_name=""):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    return normalize_origin_set(gt_val) == normalize_origin_set(ext_val)


def normalize_quantity(val):
    val = val.strip().lower().replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    val = val.replace(",", ".").replace(" ", "")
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


# ─── 5-Step extraction ───


def run_5step_extraction(pdf_path: str, page_num: int, retailer: str, date: str) -> list:
    """Run the exact same 5-step pipeline as GPT-5.2, but with provider='mistral'."""

    # Convert PDF page to image (300 DPI, same as GPT pipeline)
    print(f"    Converting page {page_num} to image...")
    images = convert_from_path(pdf_path, dpi=300, fmt="jpeg", first_page=page_num, last_page=page_num)
    if not images:
        print(f"    ❌ Could not convert page")
        return []

    image = images[0]
    data = {
        "retailer": retailer,
        "date": date,
        "page": page_num,
        "products": [],
    }

    steps = [
        ("Step 1: NAMES", extract_names),
        ("Step 2: ORIGINS", extract_origins),
        ("Step 3: QUANTITIES", extract_quantities),
        ("Step 4: SALE PRICES", extract_prices),
        ("Step 5: REGULAR PRICES", extract_regular_prices),
    ]

    for step_name, step_fn in steps:
        print(f"    {step_name}...")
        try:
            data = step_fn(image, data, debug=False, provider=PROVIDER)
            n_products = len(data.get("products", []))
            print(f"      → {n_products} products")
        except Exception as e:
            print(f"      ❌ Error in {step_name}: {e}")
            import traceback
            traceback.print_exc()
            break

    return data.get("products", [])


# ─── Benchmark runner ───


def pct(num, den):
    if den == 0:
        return "N/A"
    return f"{num/den*100:.1f}%"


def run_benchmark():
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

        print(f"\n{'='*60}")
        print(f"  {page_label}")
        print(f"{'='*60}")

        if not os.path.exists(pdf_path) or not os.path.exists(gt_path):
            print(f"    ❌ Missing file")
            continue

        with open(gt_path) as f:
            gt_products = json.load(f)["products"]

        # Cache extraction results to avoid re-running expensive API calls
        cache_dir = os.path.join(BASE, "data", "benchmark", "mistral_5step_cache")
        os.makedirs(cache_dir, exist_ok=True)
        cache_path = os.path.join(cache_dir, f"{page_label}.json")

        if os.path.exists(cache_path) and "--force" not in sys.argv:
            print(f"    Using cached results from {cache_path}")
            with open(cache_path) as f:
                ext_products = json.load(f)
        else:
            ext_products = run_5step_extraction(pdf_path, page_num, retailer, date)
            with open(cache_path, "w") as f:
                json.dump(ext_products, f, ensure_ascii=False, indent=2)
            print(f"    Cached results to {cache_path}")

        print(f"\n    GT: {len(gt_products)}, Extracted: {len(ext_products)}")

        matches, unmatched_ext = match_products(gt_products, ext_products)

        page_errors = []
        counts = {"name": 0, "origin": (0, 0), "qty": (0, 0), "price": (0, 0), "reg": (0, 0)}

        for gt, ext in matches:
            global_counts["names"]["gt_total"] += 1
            retailer_stats[retailer]["names"]["gt_total"] += 1

            if ext is not None:
                counts["name"] += 1
                global_counts["names"]["matched"] += 1
                retailer_stats[retailer]["names"]["matched"] += 1

                # Origin (only evaluated for fresh fruits & vegetables)
                gt_origin = gt.get("origin")
                ext_origin = ext.get("origin")
                if ext_origin == "" or ext_origin == "N/A":
                    ext_origin = None
                if gt_origin is not None and is_fresh_fruit_or_vegetable(gt["name"]):
                    global_counts["origin"]["total_with_gt"] += 1
                    retailer_stats[retailer]["origin"]["total_with_gt"] += 1
                    c_o, t_o = counts["origin"]
                    t_o += 1
                    if compare_origin(gt_origin, ext_origin, gt["name"]):
                        c_o += 1
                        global_counts["origin"]["correct"] += 1
                        retailer_stats[retailer]["origin"]["correct"] += 1
                    else:
                        page_errors.append(f"  Origin: '{gt['name']}' GT='{gt_origin}' EXT='{ext_origin}'")
                    counts["origin"] = (c_o, t_o)
                elif gt_origin is None and ext_origin is not None:
                    global_counts["origin"]["false_positive"] += 1

                # Quantity
                gt_qty = gt.get("quantity")
                ext_qty = ext.get("quantity")
                if ext_qty == "" or ext_qty == "N/A":
                    ext_qty = None
                if gt_qty is not None:
                    global_counts["quantity"]["total_matched"] += 1
                    retailer_stats[retailer]["quantity"]["total_matched"] += 1
                    c_q, t_q = counts["qty"]
                    t_q += 1
                    if compare_quantity(gt_qty, ext_qty or ""):
                        c_q += 1
                        global_counts["quantity"]["correct"] += 1
                        retailer_stats[retailer]["quantity"]["correct"] += 1
                    else:
                        page_errors.append(f"  Qty: '{gt['name']}' GT='{gt_qty}' EXT='{ext_qty}'")
                    counts["qty"] = (c_q, t_q)

                # Sale Price
                gt_price = gt.get("price")
                ext_price = ext.get("price")
                if gt_price is not None:
                    global_counts["price"]["total_with_gt"] += 1
                    retailer_stats[retailer]["price"]["total_with_gt"] += 1
                    c_p, t_p = counts["price"]
                    t_p += 1
                    if compare_price(gt_price, ext_price):
                        c_p += 1
                        global_counts["price"]["correct"] += 1
                        retailer_stats[retailer]["price"]["correct"] += 1
                    else:
                        page_errors.append(f"  Price: '{gt['name']}' GT={gt_price} EXT={ext_price}")
                    counts["price"] = (c_p, t_p)

                # Regular Price
                gt_reg = gt.get("regular_price")
                ext_reg = ext.get("regular_price")
                if gt_reg is not None:
                    global_counts["regular_price"]["total_with_gt"] += 1
                    retailer_stats[retailer]["regular_price"]["total_with_gt"] += 1
                    c_r, t_r = counts["reg"]
                    t_r += 1
                    if compare_price(gt_reg, ext_reg):
                        c_r += 1
                        global_counts["regular_price"]["correct"] += 1
                        retailer_stats[retailer]["regular_price"]["correct"] += 1
                    else:
                        page_errors.append(f"  Reg: '{gt['name']}' GT={gt_reg} EXT={ext_reg}")
                    counts["reg"] = (c_r, t_r)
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
            "name_matches": counts["name"],
            "origin": counts["origin"],
            "quantity": counts["qty"],
            "price": counts["price"],
            "regular_price": counts["reg"],
            "errors": page_errors,
        })

        # Print page summary
        print(f"    Names: {counts['name']}/{len(gt_products)} | "
              f"Origins: {counts['origin'][0]}/{counts['origin'][1]} | "
              f"Qty: {counts['qty'][0]}/{counts['qty'][1]} | "
              f"Price: {counts['price'][0]}/{counts['price'][1]} | "
              f"Reg: {counts['reg'][0]}/{counts['reg'][1]}")

    return global_counts, page_stats, retailer_stats


def get_metrics(gc):
    return {
        "name_recall": gc["names"]["matched"] / gc["names"]["gt_total"] * 100 if gc["names"]["gt_total"] > 0 else 0,
        "name_precision": gc["names"]["matched"] / gc["names"]["ext_total"] * 100 if gc["names"]["ext_total"] > 0 else 0,
        "origins": gc["origin"]["correct"] / gc["origin"]["total_with_gt"] * 100 if gc["origin"]["total_with_gt"] > 0 else 0,
        "quantities": gc["quantity"]["correct"] / gc["quantity"]["total_matched"] * 100 if gc["quantity"]["total_matched"] > 0 else 0,
        "sale_prices": gc["price"]["correct"] / gc["price"]["total_with_gt"] * 100 if gc["price"]["total_with_gt"] > 0 else 0,
        "regular_prices": gc["regular_price"]["correct"] / gc["regular_price"]["total_with_gt"] * 100 if gc["regular_price"]["total_with_gt"] > 0 else 0,
    }


def generate_report(gc, page_stats, retailer_stats):
    lines = []
    m = get_metrics(gc)

    lines.append("# Mistral Large 3 — 5-Step Pipeline Benchmark")
    lines.append("")
    lines.append(f"**Date**: {time.strftime('%Y-%m-%d')}")
    lines.append(f"**Model**: mistral-large-2512 (Mistral Large 3)")
    lines.append(f"**Approach**: Same 5-step pipeline as GPT-5.2 (step1-step5)")
    lines.append(f"**Provider**: mistral (via monkey-patched LLMOCRExtractor)")
    lines.append(f"**Pages**: 6 (20260212, same as GPT-5.2 benchmark)")
    lines.append(f"**Origins**: Evaluated only for fresh fruits & vegetables (not meat, dairy, beer, etc.)")
    lines.append("")

    # 3-way comparison
    lines.append("## 3-Way Comparison")
    lines.append("")
    lines.append("| Metric | GPT-5.2 (5-step) | Mistral L3 (single-shot) | Mistral L3 (5-step) |")
    lines.append("|--------|-----------------|------------------------|-------------------|")

    gpt = GPT52_RESULTS
    mss = MISTRAL_SINGLE_RESULTS

    def delta(new, old):
        d = new - old
        return f"+{d:.1f}pp" if d > 0 else f"{d:.1f}pp" if d < 0 else "0"

    for key, label in [
        ("name_recall", "Name Recall"), ("name_precision", "Name Precision"),
        ("origins", "Origins"), ("quantities", "Quantities"),
        ("sale_prices", "Sale Prices"), ("regular_prices", "Regular Prices"),
    ]:
        lines.append(f"| {label} | **{gpt[key]:.1f}%** | {mss[key]:.1f}% | {m[key]:.1f}% ({delta(m[key], mss[key])}) |")
    lines.append("")

    # Cost context
    lines.append("## Cost Comparison (projected for 692 pages)")
    lines.append("")
    lines.append("| Approach | Input $/1M | Output $/1M | Est. Total |")
    lines.append("|----------|-----------|------------|------------|")
    lines.append("| GPT-5.2 (6-step + multi-temp + validation) | $1.75 | $14.00 | ~$1,700 |")
    lines.append("| Mistral Large 3 (5-step, same prompts) | $0.50 | $1.50 | ~$50-100 |")
    lines.append("")

    # Per-retailer
    lines.append("## Accuracy by Retailer")
    lines.append("")
    lines.append("| Retailer | Page | Names | Origins | Quantities | Sale Prices | Reg Prices |")
    lines.append("|----------|------|-------|---------|------------|-------------|------------|")
    for p in page_stats:
        r = p["retailer"]
        rs = retailer_stats[r]
        lines.append(f"| {r.capitalize()} | {p['label']} | "
                     f"{pct(rs['names']['matched'], rs['names']['gt_total'])} | "
                     f"{pct(rs['origin']['correct'], rs['origin']['total_with_gt'])} | "
                     f"{pct(rs['quantity']['correct'], rs['quantity']['total_matched'])} | "
                     f"{pct(rs['price']['correct'], rs['price']['total_with_gt'])} | "
                     f"{pct(rs['regular_price']['correct'], rs['regular_price']['total_with_gt'])} |")
    lines.append("")

    # Errors
    lines.append("## Detailed Errors")
    lines.append("")
    for p in page_stats:
        lines.append(f"### {p['label']}")
        lines.append(f"GT: {p['gt_count']}, Ext: {p['ext_count']}, Matched: {p['name_matches']}")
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
    print("Mistral Large 3 — 5-Step Pipeline Benchmark")
    print("Model: mistral-large-2512")
    print("Using exact same step1-step5 functions as GPT-5.2")
    print("=" * 60)

    gc, page_stats, retailer_stats = run_benchmark()
    m = get_metrics(gc)

    report = generate_report(gc, page_stats, retailer_stats)
    output_path = os.path.join(BASE, "docs", "ACCURACY_REPORT_MISTRAL_5STEP.md")
    with open(output_path, "w") as f:
        f.write(report)

    print(f"\n{'='*60}")
    print(f"Report: {output_path}")
    print(f"{'='*60}")

    print("\n=== MISTRAL LARGE 3 — 5-STEP SUMMARY ===")
    print(f"Name Recall:     {m['name_recall']:.1f}%")
    print(f"Name Precision:  {m['name_precision']:.1f}%")
    print(f"Origins:         {m['origins']:.1f}%")
    print(f"Quantities:      {m['quantities']:.1f}%")
    print(f"Sale Prices:     {m['sale_prices']:.1f}%")
    print(f"Regular Prices:  {m['regular_prices']:.1f}%")

    print("\n=== vs GPT-5.2 (5-step) | vs Mistral Single-Shot ===")
    gpt = GPT52_RESULTS
    mss = MISTRAL_SINGLE_RESULTS
    for key, label in [
        ("name_recall", "Name Recall"), ("origins", "Origins"),
        ("quantities", "Quantities"), ("sale_prices", "Sale Prices"),
        ("regular_prices", "Regular Prices"),
    ]:
        diff_gpt = m[key] - gpt[key]
        diff_ss = m[key] - mss[key]
        print(f"{label:<20} {m[key]:>6.1f}%  (vs GPT: {diff_gpt:+.1f}pp | vs single: {diff_ss:+.1f}pp)")
