#!/usr/bin/env python3
"""
Product normalization pipeline.

Reads extracted flyer JSON files from data/output/, enriches each product with:
- category: French supermarket category from a predefined list
- normalized_name: generic name for cross-retailer price comparison

Multi-product entries (e.g., "Avocats ou oranges") are split into separate
product entries by the LLM when they represent truly different products.

Usage:
    python3 normalize_outputs.py              # Normalize all missing files
    python3 normalize_outputs.py --dry-run    # Show what would be processed
    python3 normalize_outputs.py --retailer metro --force  # Force re-normalize
    python3 normalize_outputs.py --concurrency 3           # Parallel API calls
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
NORMALIZED_DIR = Path("data/normalized_output")

CATEGORIES = [
    "Fruits et légumes",
    "Viandes et volailles",
    "Poissons et fruits de mer",
    "Produits laitiers et oeufs",
    "Boulangerie et pâtisserie",
    "Charcuterie et fromages",
    "Surgelés",
    "Conserves et prêt-à-manger",
    "Pâtes, riz et céréales",
    "Condiments et sauces",
    "Collations et confiseries",
    "Boissons",
    "Produits ménagers",
    "Soins personnels et santé",
    "Animaux",
    "Autre",
]

CATEGORIES_STR = "\n".join(f"- {c}" for c in CATEGORIES)

BATCH_SIZE = 50

# Model to use for normalization (set via --model flag, default: gpt-5.2)
NORMALIZATION_MODEL = "gpt-5.2"


def call_openai_text(prompt, max_tokens=2000, temperature=0.1):
    """Call OpenAI with text-only (no vision). Returns parsed JSON."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not set")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": NORMALIZATION_MODEL,
        "messages": [
            {"role": "system", "content": "Tu es un expert en classification de produits d'épicerie québécoise. Réponds uniquement en JSON valide."},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
        "max_completion_tokens": max_tokens,
    }

    attempt = 0
    while True:
        attempt += 1
        try:
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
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
            print(f"  OpenAI error: {e}")
            return []
        except Exception as e:
            print(f"  Error: {e}")
            return []


def _parse_json(content):
    """Parse JSON from LLM response, handling markdown wrappers."""
    clean = content.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        match = re.search(r'\[.*\]', clean, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        match = re.search(r'\{.*\}', clean, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        print(f"  Failed to parse JSON: {clean[:200]}...")
        return []


def build_prompt(products_batch):
    """Build the normalization prompt for a batch of products."""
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

2. Donner une "category" parmi cette liste:
{CATEGORIES_STR}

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

Produits:
{products_text}

Réponds en JSON. Si un produit est SÉPARÉ, retourne plusieurs entrées avec le même idx:
[
  {{"idx": 1, "category": "...", "normalized_name": "..."}},
  ...
]"""


# ---------------------------------------------------------------------------
# Local post-processing: comparable_name (no LLM, free, deterministic)
# ---------------------------------------------------------------------------

# Descriptors to strip for coarser comparison
STRIP_PATTERNS = [
    # Preparation / cut modifiers (non-product-defining)
    r'\bd[ée]soss[ée]e?s?\b',
    r'\bsans (peau|os|p[ée]pins?|gluten|sucre|sel|lactose)\b',
    r'\bavec (dos|os|peau)\b',
    r'\br[ée]guli[eè]re?s?\b',
    r'\bmarin[ée]e?s?\b',
    r'\bbiologique\b', r'\bbio\b',
    # Size / quality
    r'\bgros(?:se)?s?\b',
    r'\bpetite?s?\b',
    r'\bmoyenne?s?\b',
    r'\bnaturellement imparfaite?s?\b',
    # Brand remnants
    r'\bd[ée]lices du march[ée]\b',
    r'\bsans nom\b',
    # Origin remnants
    r'\bdu (qu[ée]bec|canada|mexique|chili|p[ée]rou|br[ée]sil)\b',
    r"\bde l'atlantique\b",
    r'\bdu (march[ée]|jardin|jour)\b',
    # Quality / style modifiers
    r'\b(original|classique|traditionnel|premium|deluxe)\b',
    r'\b(enrichi|fortifi[ée])e?s?\b',
    # Filler words
    r'\bstyle\b',
    r'\btype\b',
    r'\bformat\b',
    r'\bsaveur\b',
    r'\bassort[ié]e?s?\b',
    r'\bvari[ée]e?s?\b',
    r'\bs[ée]lection(n[ée]e?s?)?\b',
    # Parenthetical content (OCR artifacts)
    r'\s*\([^)]*\)\s*',
    # Trailing numbers (extraction artifacts)
    r'\s+\d+\s*$',
]

STRIP_RE = [re.compile(p, re.IGNORECASE) for p in STRIP_PATTERNS]

# Pairs that SequenceMatcher scores >= 0.85 but are NOT the same product.
# Each entry is a frozenset of two comparable_name strings (after accent stripping).
CONFUSABLE_BLACKLIST = {
    frozenset(("cuisse de poulet", "saucisse de poulet")),
    frozenset(("bavette", "boulette")),
    frozenset(("veau", "agneau")),
    frozenset(("bavette de boeuf", "boulette de boeuf")),
    frozenset(("cuisse de dinde", "saucisse de dinde")),
    # New pairs from normalization critique
    frozenset(("nourriture pour chien", "nourriture pour chat")),
    frozenset(("pomme de terre rouge", "pomme de terre russet")),
    frozenset(("pomme de terre grelot", "pomme de terre russet")),
    frozenset(("concombre libanais", "concombre anglais")),
    frozenset(("filet de poulet", "aile de poulet")),
    frozenset(("boeuf mi-maigre", "boeuf maigre")),
    frozenset(("pomme delicieuse jaune", "pomme delicieuse rouge")),
    frozenset(("pamplemousse rose", "pamplemousse rouge")),
    frozenset(("salade de chou", "salade de thon")),
    frozenset(("radis rouge", "raisin rouge")),
    frozenset(("cote levee de porc", "cotelette de porc")),
    frozenset(("roti de palette de veau", "roti de palette de boeuf")),
    frozenset(("croustille tostitos", "croustille doritos")),
    frozenset(("fromage fondu", "fromage a fondue")),
}


def strip_accents(s):
    """Remove accents but keep base characters (é→e, ô→o, etc.)."""
    nfkd = unicodedata.normalize('NFKD', s)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def make_comparable(name):
    """Create a coarser product name for cross-retailer matching."""
    original = name.lower().strip()
    # Strip accents
    original = strip_accents(original)
    # Normalize ligatures (œ→oe, æ→ae) and fancy quotes
    original = original.replace('œ', 'oe').replace('Œ', 'Oe').replace('æ', 'ae').replace('Æ', 'Ae')
    original = original.replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')
    # Apply descriptor stripping
    result = original
    for pattern in STRIP_RE:
        result = pattern.sub('', result)
    # Collapse whitespace
    result = re.sub(r'\s+', ' ', result).strip()
    # If stripping removed everything, keep the original (e.g. "Frite", "Mélange")
    return result if result else original


def build_fuzzy_groups(products):
    """Group products by category, then fuzzy-match within each category.

    Returns a dict mapping (category, comparable_raw) -> canonical_comparable.
    """
    # Group by category
    by_category = defaultdict(list)
    for p in products:
        cat = p.get('category', 'Autre')
        comp = make_comparable(p.get('normalized_name', p.get('name', '')))
        by_category[cat].append(comp)

    # Within each category, build frequency counts
    canonical_map = {}  # (category, raw_comparable) -> canonical
    for cat, names in by_category.items():
        freq = Counter(names)
        unique_names = list(freq.keys())

        # Sort by frequency (most common first) to bias canonical toward popular names
        unique_names.sort(key=lambda n: -freq[n])

        # Union-Find style grouping with SequenceMatcher
        group_of = {}  # name -> canonical
        for name in unique_names:
            if name in group_of:
                continue
            # This name starts a new group
            group_of[name] = name
            # Find all unassigned names similar to this one
            for other in unique_names:
                if other in group_of:
                    continue
                if SequenceMatcher(None, name, other).ratio() >= 0.90:
                    # Check confusable blacklist before merging
                    if frozenset((name, other)) in CONFUSABLE_BLACKLIST:
                        continue
                    group_of[other] = name

        # Map (category, raw) -> canonical
        for name, canon in group_of.items():
            canonical_map[(cat, name)] = canon

    return canonical_map


def post_process_names(products):
    """Add comparable_name field via local processing (no LLM calls)."""
    # Build fuzzy groups across all products
    canonical_map = build_fuzzy_groups(products)

    for p in products:
        cat = p.get('category', 'Autre')
        raw_comparable = make_comparable(p.get('normalized_name', p.get('name', '')))
        # Look up canonical from fuzzy grouping
        canonical = canonical_map.get((cat, raw_comparable), raw_comparable)
        p['comparable_name'] = canonical


def is_normalized(filepath):
    """Check if a normalized file exists and is complete."""
    if not filepath.exists():
        return False
    try:
        data = json.loads(filepath.read_text())
        if not data.get("_normalization_completed"):
            return False
        products = data.get("products", [])
        if not products:
            return False
        # Check that all products have the required fields
        for p in products:
            if "category" not in p or "normalized_name" not in p:
                return False
        return True
    except Exception:
        return False


def normalize_file(input_path, output_path):
    """Normalize a single flyer file."""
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

    for batch_start in range(0, len(products), BATCH_SIZE):
        batch = products[batch_start:batch_start + BATCH_SIZE]
        prompt = build_prompt(batch)

        result = call_openai_text(prompt, max_tokens=3000)
        total_api_calls += 1

        if not result or not isinstance(result, list):
            print(f"  Warning: empty LLM response for batch {batch_start}-{batch_start + len(batch)}")
            # Fallback: keep products without normalization
            for p in batch:
                p["category"] = "Autre"
                p["normalized_name"] = p["name"]
                normalized_products.append(p)
            continue

        # Index LLM results by idx
        results_by_idx = {}
        for entry in result:
            idx = entry.get("idx")
            if idx is None:
                continue
            if idx not in results_by_idx:
                results_by_idx[idx] = []
            results_by_idx[idx].append(entry)

        # Merge results back into products
        for i, product in enumerate(batch):
            idx = i + 1  # 1-indexed in the prompt
            entries = results_by_idx.get(idx, [])

            if not entries:
                # No LLM result for this product - use fallback
                product["category"] = "Autre"
                product["normalized_name"] = product["name"]
                normalized_products.append(product)
                continue

            if len(entries) == 1:
                # Single product (no split)
                product["category"] = entries[0].get("category", "Autre")
                product["normalized_name"] = entries[0].get("normalized_name", product["name"])
                normalized_products.append(product)
            else:
                # Split: duplicate product for each entry
                total_splits += 1
                original_name = product["name"]
                for entry in entries:
                    split_product = dict(product)
                    split_product["name"] = entry.get("normalized_name", original_name)
                    split_product["normalized_name"] = entry.get("normalized_name", original_name)
                    split_product["category"] = entry.get("category", "Autre")
                    split_product["_split_from"] = original_name
                    normalized_products.append(split_product)

    # Local post-processing: add comparable_name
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


def scan_files(output_dir, normalized_dir, retailer_filter=None, force=False):
    """Scan for files that need normalization."""
    work = []
    for f in sorted(output_dir.glob("*.json")):
        # Parse retailer from filename
        parts = f.stem.split("_")
        if len(parts) < 2:
            continue
        retailer = parts[0]

        if retailer_filter and retailer != retailer_filter:
            continue

        normalized_path = normalized_dir / f"{f.stem}_normalized.json"

        if force or not is_normalized(normalized_path):
            work.append((f, normalized_path))

    return work


def reprocess_local(retailer_filter=None):
    """Re-run local post-processing on existing normalized files (no LLM calls)."""
    print("=" * 60)
    print("  LOCAL REPROCESSING (no API calls)")
    print("=" * 60)
    print()

    # Collect ALL products across all files for global fuzzy grouping
    files = sorted(NORMALIZED_DIR.glob("*_normalized.json"))
    if retailer_filter:
        files = [f for f in files if f.stem.startswith(retailer_filter + "_")]

    print(f"Files to reprocess: {len(files)}")

    all_products = []
    file_data = []
    for f in files:
        data = json.loads(f.read_text())
        products = data.get("products", [])
        file_data.append((f, data, products))
        all_products.extend(products)

    print(f"Total products: {len(all_products)}")
    print()

    # Build global fuzzy groups across ALL products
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

    # Quick stats
    from collections import defaultdict as dd
    prices = dd(set)
    for p in all_products:
        if p.get('price') and p.get('comparable_name'):
            prices[p['comparable_name']].add(p.get('retailer', ''))
    matched_4 = sum(1 for v in prices.values() if len(v) >= 4)
    matched_6 = sum(1 for v in prices.values() if len(v) >= 6)
    print(f"Products at 4+ retailers: {matched_4} (was 362 with normalized_name)")
    print(f"Products at 6 retailers: {matched_6}")
    print()


def main():
    parser = argparse.ArgumentParser(
        description="Normalize extracted flyer products (category + normalized_name)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dry-run", action="store_true", help="Show what would be processed")
    parser.add_argument("--retailer", type=str, help="Only process this retailer")
    parser.add_argument("--force", action="store_true", help="Force re-normalize even if already done")
    parser.add_argument("--concurrency", type=int, default=4, help="Number of files to process in parallel (default: 4)")
    parser.add_argument("--reprocess", action="store_true",
                        help="Re-run local post-processing only (no LLM calls). "
                             "Updates comparable_name on existing normalized files.")
    parser.add_argument("--model", type=str, default="gpt-5.2",
                        help="OpenAI model to use (default: gpt-5.2). "
                             "Cheaper options: gpt-4.1-mini, gpt-4o-mini, gpt-4.1-nano")

    args = parser.parse_args()

    # Set global model
    global NORMALIZATION_MODEL
    NORMALIZATION_MODEL = args.model

    # Handle --reprocess mode (local only, no API calls)
    if args.reprocess:
        reprocess_local(args.retailer)
        return

    print("=" * 60)
    print(f"  PRODUCT NORMALIZATION (model: {NORMALIZATION_MODEL})")
    print("=" * 60)
    print()

    # Ensure directories exist
    NORMALIZED_DIR.mkdir(parents=True, exist_ok=True)

    # Scan
    work = scan_files(OUTPUT_DIR, NORMALIZED_DIR, args.retailer, args.force)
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

    # Process files with concurrency
    start_time = time.time()
    progress_lock = threading.Lock()
    progress = {"files": 0, "products": 0, "splits": 0, "api_calls": 0}

    def process_one(item):
        input_path, output_path = item
        print(f"  >> START: {input_path.name}")
        n_products, n_splits, n_calls = normalize_file(input_path, output_path)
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


if __name__ == "__main__":
    main()
