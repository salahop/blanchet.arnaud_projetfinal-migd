#!/usr/bin/env python3
"""
Mistral normalization benchmark.

Runs the same normalization pipeline as normalize_outputs.py but using Mistral Large
instead of GPT-5.2. Outputs to data/normalized_output_mistral/ for comparison.

Uses the same local post-processing as GPT (make_comparable, fuzzy grouping) PLUS
a local brand-stripping step on normalized_name to compensate for Mistral's tendency
to retain manufacturer brand names.

Usage:
    python3 normalize_mistral.py              # Normalize all files with Mistral
    python3 normalize_mistral.py --dry-run    # Show what would be processed
    python3 normalize_mistral.py --force      # Force re-normalize
    python3 normalize_mistral.py --compare    # Compare Mistral vs GPT-5.2 results
    python3 normalize_mistral.py --reprocess  # Re-run local post-processing only (no API)
"""

import argparse
import json
import os
import re
import sys
import time
import threading
import unicodedata
import concurrent.futures
import requests
from difflib import SequenceMatcher
from collections import Counter, defaultdict
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

OUTPUT_DIR = Path("data/output")
NORMALIZED_DIR_MISTRAL = Path("data/normalized_output_mistral")
NORMALIZED_DIR_GPT = Path("data/normalized_output")

# Import shared components from normalize_outputs.py
sys.path.insert(0, str(Path(__file__).parent))
from normalize_outputs import (
    CATEGORIES, CATEGORIES_STR,
    _parse_json,
    make_comparable, build_fuzzy_groups, post_process_names,
    is_normalized, scan_files,
    STRIP_RE, CONFUSABLE_BLACKLIST, strip_accents,
)

MISTRAL_MODEL = "mistral-large-2512"
MISTRAL_BATCH_SIZE = 30  # Smaller batches to avoid JSON truncation

# ---------------------------------------------------------------------------
# Brand-stripping gazetteer — extracted from GPT-5.2's normalization behavior.
# These are manufacturer/store brand names that GPT correctly strips but Mistral
# tends to retain. Applied as local post-processing on normalized_name.
# ---------------------------------------------------------------------------
BRANDS_TO_STRIP = [
    # Quebec store brands (highest frequency)
    "Selection", "Irrésistible", "Irresistible", "Compliments", "Sans Nom",
    "PC Menu Bleu", "PC", "Mieux-être", "Plaisirs Gastronomiques",
    "Délices du Marché", "Délices du Marche", "C'est prêt", "Metrogo",
    "Great Value", "Nos Compliments",
    # Major national brands
    "Kellogg's", "Kelloggs", "Kraft", "Ricardo", "Christie", "Liberté",
    "Liberte", "Lactantia", "St-Hubert", "Lafleur", "Pom", "Saputo",
    "Dare", "Olymel", "Première Moisson", "Premiere Moisson", "Quaker",
    "Kim Phat", "Heinz", "Famille Fontaine", "Maple Leaf", "Campbell's",
    "Campbells", "General Mills", "Blue Dragon", "Catelli", "Primo",
    "Del Monte", "Clover Leaf", "Tropicana", "Oikos", "Olympic", "Activia",
    "Starbucks", "Gatorade", "CLIF", "Clif", "Orville Redenbacher",
    "McCafé", "McCafe", "Häagen-Dazs", "Haagen-Dazs", "Lay's", "Lays",
    "St-Méthode", "St-Methode", "Country Harvest", "Isabelle Huot",
    "Bodyarmor", "Core Power", "Hertel", "La Parisienne", "Buldak",
    "Balocco", "Aurora", "Puck", "Montellier",
    # Additional brands from analysis
    "Cedar", "Phoenicia", "Adonis", "Al Rif", "Al'ard",
    "Beatrice", "Ben's Original", "Bens Original", "Betty Crocker",
    "Burnbrae", "Cavendish", "Coaticook", "Danone", "Dempster's",
    "Dempsters", "Dettol", "Downy", "Dawn", "Fantino & Mondello",
    "Frito-Lay", "Frito Lay", "Grace", "Habitant",
    "Hellmann's", "Hellmanns", "Hidden Valley", "Highline", "Hershey's",
    "Hersheys", "Irresistibles", "Janes", "Knorr", "Kraft Dinner",
    "La Cage", "Lantic", "Lesters", "Lipton", "Maxwell House",
    "McCain", "Minute Maid", "Mott's", "Motts", "Natrel", "Nature's Path",
    "Natures Path", "Neilson", "Nestlé", "Nestle", "Nielsen",
    "Old El Paso", "Olivieri", "Parmalat", "Pepperidge Farm",
    "Philadelphia", "Pillsbury", "Planters", "Post",
    "President's Choice", "Presidents Choice", "Redpath", "Robin Hood",
    "Schneiders", "Sealtest", "Sensations", "Smucker's", "Smuckers",
    "Swanson", "Swiss Chalet", "Tang", "Tetley", "Tim Hortons",
    "Tostitos", "Unico", "VH", "Villaggio", "Voortman",
    "Weston", "Wonder", "Yoplait",
    # Middle-Eastern / Ethnic brands (common at Adonis)
    "Al Wadi", "Al Zafir", "Almaza", "Arz", "Basha", "Cortas",
    "El Zami", "Elzymi", "Frescolio", "Gardenia", "Iktimal",
    "Khabibi", "Le Baker", "Mira", "Pakmaya", "Shana", "Yamama",
    # Cleaning / Household brands
    "Bounty", "Cashmere", "Charmin", "Cottonelle", "Clorox",
    "Febreze", "Gain", "Glad", "Mr. Clean", "Mr Clean", "OxiClean",
    "Palmolive", "Purex", "Resolve", "Royale", "Scotties",
    "Swiffer", "Tide", "Vim", "Windex", "Ziploc",
    # Personal care brands
    "Aveeno", "Colgate", "Crest", "Dove", "Garnier", "Gillette",
    "Head & Shoulders", "Head and Shoulders", "Irish Spring", "Listerine",
    "Nivea", "Old Spice", "Oral-B", "Oral B", "Pantene", "Secret",
    "Sensodyne", "Speed Stick", "St. Ives", "St Ives", "Vaseline",
    # Beverage brands (keep as product name, NOT stripped)
    # "Pepsi", "Coca-Cola", "7Up", "Sprite", "Dr Pepper",
    # "Canada Dry", "Mountain Dew", "Fanta",
    # Snack brands that ARE the product (keep)
    # "Oreo", "KitKat", "Toblerone", "Nutella", "Cheetos", "Doritos",
    # "Pringles", "Ruffles", "Goldfish",
]

# Brands that ARE the product — never strip these
BRANDS_TO_KEEP = {
    "pepsi", "coca-cola", "coca cola", "coke", "7up", "sprite", "dr pepper",
    "canada dry", "mountain dew", "fanta", "crush", "schweppes", "perrier",
    "san pellegrino", "bubly",
    "oreo", "kitkat", "kit kat", "toblerone", "nutella", "cheetos", "doritos",
    "pringles", "ruffles", "goldfish", "m&m", "reese", "smarties", "aero",
    "snickers", "mars", "twix", "bounty",  # bounty candy, not paper towel
    "cheerios", "froot loops", "frosted flakes", "mini-wheats", "mini wheats",
    "shreddies", "raisin bran", "special k", "life",
    "nutri-grain", "vector", "nature valley",
    "v8", "gatorade",  # Note: Gatorade is stripped as brand, V8 kept — see logic below
    "st-viateur", "st viateur",  # St-Viateur bagels are a product type
    "la vache qui rit",
    "nespresso", "k-cup", "kcup",
}

# Pre-compile brand patterns for efficient matching.
# We compile patterns from the ORIGINAL brand names (preserving accents)
# so that when applied to the original string, accents are preserved.
# Since BRANDS_TO_STRIP includes both accented and non-accented forms
# (e.g., "Irrésistible" AND "Irresistible"), both forms are matched.
_brand_patterns = []
for brand in sorted(BRANDS_TO_STRIP, key=len, reverse=True):  # longest first
    brand_lower = brand.lower()
    pattern = re.compile(
        r'\b' + re.escape(brand) + r"(?:'s)?" + r'\b',
        re.IGNORECASE
    )
    _brand_patterns.append((brand_lower, pattern))


def strip_brands_from_name(normalized_name):
    """Strip manufacturer brand names from a normalized product name.

    This compensates for Mistral's tendency to retain brands that should be removed.
    Uses the same logic as GPT-5.2's implicit brand stripping.
    Preserves accents in the remaining text.
    """
    if not isinstance(normalized_name, str) or not normalized_name:
        return normalized_name

    name_lower = strip_accents(normalized_name.lower())

    # Check if the name IS a kept brand (don't strip)
    for kept in BRANDS_TO_KEEP:
        if kept in name_lower:
            return normalized_name

    # Apply brand patterns directly to original string (preserves accents)
    result = normalized_name
    for brand_lower, pattern in _brand_patterns:
        if brand_lower in result.lower():
            result = pattern.sub('', result)

    # Clean up whitespace
    result = re.sub(r'\s+', ' ', result).strip()
    # Remove trailing/leading punctuation artifacts
    result = result.strip(' ,-/')

    # If stripping removed everything, keep original
    return result if result else normalized_name


def strip_brands_from_products(products):
    """Apply brand stripping to all products' normalized_name field."""
    stripped_count = 0
    for p in products:
        nn = p.get("normalized_name", "")
        if not nn:
            continue
        new_nn = strip_brands_from_name(nn)
        if new_nn != nn:
            # Preserve original casing for the kept parts where possible
            p["normalized_name"] = new_nn
            stripped_count += 1
    return stripped_count


# ---------------------------------------------------------------------------
# v3 prompt — our best-performing Mistral prompt (compact, GPT-like structure
# with surgical category fixes)
# ---------------------------------------------------------------------------

def build_mistral_prompt(products_batch):
    """Build the v3 Mistral prompt — GPT's structure with surgical category fixes."""
    product_lines = []
    for i, product in enumerate(products_batch):
        product_lines.append(f"{i + 1}. {product['name']}")

    products_text = "\n".join(product_lines)

    return f"""Pour chaque produit ci-dessous, tu dois:

1. SÉPARER si le nom contient 2 produits DIFFÉRENTS reliés par "ou":
   - "Avocats ou oranges" → SÉPARER (2 fruits différents)
   - "Filet de saumon régulier ou mariné" → NE PAS séparer (variantes du même produit)
   - "Pepsi ou 7Up" → SÉPARER (2 boissons différentes)
   - "Boeuf haché maigre ou mi-maigre" → NE PAS séparer (variantes du même produit)

2. Donner une "category" parmi EXACTEMENT cette liste (n'invente AUCUNE autre catégorie):
{CATEGORIES_STR}

   CAS AMBIGUS:
   - Biscuits, craquelins, barres, chips → "Collations et confiseries" (PAS Boulangerie)
   - Fromage (en barre, râpé, cream cheese, feta, brie, cheddar) → "Produits laitiers et oeufs" (PAS Charcuterie)
   - Couches, mouchoirs → "Produits ménagers"

3. Donner un "normalized_name" générique pour comparer entre épiceries.

RÈGLES POUR LE NOM NORMALISÉ:

a) MARQUES — Retire la marque du fabricant, mais GARDE les marques qui distinguent un type de produit:
   - Retire la marque fabricant: "Yogourt Oikos" → "Yogourt grec", "Chocolat Lindt" → "Chocolat"
   - Garde si la marque EST le produit: "Pepsi" → "Pepsi", "Nutella" → "Nutella"
   - Garde si la marque distingue un format/système: "Capsule K-Cup" (≠ Nespresso), "Café Nespresso" (≠ K-Cup)
   - CÉRÉALES: TOUJOURS garder la marque car c'est le seul différenciateur: "Céréales Kellogg's" → "Céréale Kellogg's", "Céréales Cheerios" → "Céréale Cheerios" (JAMAIS juste "Céréale")
   Si tu gardes la marque, N'AJOUTE PAS de préfixe générique redondant:
   - "Boissons PepsiCo" → "Pepsi" (pas "Boisson gazeuse Pepsi")

b) COHÉRENCE — Utilise toujours la même structure pour le même produit:
   - Structure: [Produit] [Variété/système si pertinent]
   - "Capsule de café K-Cup Starbucks", "Café en capsule K-Cup", "Café K-Cup" → toujours "Capsule de café K-Cup"
   - "Jus d'orange Tropicana", "Jus Tropicana" → toujours "Jus d'orange"

c) SINGULIER français: "Avocat" pas "Avocats"

d) RETIRE: taille/poids, format/contenant (sachet, pot, boîte, cannette), origines/provenances, marques fabricant, descripteurs de qualité (naturel, artisanal, premium)

e) GARDE les attributs qui distinguent des produits différents:
   - Coupe/préparation: "Poitrine de poulet" ≠ "Cuisse de poulet"
   - Pourcentage gras du lait: "Lait 2%" ≠ "Lait 3.25%"
   - Variété de fruit/légume: "Pomme Gala" ≠ "Pomme Honeycrisp"
   - Sous-type de produit: "Yogourt grec" ≠ "Yogourt à boire"

EXEMPLES:
   "Tisane en sachet Celestial" → "Tisane"
   "Biscuit Oreo" → "Biscuit Oreo" (Oreo est le produit)
   "Détergent à lessive liquide Tide" → "Détergent à lessive"
   "Filet de saumon de l'Atlantique" → "Filet de saumon"
   "Yogourt grec Liberté 2%" → "Yogourt grec"
   "Lait Natrel 2%" → "Lait 2%"
   "Capsule de café Starbucks K-Cup" → "Capsule de café K-Cup"
   "Café Nespresso Starbucks" → "Capsule de café Nespresso"
   "Pomme Gala biologique" → "Pomme Gala"
   "Céréales Kellogg's Frosted Flakes" → "Céréale Kellogg's Frosted Flakes"
   "Céréales Cheerios" → "Céréale Cheerios"
   "Eau pétillante Montellier" → "Eau pétillante" (Montellier est un fabricant)
   "Fromage Puck" → "Fromage" (Puck est un fabricant)

SÉPARATION — Quand tu sépares, la marque EST le nom si c'est une boisson/bière:
   - "Bière Budweiser ou Coors Light" → "Budweiser", "Coors Light" (PAS "Bière Budweiser")
   - "Pepsi ou 7Up" → "Pepsi", "7Up"

Produits:
{products_text}

Réponds en JSON uniquement:
[{{"idx": 1, "category": "...", "normalized_name": "..."}}, ...]"""


def call_mistral_text(prompt, max_tokens=5000, temperature=0.1):
    """Call Mistral with text-only (no vision). Returns parsed JSON."""
    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        raise RuntimeError("MISTRAL_API_KEY not set")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MISTRAL_MODEL,
        "messages": [
            {"role": "system", "content": "Tu es un expert en classification de produits d'épicerie québécoise. Réponds uniquement en JSON valide."},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }

    attempt = 0
    while True:
        attempt += 1
        try:
            response = requests.post(
                "https://api.mistral.ai/v1/chat/completions",
                headers=headers,
                json=payload,
            )
            if response.status_code == 429:
                wait = min(2 ** (attempt - 1) * 5, 120)
                print(f"  429 rate limit — waiting {wait}s (attempt {attempt})")
                time.sleep(wait)
                continue
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            return _parse_json(content)
        except requests.exceptions.RequestException as e:
            if hasattr(response, "status_code") and response.status_code == 429:
                continue
            print(f"  Mistral error: {e}")
            return []
        except Exception as e:
            print(f"  Error: {e}")
            return []


def normalize_file_mistral(input_path, output_path):
    """Normalize a single flyer file using Mistral."""
    data = json.loads(input_path.read_text())
    products = data.get("products", [])

    if not products:
        print(f"  Skipping {input_path.name}: no products")
        return 0, 0, 0

    # Strip _section_bounds from all products
    for p in products:
        p.pop("_section_bounds", None)

    # Process in batches
    normalized_products = []
    total_api_calls = 0
    total_splits = 0

    for batch_start in range(0, len(products), MISTRAL_BATCH_SIZE):
        batch = products[batch_start:batch_start + MISTRAL_BATCH_SIZE]
        prompt = build_mistral_prompt(batch)

        result = call_mistral_text(prompt, max_tokens=5000)
        total_api_calls += 1

        if not result:
            pass

        # Handle Mistral wrapping response in an object with a key
        if isinstance(result, dict):
            for key in ("products", "results", "data", "items"):
                if key in result and isinstance(result[key], list):
                    result = result[key]
                    break
            else:
                if "idx" in result:
                    result = [result]
                else:
                    result = []

        if not result or not isinstance(result, list):
            print(f"  Warning: empty Mistral response for batch {batch_start}-{batch_start + len(batch)}")
            for p in batch:
                p["category"] = "Autre"
                p["normalized_name"] = p["name"]
                normalized_products.append(p)
            continue

        # Flatten Mistral's nested "separated" format into flat entries
        # Mistral may return: {"idx":1, "separated":[{"category":"..","normalized_name":".."},..]}
        # We need:            [{"idx":1, "category":"..","normalized_name":".."},...]
        flat_result = []
        for entry in result:
            if not isinstance(entry, dict):
                continue
            idx = entry.get("idx")
            if idx is None:
                continue
            # Check for nested "separated" / "products" / "splits" structure
            nested = entry.get("separated") or entry.get("products") or entry.get("splits")
            if isinstance(nested, list) and nested:
                for sub in nested:
                    if isinstance(sub, dict):
                        sub["idx"] = idx
                        flat_result.append(sub)
            else:
                flat_result.append(entry)

        # Index results by idx, sanitizing malformed entries
        results_by_idx = {}
        for entry in flat_result:
            if not isinstance(entry, dict):
                continue
            idx = entry.get("idx")
            if idx is None:
                continue
            # Sanitize: normalized_name must be a non-empty string
            nn = entry.get("normalized_name")
            if isinstance(nn, list):
                entry["normalized_name"] = str(nn[0]) if nn else ""
            elif isinstance(nn, dict):
                entry["normalized_name"] = nn.get("name", "") or nn.get("normalized_name", "") or ""
            elif not isinstance(nn, str):
                entry["normalized_name"] = str(nn) if nn else ""
            cat = entry.get("category")
            if not isinstance(cat, str):
                entry["category"] = "Autre"
            if idx not in results_by_idx:
                results_by_idx[idx] = []
            results_by_idx[idx].append(entry)

        # Merge results back into products
        for i, product in enumerate(batch):
            idx = i + 1
            entries = results_by_idx.get(idx, [])

            if not entries:
                product["category"] = "Autre"
                product["normalized_name"] = product["name"]
                normalized_products.append(product)
                continue

            if len(entries) == 1:
                product["category"] = entries[0].get("category", "Autre")
                product["normalized_name"] = entries[0].get("normalized_name", product["name"])
                normalized_products.append(product)
            else:
                total_splits += 1
                original_name = product["name"]
                for entry in entries:
                    split_product = dict(product)
                    split_product["name"] = entry.get("normalized_name", original_name)
                    split_product["normalized_name"] = entry.get("normalized_name", original_name)
                    split_product["category"] = entry.get("category", "Autre")
                    split_product["_split_from"] = original_name
                    normalized_products.append(split_product)

    # Local post-processing step 1: strip brands from normalized_name
    n_stripped = strip_brands_from_products(normalized_products)
    if n_stripped:
        print(f"    Brands stripped from {n_stripped} products")

    # Local post-processing step 2: add comparable_name (shared with GPT pipeline)
    post_process_names(normalized_products)

    # Write normalized file
    normalized_data = {
        "retailer": data.get("retailer"),
        "date": data.get("date"),
        "total_pages": data.get("total_pages"),
        "products": normalized_products,
        "_normalization_completed": True,
    }
    output_path.write_text(json.dumps(normalized_data, indent=2, ensure_ascii=False))

    return len(normalized_products), total_splits, total_api_calls


def reprocess_local_mistral(retailer_filter=None):
    """Re-run local post-processing on existing Mistral normalized files (no API calls)."""
    print("=" * 60)
    print("  LOCAL REPROCESSING — MISTRAL (no API calls)")
    print("=" * 60)
    print()

    files = sorted(NORMALIZED_DIR_MISTRAL.glob("*_normalized.json"))
    if retailer_filter:
        files = [f for f in files if f.stem.startswith(retailer_filter + "_")]

    print(f"Files to reprocess: {len(files)}")

    all_products = []
    file_data = []
    total_stripped = 0
    for f in files:
        data = json.loads(f.read_text())
        products = data.get("products", [])
        # Re-strip brands
        n = strip_brands_from_products(products)
        total_stripped += n
        file_data.append((f, data, products))
        all_products.extend(products)

    print(f"Total products: {len(all_products)}")
    print(f"Brands stripped: {total_stripped}")
    print()

    # Build global fuzzy groups
    print("Building fuzzy groups...")
    canonical_map = build_fuzzy_groups(all_products)
    unique_comparables = set(canonical_map.values())
    print(f"Unique comparable names: {len(unique_comparables)}")
    print()

    # Apply to each file
    for filepath, data, products in file_data:
        for p in products:
            cat = p.get('category', 'Autre')
            raw_comparable = make_comparable(p.get('normalized_name', p.get('name', '')))
            canonical = canonical_map.get((cat, raw_comparable), raw_comparable)
            p['comparable_name'] = canonical
        data['products'] = products
        filepath.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    print(f"Reprocessed {len(files)} files.")

    # Stats
    prices = defaultdict(set)
    for p in all_products:
        if p.get('price') and p.get('comparable_name'):
            prices[p['comparable_name']].add(p.get('retailer', ''))
    matched_4 = sum(1 for v in prices.values() if len(v) >= 4)
    matched_6 = sum(1 for v in prices.values() if len(v) >= 6)
    print(f"Products at 4+ retailers: {matched_4}")
    print(f"Products at 6 retailers: {matched_6}")
    print()


def compare_results():
    """Compare Mistral vs GPT-5.2 normalization results."""
    print("=" * 70)
    print("  MISTRAL vs GPT-5.2 NORMALIZATION COMPARISON")
    print("=" * 70)
    print()

    gpt_files = sorted(NORMALIZED_DIR_GPT.glob("*_normalized.json"))
    mistral_files = sorted(NORMALIZED_DIR_MISTRAL.glob("*_normalized.json"))

    if not mistral_files:
        print("No Mistral normalized files found. Run without --compare first.")
        return

    gpt_data = {}
    for f in gpt_files:
        key = f.stem.replace("_normalized", "")
        gpt_data[key] = json.loads(f.read_text())

    mistral_data = {}
    for f in mistral_files:
        key = f.stem.replace("_normalized", "")
        mistral_data[key] = json.loads(f.read_text())

    common_keys = sorted(set(gpt_data.keys()) & set(mistral_data.keys()))
    print(f"Files compared: {len(common_keys)}")
    print()

    # --- 1. Product counts ---
    total_gpt_products = sum(len(gpt_data[k].get("products", [])) for k in common_keys)
    total_mistral_products = sum(len(mistral_data[k].get("products", [])) for k in common_keys)
    total_gpt_splits = sum(
        sum(1 for p in gpt_data[k].get("products", []) if "_split_from" in p)
        for k in common_keys
    )
    total_mistral_splits = sum(
        sum(1 for p in mistral_data[k].get("products", []) if "_split_from" in p)
        for k in common_keys
    )

    print("Product Counts:")
    print(f"  {'':30s} {'GPT-5.2':>10s}  {'Mistral L3':>10s}")
    print(f"  {'Total products':30s} {total_gpt_products:>10d}  {total_mistral_products:>10d}")
    print(f"  {'Split products':30s} {total_gpt_splits:>10d}  {total_mistral_splits:>10d}")
    print()

    # --- 2. Category agreement ---
    category_agree = 0
    category_total = 0
    category_disagree_examples = []

    for key in common_keys:
        gpt_by_name = {}
        for p in gpt_data[key].get("products", []):
            orig = p.get("_split_from", p.get("name", ""))
            if orig not in gpt_by_name:
                gpt_by_name[orig] = p

        mis_by_name = {}
        for p in mistral_data[key].get("products", []):
            orig = p.get("_split_from", p.get("name", ""))
            if orig not in mis_by_name:
                mis_by_name[orig] = p

        for name in set(gpt_by_name.keys()) & set(mis_by_name.keys()):
            gpt_cat = gpt_by_name[name].get("category", "Autre")
            mis_cat = mis_by_name[name].get("category", "Autre")
            category_total += 1
            if gpt_cat == mis_cat:
                category_agree += 1
            elif len(category_disagree_examples) < 15:
                category_disagree_examples.append((name[:50], gpt_cat, mis_cat))

    cat_pct = (category_agree / category_total * 100) if category_total else 0
    print(f"Category Agreement: {category_agree}/{category_total} ({cat_pct:.1f}%)")
    if category_disagree_examples:
        print(f"\n  Category Disagreements (sample):")
        print(f"  {'Product':50s} {'GPT-5.2':30s} {'Mistral':30s}")
        print(f"  {'-'*50} {'-'*30} {'-'*30}")
        for name, gpt_cat, mis_cat in category_disagree_examples:
            print(f"  {name:50s} {gpt_cat:30s} {mis_cat:30s}")
    print()

    # --- 3. Normalized name divergence ---
    name_match = 0
    name_total = 0
    name_diverge_examples = []

    for key in common_keys:
        gpt_by_name = {}
        for p in gpt_data[key].get("products", []):
            orig = p.get("_split_from", p.get("name", ""))
            if orig not in gpt_by_name:
                gpt_by_name[orig] = p

        mis_by_name = {}
        for p in mistral_data[key].get("products", []):
            orig = p.get("_split_from", p.get("name", ""))
            if orig not in mis_by_name:
                mis_by_name[orig] = p

        for name in set(gpt_by_name.keys()) & set(mis_by_name.keys()):
            gpt_nn = gpt_by_name[name].get("normalized_name", "")
            mis_nn = mis_by_name[name].get("normalized_name", "")
            name_total += 1
            ratio = SequenceMatcher(None, gpt_nn.lower(), mis_nn.lower()).ratio()
            if ratio >= 0.9:
                name_match += 1
            elif len(name_diverge_examples) < 15:
                name_diverge_examples.append((name[:40], gpt_nn[:30], mis_nn[:30], f"{ratio:.2f}"))

    name_pct = (name_match / name_total * 100) if name_total else 0
    name_div_pct = 100 - name_pct
    print(f"Normalized Name Agreement (>=0.9 ratio): {name_match}/{name_total} ({name_pct:.1f}%)")
    print(f"Normalized Name Divergence: {name_div_pct:.1f}%")
    if name_diverge_examples:
        print(f"\n  Name Divergences (sample):")
        print(f"  {'Original':40s} {'GPT-5.2':30s} {'Mistral':30s} {'Ratio':>6s}")
        print(f"  {'-'*40} {'-'*30} {'-'*30} {'-'*6}")
        for orig, gpt_nn, mis_nn, ratio in name_diverge_examples:
            print(f"  {orig:40s} {gpt_nn:30s} {mis_nn:30s} {ratio:>6s}")
    print()

    # --- 4. Cross-retailer matching ---
    def compute_cross_retailer(data_dict):
        prices = defaultdict(set)
        for key, d in data_dict.items():
            for p in d.get("products", []):
                cn = p.get("comparable_name", "")
                ret = p.get("retailer", "")
                if cn and ret:
                    prices[cn].add(ret)
        return prices

    gpt_xr = compute_cross_retailer(gpt_data)
    mis_xr = compute_cross_retailer(mistral_data)

    gpt_unique = len(gpt_xr)
    mis_unique = len(mis_xr)
    gpt_3plus = sum(1 for v in gpt_xr.values() if len(v) >= 3)
    mis_3plus = sum(1 for v in mis_xr.values() if len(v) >= 3)
    gpt_4plus = sum(1 for v in gpt_xr.values() if len(v) >= 4)
    mis_4plus = sum(1 for v in mis_xr.values() if len(v) >= 4)
    gpt_6 = sum(1 for v in gpt_xr.values() if len(v) >= 6)
    mis_6 = sum(1 for v in mis_xr.values() if len(v) >= 6)

    print("Cross-Retailer Matching (comparable_name):")
    print(f"  {'Metric':35s} {'GPT-5.2':>10s}  {'Mistral L3':>10s}")
    print(f"  {'-'*35} {'-'*10}  {'-'*10}")
    print(f"  {'Unique comparable_names':35s} {gpt_unique:>10d}  {mis_unique:>10d}")
    print(f"  {'At 3+ retailers':35s} {gpt_3plus:>10d}  {mis_3plus:>10d}")
    print(f"  {'At 4+ retailers':35s} {gpt_4plus:>10d}  {mis_4plus:>10d}")
    print(f"  {'At all 6 retailers':35s} {gpt_6:>10d}  {mis_6:>10d}")
    print()

    # --- 5. Per-retailer stats ---
    print("Per-Retailer Product Counts:")
    retailers = sorted(set(
        d.get("retailer", "") for d in list(gpt_data.values()) + list(mistral_data.values())
    ))
    print(f"  {'Retailer':15s} {'GPT-5.2':>10s}  {'Mistral L3':>10s}  {'Diff':>6s}")
    print(f"  {'-'*15} {'-'*10}  {'-'*10}  {'-'*6}")
    for ret in retailers:
        if not ret:
            continue
        gpt_count = sum(
            len([p for p in d.get("products", []) if p.get("retailer") == ret])
            for d in gpt_data.values()
        )
        mis_count = sum(
            len([p for p in d.get("products", []) if p.get("retailer") == ret])
            for d in mistral_data.values()
        )
        diff = mis_count - gpt_count
        print(f"  {ret:15s} {gpt_count:>10d}  {mis_count:>10d}  {diff:>+6d}")
    print()

    # --- 6. Summary ---
    print("=" * 70)
    print("  SUMMARY")
    print("=" * 70)
    print()
    print(f"  Category agreement:       {cat_pct:.1f}%")
    print(f"  Name divergence:          {name_div_pct:.1f}%")
    print(f"  Cross-retailer (4+ ret):  GPT={gpt_4plus} vs Mistral={mis_4plus} "
          f"({'Mistral wins' if mis_4plus > gpt_4plus else 'GPT wins' if gpt_4plus > mis_4plus else 'Tie'})")
    print(f"  Cross-retailer (6 ret):   GPT={gpt_6} vs Mistral={mis_6} "
          f"({'Mistral wins' if mis_6 > gpt_6 else 'GPT wins' if gpt_6 > mis_6 else 'Tie'})")
    print()
    if mis_4plus >= gpt_4plus * 0.95:
        print("  Verdict: Mistral normalization is COMPETITIVE with GPT-5.2")
    else:
        print("  Verdict: GPT-5.2 normalization is significantly BETTER")
    print()


def main():
    parser = argparse.ArgumentParser(
        description="Normalize products using Mistral Large (for comparison with GPT-5.2)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show what would be processed")
    parser.add_argument("--retailer", type=str, help="Only process this retailer")
    parser.add_argument("--force", action="store_true", help="Force re-normalize")
    parser.add_argument("--concurrency", type=int, default=4, help="Parallel files (default: 4)")
    parser.add_argument("--compare", action="store_true", help="Compare Mistral vs GPT-5.2 results")
    parser.add_argument("--reprocess", action="store_true",
                        help="Re-run local post-processing only (brand stripping + fuzzy grouping, no API)")

    args = parser.parse_args()

    if args.compare:
        compare_results()
        return

    if args.reprocess:
        reprocess_local_mistral(args.retailer)
        return

    print("=" * 60)
    print(f"  PRODUCT NORMALIZATION (Mistral Large: {MISTRAL_MODEL})")
    print("=" * 60)
    print()

    NORMALIZED_DIR_MISTRAL.mkdir(parents=True, exist_ok=True)

    work = scan_files(OUTPUT_DIR, NORMALIZED_DIR_MISTRAL, args.retailer, args.force)
    total_existing = len(list(OUTPUT_DIR.glob("*.json"))) - len(work)

    print(f"Output files found: {len(list(OUTPUT_DIR.glob('*.json')))}")
    print(f"Already normalized: {total_existing}")
    print(f"Need normalization: {len(work)}")
    print()

    if not work:
        print("Nothing to normalize. All files are up to date!")
        return

    print("Work queue:")
    print("-" * 60)
    for input_path, output_path in work:
        data = json.loads(input_path.read_text())
        n_products = len(data.get("products", []))
        print(f"  {input_path.name}: {n_products} products")
    print("-" * 60)
    print()

    if args.dry_run:
        print("Dry run complete. Use without --dry-run to start normalization.")
        return

    start_time = time.time()
    progress_lock = threading.Lock()
    progress = {"files": 0, "products": 0, "splits": 0, "api_calls": 0}

    def process_one(item):
        input_path, output_path = item
        mistral_output = NORMALIZED_DIR_MISTRAL / output_path.name
        print(f"  >> START: {input_path.name}")
        n_products, n_splits, n_calls = normalize_file_mistral(input_path, mistral_output)
        with progress_lock:
            progress["files"] += 1
            progress["products"] += n_products
            progress["splits"] += n_splits
            progress["api_calls"] += n_calls
            done = progress["files"]
        elapsed = time.time() - start_time
        rate = done / (elapsed / 60) if elapsed > 0 else 0
        print(f"  << DONE: {input_path.name} [{done}/{len(work)}] "
              f"({n_products} products, {n_splits} splits) [{rate:.1f} files/min]")
        return n_products, n_splits, n_calls

    print(f"Concurrency: {args.concurrency} files in parallel")
    print()

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as executor:
            futures = {executor.submit(process_one, item): item for item in work}
            for future in concurrent.futures.as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    item = futures[future]
                    print(f"  !! FAILED: {item[0].name} — {e}")
    except KeyboardInterrupt:
        print("\n\nInterrupted. Already-normalized files are saved.")
        print("Re-run to resume.\n")

    elapsed = time.time() - start_time

    print()
    print("=" * 60)
    print("  NORMALIZATION COMPLETE")
    print("=" * 60)
    print()
    print(f"  Time: {elapsed:.0f}s ({elapsed / 60:.1f} min)")
    print(f"  Files processed: {progress['files']}/{len(work)}")
    print(f"  Products normalized: {progress['products']}")
    print(f"  Products split: {progress['splits']}")
    print(f"  API calls: {progress['api_calls']}")
    print()

    # Auto-run comparison if GPT data exists
    if any(NORMALIZED_DIR_GPT.glob("*_normalized.json")):
        print()
        compare_results()


if __name__ == "__main__":
    main()
