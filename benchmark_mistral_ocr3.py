#!/usr/bin/env python3
"""Benchmark Mistral OCR 3 + Mistral Small for grocery flyer extraction.

2-step approach:
  Step 1: mistral-ocr-latest — image → markdown text ($2/1000 pages)
  Step 2: mistral-small-latest — markdown → structured product JSON

Compares against the same ground truth used for GPT-5.2 benchmark.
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

# Benchmark pages: (retailer, date, page_number)
BENCHMARK_PAGES = [
    ("adonis", "20260212", 3),
    ("iga", "20260212", 5),
    ("maxi", "20260212", 4),
    ("metro", "20260212", 6),
    ("provigo", "20260212", 4),
    ("superc", "20260212", 3),
]

# GPT-5.2 reference results (from ACCURACY_REPORT_GPT52.md)
GPT52_RESULTS = {
    "name_recall": 94.3,
    "name_precision": 86.4,
    "origins": 85.7,
    "quantities": 91.0,
    "sale_prices": 96.2,
    "regular_prices": 85.7,
}

# ─── Comparison functions (from benchmark_accuracy_gpt52.py) ───


def normalize(s):
    if s is None:
        return None
    return s.strip().lower().replace("  ", " ")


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


# ─── Mistral API calls ───


def call_mistral_ocr(image_base64: str) -> str:
    """Step 1: Send image to mistral-ocr-latest, get markdown text."""
    headers = {
        "Authorization": f"Bearer {MISTRAL_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "mistral-ocr-latest",
        "document": {
            "type": "image_url",
            "image_url": f"data:image/jpeg;base64,{image_base64}",
        },
    }

    for attempt in range(5):
        try:
            resp = requests.post("https://api.mistral.ai/v1/ocr", headers=headers, json=payload, timeout=120)
            if resp.status_code == 429:
                wait = min(2 ** attempt * 5, 60)
                print(f"  ⏳ OCR 429 rate limit — waiting {wait}s (attempt {attempt+1})")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
            # Concatenate markdown from all pages
            markdown_parts = []
            for page in data.get("pages", []):
                md = page.get("markdown", "")
                if md:
                    markdown_parts.append(md)
            return "\n\n".join(markdown_parts)
        except requests.exceptions.RequestException as e:
            if attempt < 4:
                print(f"  ⚠️ OCR request error: {e}, retrying...")
                time.sleep(5)
                continue
            print(f"  ❌ OCR failed after 5 attempts: {e}")
            return ""
    return ""


def call_mistral_chat(markdown_text: str) -> list:
    """Step 2: Send OCR markdown to mistral-small-latest for structured extraction."""
    headers = {
        "Authorization": f"Bearer {MISTRAL_API_KEY}",
        "Content-Type": "application/json",
    }

    system_prompt = """Tu es un assistant expert en extraction de données de circulaires d'épicerie québécoises.

On te donne le texte OCR (en markdown) d'une page de circulaire. Extrais TOUS les produits avec leurs attributs.

Pour CHAQUE produit, extrais:
- "name": Nom complet du produit en français (marque + type). EXCLURE l'origine/provenance du nom.
- "origin": Pays/province d'origine si mentionné (ex: "Canada", "Mexique", "Québec"). null si non mentionné.
- "quantity": Quantité/format (ex: "1 lb", "500 g", "12x355ml", "unité"). null si non mentionné.
- "price": Prix en promotion (le prix principal affiché). Float. null si absent.
- "regular_price": Prix régulier (avant rabais, souvent plus petit ou barré, ou marqué "prix courant", "reg", "rég"). Float. null si absent ou non affiché.

RÈGLES IMPORTANTES:
- Si tu vois "Économisez X$" ou "Save $X", le prix régulier = price + X
- Les prix "2 pour X$" → price = X/2
- Certaines pages n'affichent PAS de prix régulier — mets null dans ce cas
- L'origine peut être indiquée par un drapeau ou une mention textuelle
- Extrais TOUS les produits, même ceux en petit

Réponds UNIQUEMENT en JSON:
{"products": [{"name": "...", "origin": "...", "quantity": "...", "price": ..., "regular_price": ...}, ...]}"""

    payload = {
        "model": "mistral-small-latest",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Voici le texte OCR de la page de circulaire:\n\n{markdown_text}"},
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "max_tokens": 4000,
    }

    for attempt in range(5):
        try:
            resp = requests.post("https://api.mistral.ai/v1/chat/completions", headers=headers, json=payload, timeout=120)
            if resp.status_code == 429:
                wait = min(2 ** attempt * 5, 60)
                print(f"  ⏳ Chat 429 rate limit — waiting {wait}s (attempt {attempt+1})")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            products = parsed.get("products", [])
            # Normalize price fields to float or None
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
            if attempt < 4:
                print(f"  ⚠️ Chat request error: {e}, retrying...")
                time.sleep(5)
                continue
            print(f"  ❌ Chat failed after 5 attempts: {e}")
            return []
        except (json.JSONDecodeError, KeyError) as e:
            print(f"  ❌ Chat response parse error: {e}")
            if 'data' in locals():
                print(f"     Raw: {data}")
            return []
    return []


def extract_page(pdf_path: str, page_num: int) -> tuple:
    """Convert a single PDF page to image, run OCR + chat structuring.

    Returns (markdown_text, products_list).
    """
    # Convert specific page (1-indexed) to image
    images = convert_from_path(pdf_path, dpi=300, fmt="jpeg", first_page=page_num, last_page=page_num)
    if not images:
        print(f"  ❌ Could not convert page {page_num} from {pdf_path}")
        return "", []

    img = images[0]
    if img.mode != "RGB":
        img = img.convert("RGB")

    # Encode to base64 JPEG
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=90)
    image_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    # Step 1: OCR
    print(f"  Step 1: OCR (mistral-ocr-latest)...")
    markdown = call_mistral_ocr(image_b64)

    if not markdown.strip():
        print(f"  ⚠️ OCR returned empty markdown")
        return "", []

    # Step 2: Structured extraction
    print(f"  Step 2: Structuring (mistral-small-latest)...")
    products = call_mistral_chat(markdown)

    return markdown, products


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
    all_markdowns = {}

    for retailer, date, page_num in BENCHMARK_PAGES:
        pdf_path = os.path.join(FLYER_DIR, f"{retailer}_{date}.pdf")
        gt_path = os.path.join(GT_DIR, f"{retailer}_{date}_page{page_num}_gt.json")

        page_label = f"{retailer}_{date}_page{page_num}"
        print(f"\n{'='*60}")
        print(f"Processing: {page_label}")
        print(f"{'='*60}")

        if not os.path.exists(pdf_path):
            print(f"  ❌ PDF not found: {pdf_path}")
            continue
        if not os.path.exists(gt_path):
            print(f"  ❌ GT not found: {gt_path}")
            continue

        with open(gt_path) as f:
            gt_data = json.load(f)
        gt_products = gt_data["products"]

        markdown, ext_products = extract_page(pdf_path, page_num)
        all_markdowns[page_label] = markdown

        print(f"  OCR markdown length: {len(markdown)} chars")
        print(f"  Extracted products: {len(ext_products)}")
        print(f"  Ground truth products: {len(gt_products)}")

        # Show first few lines of markdown for inspection
        md_preview = markdown[:500].replace('\n', '\n    ')
        print(f"  --- Markdown preview ---")
        print(f"    {md_preview}")
        print(f"  ---")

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

                # Origin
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

                # Quantity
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
                        page_errors.append(f"  Quantity: '{gt['name']}' GT='{gt_qty}' EXT='{ext_qty}'")

                # Sale Price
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

                # Regular Price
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
                        page_errors.append(f"  Reg price: '{gt['name']}' GT={gt_reg} EXT={ext_reg}")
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

        # Print page summary
        print(f"\n  Page results:")
        print(f"    Names matched: {page_name_matches}/{len(gt_products)}")
        print(f"    Origins:       {page_origin_correct}/{page_origin_total}")
        print(f"    Quantities:    {page_qty_correct}/{page_qty_total}")
        print(f"    Sale prices:   {page_price_correct}/{page_price_total}")
        print(f"    Reg prices:    {page_regprice_correct}/{page_regprice_total}")
        if page_errors:
            print(f"    Errors:")
            for e in page_errors:
                print(f"      {e}")

    return global_counts, page_stats, retailer_stats, all_markdowns


def generate_report(global_counts, page_stats, retailer_stats):
    lines = []
    gc = global_counts

    lines.append("# Mistral OCR 3 Extraction Accuracy Report")
    lines.append("")
    lines.append(f"**Date**: {time.strftime('%Y-%m-%d')}")
    lines.append(f"**OCR Model**: mistral-ocr-latest")
    lines.append(f"**Structuring Model**: mistral-small-latest")
    lines.append(f"**Approach**: 2-step (OCR → markdown → LLM structuring)")
    lines.append(f"**Flyers**: 20260212 (6 retailers, 1 page each)")
    lines.append(f"**Pages evaluated**: {len(page_stats)}")
    total_gt = sum(p['gt_count'] for p in page_stats)
    total_ext = sum(p['ext_count'] for p in page_stats)
    lines.append(f"**Total ground truth products**: {total_gt}")
    lines.append(f"**Total extracted products**: {total_ext}")
    lines.append("")

    # Calculate metrics
    name_recall = gc["names"]["matched"] / gc["names"]["gt_total"] * 100 if gc["names"]["gt_total"] > 0 else 0
    name_prec = gc["names"]["matched"] / gc["names"]["ext_total"] * 100 if gc["names"]["ext_total"] > 0 else 0
    origin_acc = gc["origin"]["correct"] / gc["origin"]["total_with_gt"] * 100 if gc["origin"]["total_with_gt"] > 0 else 0
    qty_acc = gc["quantity"]["correct"] / gc["quantity"]["total_matched"] * 100 if gc["quantity"]["total_matched"] > 0 else 0
    price_acc = gc["price"]["correct"] / gc["price"]["total_with_gt"] * 100 if gc["price"]["total_with_gt"] > 0 else 0
    reg_acc = gc["regular_price"]["correct"] / gc["regular_price"]["total_with_gt"] * 100 if gc["regular_price"]["total_with_gt"] > 0 else 0

    # Comparison table
    lines.append("## Comparison: Mistral OCR 3 vs GPT-5.2")
    lines.append("")
    lines.append("| Attribute | GPT-5.2 (VLM) | Mistral OCR 3 (OCR+LLM) | Difference |")
    lines.append("|-----------|---------------|-------------------------|------------|")

    def delta(new, old):
        d = new - old
        if d > 0:
            return f"+{d:.1f}pp"
        elif d < 0:
            return f"{d:.1f}pp"
        return "0"

    gpt = GPT52_RESULTS
    lines.append(f"| Name Recall | {gpt['name_recall']:.1f}% | {name_recall:.1f}% | {delta(name_recall, gpt['name_recall'])} |")
    lines.append(f"| Name Precision | {gpt['name_precision']:.1f}% | {name_prec:.1f}% | {delta(name_prec, gpt['name_precision'])} |")
    lines.append(f"| Origins | {gpt['origins']:.1f}% | {origin_acc:.1f}% | {delta(origin_acc, gpt['origins'])} |")
    lines.append(f"| Quantities | {gpt['quantities']:.1f}% | {qty_acc:.1f}% | {delta(qty_acc, gpt['quantities'])} |")
    lines.append(f"| Sale Prices | {gpt['sale_prices']:.1f}% | {price_acc:.1f}% | {delta(price_acc, gpt['sale_prices'])} |")
    lines.append(f"| Regular Prices | {gpt['regular_prices']:.1f}% | {reg_acc:.1f}% | {delta(reg_acc, gpt['regular_prices'])} |")
    lines.append("")

    # Overall accuracy
    lines.append("## Overall Accuracy (Mistral OCR 3)")
    lines.append("")
    lines.append("| Attribute | Correct | Total | Accuracy |")
    lines.append("|-----------|---------|-------|----------|")
    lines.append(f"| **Name Recall** | {gc['names']['matched']} | {gc['names']['gt_total']} | **{pct(gc['names']['matched'], gc['names']['gt_total'])}** |")
    lines.append(f"| **Name Precision** | {gc['names']['matched']} | {gc['names']['ext_total']} | **{pct(gc['names']['matched'], gc['names']['ext_total'])}** |")
    lines.append(f"| **Origins** | {gc['origin']['correct']} | {gc['origin']['total_with_gt']} | **{pct(gc['origin']['correct'], gc['origin']['total_with_gt'])}** |")
    lines.append(f"| **Quantities** | {gc['quantity']['correct']} | {gc['quantity']['total_matched']} | **{pct(gc['quantity']['correct'], gc['quantity']['total_matched'])}** |")
    lines.append(f"| **Sale Prices** | {gc['price']['correct']} | {gc['price']['total_with_gt']} | **{pct(gc['price']['correct'], gc['price']['total_with_gt'])}** |")
    lines.append(f"| **Regular Prices** | {gc['regular_price']['correct']} | {gc['regular_price']['total_with_gt']} | **{pct(gc['regular_price']['correct'], gc['regular_price']['total_with_gt'])}** |")
    lines.append("")
    lines.append(f"> Origin false positives: {gc['origin']['false_positive']}")
    lines.append("")

    # Per-retailer
    lines.append("## Accuracy by Retailer")
    lines.append("")
    lines.append("| Retailer | Page | Name Recall | Origins | Quantities | Sale Prices | Regular Prices |")
    lines.append("|----------|------|-------------|---------|------------|-------------|----------------|")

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

    # Detailed errors
    lines.append("## Detailed Errors by Page")
    lines.append("")
    for p in page_stats:
        lines.append(f"### {p['label']}")
        lines.append("")
        lines.append(f"GT: {p['gt_count']}, Extracted: {p['ext_count']}, Matched: {p['name_matches']}")
        lines.append("")
        if p["errors"]:
            lines.append("```")
            for err in p["errors"]:
                lines.append(err)
            lines.append("```")
        else:
            lines.append("No errors.")
        lines.append("")

    # Cost comparison
    lines.append("## Cost Comparison (projected for 692 pages)")
    lines.append("")
    lines.append("| Approach | Cost per page | Total (692 pages) |")
    lines.append("|----------|--------------|-------------------|")
    lines.append(f"| GPT-5.2 VLM (6-step, multi-temp) | ~$2.50 | ~$1,700 |")
    lines.append(f"| Mistral OCR 3 + Small (2-step) | ~$0.003 | ~$2.10 |")
    lines.append(f"| **Savings** | | **~800x cheaper** |")
    lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    print("=" * 60)
    print("Mistral OCR 3 Benchmark")
    print("Model: mistral-ocr-latest + mistral-small-latest")
    print("=" * 60)

    global_counts, page_stats, retailer_stats, markdowns = run_benchmark()
    report = generate_report(global_counts, page_stats, retailer_stats)

    output_path = os.path.join(BASE, "ACCURACY_REPORT_MISTRAL_OCR3.md")
    with open(output_path, "w") as f:
        f.write(report)

    # Save raw markdowns for inspection
    md_output = os.path.join(BASE, "data", "benchmark", "mistral_ocr3_markdowns.json")
    with open(md_output, "w") as f:
        json.dump(markdowns, f, indent=2, ensure_ascii=False)

    print(f"\n{'='*60}")
    print(f"Report written to {output_path}")
    print(f"Raw markdowns saved to {md_output}")
    print(f"{'='*60}")
    print()
    print("=== MISTRAL OCR 3 BENCHMARK SUMMARY ===")
    gc = global_counts
    print(f"Name Recall:     {pct(gc['names']['matched'], gc['names']['gt_total'])}")
    print(f"Name Precision:  {pct(gc['names']['matched'], gc['names']['ext_total'])}")
    print(f"Origins:         {pct(gc['origin']['correct'], gc['origin']['total_with_gt'])}")
    print(f"Quantities:      {pct(gc['quantity']['correct'], gc['quantity']['total_matched'])}")
    print(f"Sale Prices:     {pct(gc['price']['correct'], gc['price']['total_with_gt'])}")
    print(f"Regular Prices:  {pct(gc['regular_price']['correct'], gc['regular_price']['total_with_gt'])}")
    print()
    print("=== vs GPT-5.2 ===")
    gpt = GPT52_RESULTS
    gc = global_counts
    nr = gc['names']['matched'] / gc['names']['gt_total'] * 100 if gc['names']['gt_total'] > 0 else 0
    print(f"Name Recall:     {nr:.1f}% vs {gpt['name_recall']}%")
    oa = gc['origin']['correct'] / gc['origin']['total_with_gt'] * 100 if gc['origin']['total_with_gt'] > 0 else 0
    print(f"Origins:         {oa:.1f}% vs {gpt['origins']}%")
    qa = gc['quantity']['correct'] / gc['quantity']['total_matched'] * 100 if gc['quantity']['total_matched'] > 0 else 0
    print(f"Quantities:      {qa:.1f}% vs {gpt['quantities']}%")
    pa = gc['price']['correct'] / gc['price']['total_with_gt'] * 100 if gc['price']['total_with_gt'] > 0 else 0
    print(f"Sale Prices:     {pa:.1f}% vs {gpt['sale_prices']}%")
    rpa = gc['regular_price']['correct'] / gc['regular_price']['total_with_gt'] * 100 if gc['regular_price']['total_with_gt'] > 0 else 0
    print(f"Regular Prices:  {rpa:.1f}% vs {gpt['regular_prices']}%")
