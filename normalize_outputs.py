#!/usr/bin/env python3
"""
Product normalization pipeline.

Reads extracted flyer JSON files from data/output/, enriches each product with:
- category: French supermarket category from a predefined list
- normalized_name: generic name for cross-retailer price comparison

Multi-product entries (e.g., "Avocats ou oranges") are split into separate
product entries by the LLM when they represent truly different products.

Uses Mistral Large for LLM normalization, plus extensive local post-processing:
brand stripping, de-generalization, singularization, fuzzy grouping, unit prices,
recategorization, and deduplication.

Usage:
    python3 normalize_outputs.py              # Normalize all missing files
    python3 normalize_outputs.py --dry-run    # Show what would be processed
    python3 normalize_outputs.py --force      # Force re-normalize
    python3 normalize_outputs.py --reprocess  # Re-run local post-processing only (no API)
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

MISTRAL_MODEL = "mistral-large-2512"
MISTRAL_BATCH_SIZE = 30  # Smaller batches to avoid JSON truncation

# Feature flags
ENABLE_SINGULARIZATION = True


# ---------------------------------------------------------------------------
# JSON parsing utility
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Local post-processing: comparable_name (no LLM, free, deterministic)
# ---------------------------------------------------------------------------

def strip_accents(s):
    """Remove accents but keep base characters (é→e, ô→o, etc.)."""
    nfkd = unicodedata.normalize('NFKD', s)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


# ---------------------------------------------------------------------------
# Root-product extraction: reduces product names to their core product type
# for maximum cross-retailer matching. Acts as a taxonomy level between
# category and specific product.
#
# Compound nouns checked first (longest match wins), then single root words.
# ---------------------------------------------------------------------------

# Compound product nouns — products whose identity requires 2+ words.
# Checked as prefix match against the brand-stripped name (longest first).
COMPOUND_PRODUCTS = [
    # Dairy compounds
    "beurre d'arachide", "beurre de noix", "creme glacee", "creme sure",
    "fromage a la creme", "fromage cottage", "lait au chocolat",
    "lait de poule",
    # Meat compounds
    "boeuf hache", "porc hache", "veau hache", "dinde hachee",
    "poulet hache", "agneau hache",
    "poitrine de poulet", "cuisse de poulet", "haut de cuisse de poulet",
    "aile de poulet", "pilon de poulet",
    "poitrine de dinde", "cuisse de dinde",
    "filet de porc", "cote de porc", "longe de porc",
    "filet mignon", "bifteck",
    # Seafood compounds
    "filet de saumon", "filet de sole", "filet de tilapia",
    "filet de morue", "filet de truite",
    "fruit de mer", "crevette",
    # Produce compounds
    "pomme de terre", "patate douce",
    # Household compounds
    "papier hygienique", "essuie-tout", "papier mouchoir",
    "sac a ordure", "sac a poubelle",
    "detergent a lessive", "detergent a vaisselle",
    "detergent pour lave-vaisselle",
    "assouplissant textile", "assouplisseur de tissu",
    # Bakery compounds
    "creme patissiere", "pate feuilletee", "pate a tarte",
    # Oil compounds
    "huile d'olive", "huile de canola", "huile vegetale",
    # Beverage compounds
    "boisson gazeuse", "boisson energisante", "boisson energetique",
    "the glace",
    # Coffee compounds
    "capsule de cafe",
    # Mix / prepared compounds
    "melange a soupe", "melange a muffin", "melange a sauce",
    "melange a gateau", "melange a crepe", "melange a pancake",
    # Dairy compounds
    "boisson d'avoine", "boisson de soya", "boisson d'amande",
    # Additional meat compounds
    "cote de dos de porc",
    # Nut butter compounds (distinct from dairy butter)
    "beurre d'amande",
    # Dairy alternatives
    "lait de coco",
    # Prepared/pantry compounds
    "macaroni au fromage",
    "creme de champignon", "creme de brocoli", "creme de tomate",
    "creme de legume", "creme de poireaux",
    "noix de cajou", "noix de coco", "noix de grenoble",
    "pomme de cajou",
    # Household compounds
    "serviette de table",
    "ecran solaire",
    # Health
    "solution de detartrage",
]
# Sort longest-first for prefix matching
COMPOUND_PRODUCTS.sort(key=len, reverse=True)
# Pre-process: (match_form, display_form) — match_form has apostrophes→spaces for
# robust matching, display_form keeps apostrophes for proper display in the app.
_COMPOUND_PRODUCTS_NORMALIZED = [
    (strip_accents(c.lower()).replace("'", " ").replace("\u2019", " "),
     strip_accents(c.lower()))
    for c in COMPOUND_PRODUCTS
]

# Single root words — when no compound matches, use the first word if it's
# a known product root. This handles "yogourt grec" → "yogourt", etc.
PRODUCT_ROOTS = {
    # Dairy
    "yogourt", "fromage", "lait", "beurre", "creme", "margarine", "kefir",
    # Meat
    "poulet", "porc", "boeuf", "veau", "agneau", "dinde", "dindon",
    "saucisse", "bacon", "jambon", "steak", "roti",
    # Seafood
    "saumon", "crevette", "thon", "morue", "tilapia", "truite",
    "sardine", "homard", "crabe", "petoncle", "calmar", "pangasius",
    "sole", "moule",
    # Fruits & vegetables
    "pomme", "banane", "orange", "citron", "fraise", "bleuet", "framboise",
    "raisin", "mangue", "ananas", "melon", "avocat", "kiwi", "poire",
    "peche", "cerise", "canneberge", "lime", "pamplemousse", "clementine",
    "mandarine", "litchi", "grenade", "figue", "datte", "olive",
    "tomate", "oignon", "ail", "poivron", "concombre", "carotte",
    "brocoli", "chou", "laitue", "celeri", "champignon", "courgette",
    "aubergine", "epinard", "haricot", "pois", "mais", "radis",
    "betterave", "navet", "artichaut", "asperge", "fenouil", "persil",
    "coriandre", "basilic", "menthe", "ciboulette", "echalote",
    "cantaloup", "nectarine", "abricot", "rutabaga", "pitahaya",
    "pomelo", "mure", "chou-fleur",
    "legume", "fruit", "salade", "legumineuse",
    # Bakery
    "pain", "bagel", "croissant", "muffin", "brioche", "beignet", "crouton", "toast",
    "gateau", "tarte", "baguette", "tortilla", "pita", "naan",
    # Pantry / pasta
    "pate", "riz", "cereale", "soupe", "sauce", "bouillon", "nouille",
    "conserve", "confiture", "miel", "sirop", "vinaigre", "moutarde",
    "ketchup", "mayonnaise", "vinaigrette",
    "sucre", "farine", "huile", "sel",
    "macaroni", "spaghetti", "lasagne", "penne", "fusilli", "rotini", "tortellini",
    "puree", "coulis", "gelee", "compote",
    "galette", "barre", "granola",
    # Deli / prepared
    "hummus", "cretons", "tzatziki", "guacamole",
    "trempette", "tartinade", "bologne", "charcuterie",
    "friandise", "gaufre", "potage",
    # Snacks
    "croustille", "biscuit", "craquelin", "chocolat", "bonbon",
    "gomme", "noix", "amande", "arachide", "pistache",
    # Beverages
    "jus", "nectar", "eau", "cafe", "the", "tisane",
    "biere", "vin", "cidre", "kombucha",
    "pepsi", "coca-cola", "sprite", "7up",
    # Frozen
    "pizza", "frite", "croquette", "burrito",
    # Household
    "detergent", "nettoyant", "desinfectant", "javellisant", "detachant", "lessive",
    "lingette", "savon", "shampoing", "dentifrice",
    "deodorant", "rasoir", "mouchoir", "serviette",
    # Baby
    "couche",
    # Eggs
    "oeuf",
    # Pet
    "nourriture",
    # Other common
    "capsule", "sachet", "repas",
}

# Brand-to-root mapping: when a brand IS the entire product name (e.g., "Heineken"),
# after brand stripping the name is empty. This map tells us the product type.
BRAND_ROOT_MAP = {
    # Beer brands → biere
    "heineken": "biere", "budweiser": "biere", "corona": "biere",
    "coors": "biere", "miller": "biere", "stella artois": "biere",
    "michelob": "biere", "molson": "biere", "labatt": "biere",
    "sleeman": "biere", "moosehead": "biere", "guinness": "biere",
    "pabst": "biere", "sapporo": "biere", "smirnoff": "biere",
    "kronenbourg": "biere", "archibald": "biere", "unibroue": "biere",
    "modelo": "biere", "sol": "biere", "boreale": "biere",
    "brasseur de montreal": "biere", "alexander keith": "biere",
    "rickard's": "biere", "rickards": "biere",
    # Seltzers → biere (alcoholic beverages)
    "white claw": "biere", "coors seltzer": "biere",
    "twisted tea": "biere", "palm bay": "biere",
    "mikes hard": "biere", "mike's hard": "biere",
    # Soda brands → boisson gazeuse
    "canada dry": "boisson gazeuse", "coke": "boisson gazeuse",
}

# Patterns to strip BEFORE root extraction (clean up noise)
STRIP_PATTERNS = [
    # Parenthetical content
    r'\s*\([^)]*\)\s*',
    # Trailing numbers
    r'\s+\d+\s*$',
    # Percentages
    r'\b\d+([.,]\d+)?%\b',
]
STRIP_RE = [re.compile(p, re.IGNORECASE) for p in STRIP_PATTERNS]

# Pairs that SequenceMatcher scores >= 0.85 but are NOT the same product.
CONFUSABLE_BLACKLIST = {
    frozenset(("cuisse de poulet", "saucisse de poulet")),
    frozenset(("bavette", "boulette")),
    frozenset(("veau", "agneau")),
    frozenset(("bavette de boeuf", "boulette de boeuf")),
    frozenset(("cuisse de dinde", "saucisse de dinde")),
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


# ---------------------------------------------------------------------------
# Non-product / hallucination filtering
# ---------------------------------------------------------------------------

# Non-product entries: loyalty points, contests, coupons
_NON_PRODUCT_RE = [
    re.compile(r'\bpoints?\b.*\b(valeur|prime|moi)\b', re.IGNORECASE),
    re.compile(r'\b(concours|contest)\b', re.IGNORECASE),
    re.compile(r'\bcoupons?\b.*\b(appli|points?)\b', re.IGNORECASE),
]

# Generic category descriptions fabricated by VLMs on infographic/promotional pages.
# These patterns are specific enough to avoid false positives on real products like
# "Produit de fromage à la crème Philadelphia" or "Produits surgelés Irrésistible".
_GENERIC_CATEGORY_RE = [
    re.compile(r'^produits?\s+de\s+nettoyage$', re.IGNORECASE),
    re.compile(r'^produits?\s+d[\'\u2019]hygi[eè]ne', re.IGNORECASE),
    re.compile(r'^produits?\s+pour\s+b[eé]b[eé]s?$', re.IGNORECASE),
    re.compile(r'^produits?\s+surgel[eé]s?$', re.IGNORECASE),
    re.compile(r'^produits?\s+de\s+boulangerie(\s+surgel[eé]s?)?$', re.IGNORECASE),
    re.compile(r'^nourriture pour animaux$', re.IGNORECASE),
    re.compile(r'^(l[eé]gumes|fruits)\s+de\s+saison', re.IGNORECASE),
    re.compile(r'^viandes?\s+surgel[eé]e?s?$', re.IGNORECASE),
    re.compile(r'^plats?\s+pr[eé]par[eé]s?\s+surgel[eé]s?$', re.IGNORECASE),
    # Additional Metro page 5 hallucination patterns
    re.compile(r'^conserves?\s+de\s+(l[eé]gumes?|fruits?)$', re.IGNORECASE),
    re.compile(r'^jus\s+de\s+fruits?$', re.IGNORECASE),
    re.compile(r'^boissons?\s+gazeuses?$', re.IGNORECASE),
    re.compile(r'^eau\s+en\s+bouteilles?$', re.IGNORECASE),
    re.compile(r'^(chips?|croustilles?)\s+(et|ou)\s+(croustilles?|chips?)$', re.IGNORECASE),
    re.compile(r'^(chocolats?|bonbons?)\s+(et|ou)\s+(bonbons?|chocolats?)$', re.IGNORECASE),
    re.compile(r'^(glaces?|sorbets?)\s+(et|ou)\s+(sorbets?|glaces?)$', re.IGNORECASE),
    re.compile(r'^biscuits?\s+sucr[eé]e?s?\s+(et|ou)\s+sal[eé]e?s?$', re.IGNORECASE),
    re.compile(r'^[eé]pices?\s+et\s+assaisonnements?$', re.IGNORECASE),
    re.compile(r'^c[eé]r[eé]ales?\s+froides?$', re.IGNORECASE),
    re.compile(r'^huiles?\s+v[eé]g[eé]tales?$', re.IGNORECASE),
    re.compile(r'^vinaigres?$', re.IGNORECASE),
    re.compile(r'^condiments?$', re.IGNORECASE),
    re.compile(r'^sauces?\s+tomates?$', re.IGNORECASE),
    re.compile(r'^soupes?\s+en\s+conserve$', re.IGNORECASE),
    re.compile(r'^fromages?\s+fins?$', re.IGNORECASE),
]

# Maximum plausible price for a single grocery item
_MAX_GROCERY_PRICE = 500


def is_non_product(product):
    """Return True if a product entry is not a real product (loyalty points, contests, etc.)."""
    name = product.get("name", "")
    price = product.get("price")

    # Non-product entries (loyalty points, contests, coupons)
    for pat in _NON_PRODUCT_RE:
        if pat.search(name):
            return True

    # Generic category descriptions fabricated by VLM hallucination
    for pat in _GENERIC_CATEGORY_RE:
        if pat.search(name):
            return True

    # Price ceiling — no single grocery item costs this much
    if price is not None and price > _MAX_GROCERY_PRICE:
        return True

    return False


def filter_non_products(products):
    """Remove non-product entries (loyalty points, contests, hallucinated categories).

    Returns (filtered_products, n_removed).
    """
    filtered = []
    removed = []
    for p in products:
        if is_non_product(p):
            removed.append(p)
        else:
            filtered.append(p)
    return filtered, len(removed)


def make_comparable(name):
    """Reduce a product name to its root product type for maximum matching.

    Acts as a taxonomy level: "Yogourt grec 2% Liberté" → "yogourt",
    "Pain blanc Villaggio" → "pain", "Bière Molson Export" → "biere".
    Brands, subtypes, descriptors, and modifiers are all stripped.
    """
    original = name.lower().strip()
    original = strip_accents(original)
    original = original.replace('œ', 'oe').replace('Œ', 'Oe').replace('æ', 'ae').replace('Æ', 'Ae')
    original = original.replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')
    result = original

    # Strip ALL brands
    for brand_lower, _ in _brand_patterns:
        if brand_lower in result:
            result = re.sub(r'\b' + re.escape(brand_lower) + r"(?:'s)?\b", '', result)
    for kept in sorted(BRANDS_TO_KEEP, key=len, reverse=True):
        if kept in result:
            result = re.sub(r'\b' + re.escape(kept) + r"(?:'s)?\b", '', result)
    result = re.sub(r'\s+', ' ', result).strip()

    # Strip noise patterns (parentheticals, percentages, trailing numbers)
    for pattern in STRIP_RE:
        result = pattern.sub('', result)
    result = re.sub(r'\s+', ' ', result).strip()

    # If brand stripping emptied the name, check if the brand maps to a root
    if not result:
        for brand_key, root in BRAND_ROOT_MAP.items():
            if re.search(r'\b' + re.escape(brand_key) + r'\b', original):
                return root
        return original

    # Try compound product match first (longest prefix wins)
    # Normalize apostrophes for matching (d'amande vs d amande)
    result_for_compound = result.replace("'", " ").replace("\u2019", " ")
    result_for_compound = re.sub(r'\s+', ' ', result_for_compound).strip()
    for compound_match, compound_display in _COMPOUND_PRODUCTS_NORMALIZED:
        if result_for_compound.startswith(compound_match):
            return compound_display  # return with apostrophes preserved

    # Try single root word match (any word, first match wins)
    # Also try singularized form for plural words (nouilles → nouille)
    words = result.split() if result else []
    for word in words:
        if word in PRODUCT_ROOTS:
            return word
        singular = singularize_french(word).lower()
        if singular != word and singular in PRODUCT_ROOTS:
            return singular

    # No known root — check if original had a brand that maps to a product type
    for brand_key, root in BRAND_ROOT_MAP.items():
        if re.search(r'\b' + re.escape(brand_key) + r'\b', original):
            return root

    # Fallback: return the cleaned result as-is
    return result


def build_fuzzy_groups(products):
    """Group products by category, then fuzzy-match within each category.

    Returns a dict mapping (category, comparable_raw) -> canonical_comparable.
    """
    by_category = defaultdict(list)
    for p in products:
        cat = p.get('category', 'Autre')
        comp = make_comparable(p.get('normalized_name', p.get('name', '')))
        by_category[cat].append(comp)

    canonical_map = {}
    for cat, names in by_category.items():
        freq = Counter(names)
        unique_names = list(freq.keys())
        unique_names.sort(key=lambda n: -freq[n])

        group_of = {}
        for name in unique_names:
            if name in group_of:
                continue
            group_of[name] = name
            for other in unique_names:
                if other in group_of:
                    continue
                if SequenceMatcher(None, name, other).ratio() >= 0.90:
                    if frozenset((name, other)) in CONFUSABLE_BLACKLIST:
                        continue
                    group_of[other] = name

        for name, canon in group_of.items():
            canonical_map[(cat, name)] = canon

    return canonical_map


def post_process_names(products):
    """Add comparable_name field via local processing (no LLM calls)."""
    canonical_map = build_fuzzy_groups(products)
    for p in products:
        cat = p.get('category', 'Autre')
        raw_comparable = make_comparable(p.get('normalized_name', p.get('name', '')))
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
        for p in products:
            if "category" not in p or "normalized_name" not in p:
                return False
        return True
    except Exception:
        return False


def scan_files(output_dir, normalized_dir, retailer_filter=None, force=False):
    """Scan for files that need normalization."""
    work = []
    for f in sorted(output_dir.glob("*.json")):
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


# ---------------------------------------------------------------------------
# French singularization — deterministic, rule-based
# ---------------------------------------------------------------------------

# Words that are invariable (same singular/plural)
INVARIABLE_WORDS = {
    "ananas", "mais", "maïs", "radis", "brebis", "souris", "perdrix",
    "noix", "voix", "croix", "bras", "dos", "jus", "pus", "abus",
    "repas", "bois", "mois", "pois", "choix", "riz", "nez", "fils",
    "os", "us", "anis", "biscottis", "hummus", "couscous", "houmous",
    "granolas",  # keep as-is (common product name)
    # Inherently plural food words
    "pâtes", "pates", "lentilles", "rillettes", "épinards", "epinards",
    "grains", "céréales", "cereales", "frites", "croustilles",
    "biscuits", "craquelins", "chips", "flocons",
}

def singularize_french(word):
    """Singularize a French word (last word only for compound names).

    Rules applied in order:
    1. Invariable words → unchanged
    2. -eaux → -eau (gâteaux → gâteau)
    3. -aux → -al (journaux → journal), with exceptions
    4. -es → -e (oranges → orange) when len > 4
    5. -s removal (avocats → avocat), excluding -ss, -us, -is, -os endings
    """
    if not word or len(word) < 2:
        return word

    low = word.lower()

    # Check invariable list
    if low in INVARIABLE_WORDS:
        return word

    # -eaux → -eau (gâteaux → gâteau, morceaux → morceau)
    if low.endswith("eaux"):
        return word[:-1]  # remove trailing 'x'

    # -aux → -al (but NOT chaux, faux, taux)
    AUX_EXCEPTIONS = {"chaux", "faux", "taux", "noyaux"}
    if low.endswith("aux") and low not in AUX_EXCEPTIONS:
        return word[:-2] + "l"  # journaux → journal

    # -es → -e (oranges → orange, tomates → tomate)
    # But NOT for short words or words ending in -ses, -tes where root is < 3 chars
    if low.endswith("es") and len(low) > 4:
        return word[:-1]  # remove trailing 's'

    # Generic -s removal
    if low.endswith("s") and not low.endswith(("ss", "us", "is", "os")):
        return word[:-1]

    return word


def singularize_product_name(name):
    """Singularize the last word of a product name (French noun head)."""
    if not name:
        return name
    parts = name.split()
    if not parts:
        return name
    parts[-1] = singularize_french(parts[-1])
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Local de-generalization — enriches over-generic normalized names using
# subtype info extracted from the original product name.
# ---------------------------------------------------------------------------

# Map of over-generic comparable_names → extraction patterns to find subtypes
# Each entry: (generic_name, [(pattern_in_original, subtype_suffix)])
# The pattern is searched in the ORIGINAL product name (case-insensitive)
DEGENERALIZE_RULES = {
    'soupe': [
        (r'\bpoulet\b.*\bnouille', 'poulet et nouille'),
        (r'\btomate\b', 'tomate'),
        (r'\bminestrone\b', 'minestrone'),
        (r'\blégumes?\b', 'legume'),
        (r'\bbrocoli\b', 'brocoli'),
        (r'\boignon\b', 'oignon'),
        (r'\bpois\b', 'pois'),
        (r'\bcrème\b.*\b(champignon|brocoli|poulet)', 'creme'),
        (r'\bcondensée?\b', 'condensee'),
        (r'\bwon\s*ton\b', 'wonton'),
        (r'\bpho\b', 'pho'),
    ],
    'lait': [
        (r'\b3[\.,]25\s*%', '3.25%'),
        (r'\b2\s*%', '2%'),
        (r'\b1\s*%', '1%'),
        (r'\bécrémé\b|\b0\s*%', 'ecreme'),
        (r'\bchocolat\b', 'au chocolat'),
        (r'\bsans lactose\b', 'sans lactose'),
        (r'\bfiltré\b', 'filtre'),
        (r'\bavoine\b', 'avoine'),
        (r'\bamande\b', 'amande'),
        (r'\bsoja\b', 'soja'),
    ],
    'croustille': [
        (r"\bLay'?s\b", "Lay's"),
        (r"\bMiss Vickie'?s\b", "Miss Vickie's"),
        (r'\bDoritos?\b', 'Doritos'),
        (r'\bTostitos?\b', 'Tostitos'),
        (r'\bPringles?\b', 'Pringles'),
        (r'\bRuffles?\b', 'Ruffles'),
        (r'\bKettle\b', 'Kettle'),
        (r'\bCape Cod\b', 'Cape Cod'),
        (r'\bTerra\b', 'Terra'),
        (r'\bSun Chips?\b', 'Sun Chips'),
    ],
    'cereale': [
        (r'\bCheerios?\b', 'Cheerios'),
        (r'\bFrosted Flakes?\b', 'Frosted Flakes'),
        (r'\bSpecial K\b', 'Special K'),
        (r'\bShreddies?\b', 'Shreddies'),
        (r'\bMini[- ]Wheats?\b', 'Mini-Wheats'),
        (r'\bRaisin Bran\b', 'Raisin Bran'),
        (r'\bFroot Loops?\b', 'Froot Loops'),
        (r'\bVector\b', 'Vector'),
        (r'\bLife\b', 'Life'),
        (r'\bgranola\b', 'granola'),
        (r'\bgruau\b', 'gruau'),
        (r'\bavoine\b', 'avoine'),
    ],
    'biscuit': [
        (r'\bOreo\b', 'Oreo'),
        (r'\bChristie\b', 'Christie'),
        (r'\bDare\b', 'Dare'),
        (r'\bVoortman\b', 'Voortman'),
        (r'\bLeclerc\b', 'Leclerc'),
        (r'\bfig\b|Fig', 'figue'),
        (r'\bsocial\b', 'Social Tea'),
    ],
    'pizza': [
        (r'\bDelissio\b', 'surgelee'),
        (r'\bMcCain\b', 'surgelee'),
        (r'\bDr\.?\s*Oetker\b', 'surgelee'),
        (r'\bgarni', 'garnie'),
        (r'\bpepperoni\b', 'pepperoni'),
        (r'\bfromage\b', 'fromage'),
        (r'\bhawaïenne?\b|hawaienne', 'hawaienne'),
    ],
    'fromage': [
        (r'\bcheddar\b', 'cheddar'),
        (r'\bmozzarella\b', 'mozzarella'),
        (r'\bbrie\b', 'brie'),
        (r'\bfeta\b', 'feta'),
        (r'\bricotta\b', 'ricotta'),
        (r'\bparmesan\b', 'parmesan'),
        (r'\bgouda\b', 'gouda'),
        (r'\bfondu', 'fondu'),
        (r'\bà la crème\b|cream cheese', 'à la crème'),
        (r'\ben grain', 'en grains'),
        (r'\bcamembert\b', 'camembert'),
        (r'\bsuisse\b', 'suisse'),
        (r'\bprovolone\b', 'provolone'),
        (r'\bhavarti\b', 'havarti'),
    ],
    'sauce': [
        (r'\btomate\b', 'tomate'),
        (r'\bpâtes?\b|pasta', 'pour pâtes'),
        (r'\bsoja\b|soya', 'soja'),
        (r'\bbarbecue\b|bbq', 'barbecue'),
        (r'\bpiquante\b|hot sauce', 'piquante'),
        (r'\bteriyaki\b', 'teriyaki'),
        (r'\bCordon Bleu\b', 'Cordon Bleu'),
        (r'\bEsta\b', 'Esta'),
        (r'\bHP\b', 'HP'),
    ],
    'pain': [
        (r'\btranch', 'tranché'),
        (r'\bhamburg', 'hamburger'),
        (r'\bhot dog\b', 'hot dog'),
        (r'\bbrioch', 'brioché'),
        (r'\bpita\b', 'pita'),
        (r'\bnaan?\b', 'naan'),
        (r'\btortilla\b', 'tortilla'),
        (r'\bbaguette\b', 'baguette'),
        (r'\bmultigrain\b|blé entier|grains? entier', 'multigrains'),
        (r'\bblanc\b', 'blanc'),
    ],
    'pate': [
        (r'\balimentaire\b|spaghetti|penne|fusilli|macaroni|linguine|fettuccine|rigatoni|farfalle', 'alimentaire'),
        (r'\bfeuilletée?\b', 'feuilletée'),
        (r'\btarte\b', 'à tarte'),
        (r'\bpizza\b', 'à pizza'),
        (r'\bwonton\b|won ton', 'wonton'),
    ],
    'bouillon': [
        (r'\bpoulet\b', 'de poulet'),
        (r'\bboeuf\b|bœuf', 'de boeuf'),
        (r'\blégume', 'de légumes'),
        (r'\bfondue?\b', 'pour fondue'),
    ],
    'tartinade': [
        (r'\bchocolat\b|nutella|noisette', 'chocolat'),
        (r'\barachide\b|peanut', "d'arachide"),
        (r'\bfromage\b|cream cheese', 'fromage'),
        (r'\bLotus\b|Biscoff', 'Lotus Biscoff'),
    ],
    'friandise': [
        (r'\bchocolat\b', 'chocolat'),
        (r'\bcaramel\b', 'caramel'),
        (r'\bgomme\b|jujube|bonbon', 'bonbon'),
        (r'\bréglisse\b', 'réglisse'),
        (r'\bYork\b', 'York'),
        (r'\bKit Kat\b', 'Kit Kat'),
        (r'\bReese\b', "Reese's"),
    ],
    'nettoyant': [
        (r'\bcuvette\b|toilett', 'pour cuvette'),
        (r'\bvitre\b|window', 'pour vitres'),
        (r'\btout usage\b|multi', 'tout usage'),
        (r'\bplancher\b|floor', 'pour plancher'),
        (r'\bPine[- ]?Sol\b', 'Pine-Sol'),
        (r'\bHertel\b', 'Hertel'),
    ],
    'craquelin': [
        (r'\bGoldfish\b', 'Goldfish'),
        (r'\bRitz\b', 'Ritz'),
        (r'\bTriscuit\b', 'Triscuit'),
        (r'\bVinta\b', 'Vinta'),
        (r'\bBreton\b', 'Breton'),
        (r'\bWheat Thins?\b', 'Wheat Thins'),
    ],
    'jus': [
        (r'\borange', "d'orange"),
        (r'\bpomme', 'de pomme'),
        (r'\braisin', 'de raisin'),
        (r'\bcanneberge|cranberry', 'de canneberge'),
        (r'\bmangue', 'de mangue'),
        (r'\bananas', "d'ananas"),
        (r'\bpamplemousse', 'de pamplemousse'),
        (r'\bl[eé]gume|tomate', 'de légume'),
        (r'\bfruit', 'de fruit'),
        (r'\bcitron', 'de citron'),
        (r'\bp[eê]che', 'de pêche'),
        (r'\bgrenade', 'de grenade'),
    ],
    'nectar': [
        (r'\bmangue', 'de mangue'),
        (r'\bp[eê]che', 'de pêche'),
        (r'\bfruit', 'de fruit'),
        (r'\borange', "d'orange"),
    ],
    'yogourt': [
        (r'\b0[\.,]?5?\s*%', '0%'),
        (r'\b1[\.,]5?\s*%', '1%'),
        (r'\b2\s*%', '2%'),
        (r'\b3[\.,]25\s*%', '3.25%'),
        (r'\bgrec\b', 'grec'),
        (r'\bà boire\b|a boire', 'à boire'),
        (r'\bnature\b', 'nature'),
        (r'\bprobiotique\b', 'probiotique'),
        (r'\bskyr\b', 'skyr'),
        (r'\bvégétal\b|vegetal|coco|avoine|amande', 'végétal'),
        (r'\bsans lactose\b', 'sans lactose'),
        (r'\bcrémeux\b|cremeux', 'crémeux'),
        (r'\bvanille\b', 'vanille'),
        (r'\bfraise\b', 'fraise'),
        (r'\bbleuet\b|myrtille', 'bleuet'),
        (r'\bframboise\b', 'framboise'),
        (r'\bcerise\b', 'cerise'),
        (r'\bmangue\b', 'mangue'),
        (r'\bpêche\b|peche', 'pêche'),
        (r'\bfruit\b', 'aux fruits'),
    ],
}

# Pre-compile patterns
_DEGENERALIZE_COMPILED = {}
for generic, rules in DEGENERALIZE_RULES.items():
    _DEGENERALIZE_COMPILED[generic] = [(re.compile(pat, re.IGNORECASE), suffix) for pat, suffix in rules]


def degeneralize_name(normalized_name, original_name, comparable_name):
    """If normalized_name is over-generic, try to extract a subtype from original_name.

    Returns the enriched normalized_name, or the original if no improvement found.
    """
    if not comparable_name or not original_name:
        return normalized_name

    rules = _DEGENERALIZE_COMPILED.get(comparable_name)
    if not rules:
        return normalized_name

    for pattern, suffix in rules:
        if pattern.search(original_name):
            # Check if the suffix is already in the normalized name
            if suffix.lower() not in normalized_name.lower():
                return f"{normalized_name} {suffix}"

    return normalized_name


# ---------------------------------------------------------------------------
# Generic name brand enrichment — for products whose comparable_name is too
# generic to be useful (e.g. "jus", "lait", "pain"), enrich with brand info
# from the original extracted name.
# GENERIC_NAMES_NEEDING_BRAND is defined near STRIP_RE (line ~154) so that
# make_comparable() can reference it for brand preservation.
# ---------------------------------------------------------------------------


def enrich_generic_with_brand(normalized_name, original_name, comparable_after_degen):
    """If comparable_name is still generic after degeneralization,
    try to extract a brand from original_name to distinguish the product.

    For generic products, the brand IS the distinguishing info (e.g. "Jus Del Monte"
    vs "Jus Oasis" are completely different products despite both being "Jus").
    """
    if comparable_after_degen not in GENERIC_NAMES_NEEDING_BRAND:
        return normalized_name

    if not original_name:
        return normalized_name

    orig_lower = strip_accents(original_name.lower())
    # Normalize smart quotes for brand matching (U+2019 → ASCII apostrophe)
    orig_lower = orig_lower.replace('\u2019', "'").replace('\u2018', "'")
    norm_lower = strip_accents(normalized_name.lower())

    # First try: check if original has a brand from BRANDS_TO_KEEP
    for brand in BRANDS_TO_KEEP:
        if brand in orig_lower and brand not in norm_lower:
            # Capitalize brand properly from original name
            idx = orig_lower.find(brand)
            original_brand = original_name[idx:idx + len(brand)]
            return f"{normalized_name} {original_brand}"

    # Second try: check if original has a brand from BRANDS_TO_STRIP
    # For generic products, these brands serve as the only distinguishing info
    for brand_lower, pattern in _brand_patterns:
        match = pattern.search(original_name)
        if match and brand_lower not in norm_lower:
            return f"{normalized_name} {match.group().strip()}"

    return normalized_name


# ---------------------------------------------------------------------------
# Local recategorization rules — rescue products from "Autre" using keyword
# patterns matched against the original product name.
# Each rule: (compiled_regex, target_category)
# Applied in order; first match wins.
# ---------------------------------------------------------------------------
RECATEGORIZE_RULES = [
    # Animaux (pet food, litter, treats)
    (re.compile(r'\b(chien|chat|animal|animaux|litière|litiere|pet food|dog food|cat food|purina|whiskas|pedigree|iams|friskies|cesar|meow mix|fancy feast|gâterie pour (chien|chat)|nourriture pour (chien|chat)|aliment pour (chien|chat))\b', re.IGNORECASE), 'Animaux'),

    # Viandes et volailles
    (re.compile(r'\b(poulet|dinde|porc|boeuf|bœuf|veau|agneau|filet mignon|côtelette|cotelette|escalope|rôti|roti|cuisse de poulet|aile de poulet|poitrine de poulet|haut de cuisse|steak|saucisse|bacon|jambon)\b', re.IGNORECASE), 'Viandes et volailles'),

    # Poissons et fruits de mer
    (re.compile(r'\b(saumon|crevette|thon|morue|tilapia|truite|sardine|crabe|homard|pétoncle|calmars?|pangasius|aiglefin|sole|mahi)\b', re.IGNORECASE), 'Poissons et fruits de mer'),

    # Produits laitiers et oeufs
    (re.compile(r'\b(fromage|yogourt|yaourt|beurre|crème|creme|margarine|lait|oeuf|œuf|tofu|kéfir|kefir)\b', re.IGNORECASE), 'Produits laitiers et oeufs'),

    # Charcuterie et fromages
    (re.compile(r'\b(charcuterie|prosciutto|salami|pepperoni|soppressata|mortadelle|capicol)\b', re.IGNORECASE), 'Charcuterie et fromages'),

    # Boulangerie et pâtisserie
    (re.compile(r'\b(pain|bagel|croissant|muffin|brioche|beignet|donut|gâteau|gateau|tarte|pâtisserie|patisserie|baguette|tortilla|pita|naan)\b', re.IGNORECASE), 'Boulangerie et pâtisserie'),

    # Surgelés
    (re.compile(r'\b(surgelé|surgelée|surgele|surgelee|congelé|congele|frozen|pizza surgelée?|frites? surgelée?)\b', re.IGNORECASE), 'Surgelés'),

    # Conserves et prêt-à-manger
    (re.compile(r'\b(conserve|soupe|bouillon|trempette|houmous|hummus|guacamole|salsa|prêt-à-manger)\b', re.IGNORECASE), 'Conserves et prêt-à-manger'),

    # Pâtes, riz et céréales
    (re.compile(r'\b(pâtes?|pate alimentaire|spaghetti|penne|fusilli|macaroni|riz|céréale|cereale|gruau|farine|sucre|cassonade|levure|avoine|quinoa)\b', re.IGNORECASE), 'Pâtes, riz et céréales'),

    # Condiments et sauces
    (re.compile(r'\b(sauce|ketchup|moutarde|mayonnaise|vinaigre|huile d\'olive|marinée?|confiture|miel|sirop|cornichon|relish|vinaigrette)\b', re.IGNORECASE), 'Condiments et sauces'),

    # Collations et confiseries
    (re.compile(r'\b(chocolat|bonbon|friandise|barre granola|barre de céréale|croustille|chips|craquelin|noix|arachide|amande|pistache|biscuit|barre protéinée?|gomme|jujube|réglisse)\b', re.IGNORECASE), 'Collations et confiseries'),

    # Boissons
    (re.compile(r'\b(jus|eau |boisson|café|cafe|thé|the\b|kombucha|smoothie|limonade|soda|cola|pepsi|coca)\b', re.IGNORECASE), 'Boissons'),

    # Produits ménagers
    (re.compile(r'\b(nettoyant|détergent|detergent|lessive|savon à vaisselle|éponge|essuie-tout|papier hygiénique|papier toilette|sac à ordure|désodorisant|javellisant|assouplissant|lingette)\b', re.IGNORECASE), 'Produits ménagers'),

    # Soins personnels et santé
    (re.compile(r'\b(shampo|dentifrice|déodorant|deodorant|rasoir|couche|diaper|bébé|bebe|nourrisson|baby|savon|lotion|crème solaire|vitamines?|médicament|bandage|pansement)\b', re.IGNORECASE), 'Soins personnels et santé'),

    # Fruits et légumes (catch remaining produce)
    (re.compile(r'\b(pomme de terre|patate|oignon|carotte|tomate|laitue|salade|brocoli|chou-fleur|concombre|poivron|courgette|aubergine|champignon|épinard|céleri|avocat|banane|orange|citron|pomme|poire|fraise|framboise|bleuet|raisin|melon|ananas|mangue|kiwi|clémentine)\b', re.IGNORECASE), 'Fruits et légumes'),
]


# Map invalid LLM-generated categories to the correct valid category
CATEGORY_FIXES = {
    'Prêt-à-manger': 'Conserves et prêt-à-manger',
    'Pret-a-manger': 'Conserves et prêt-à-manger',
    'Épicerie': 'Pâtes, riz et céréales',
    'Epicerie': 'Pâtes, riz et céréales',
    'Café et thé': 'Boissons',
    'Bébé': 'Soins personnels et santé',
    'Produits pour bébé': 'Soins personnels et santé',
}


def recategorize_autre(products):
    """Reassign products from 'Autre' to correct categories using keyword rules.

    Also fixes invalid categories generated by the LLM (e.g., 'Prêt-à-manger' → 'Conserves et prêt-à-manger').
    Only keyword rules apply to products currently in 'Autre'. Returns the count of recategorized products.
    """
    n_recat = 0
    recat_counts = Counter()

    # First pass: fix invalid LLM categories
    n_fixed = 0
    for p in products:
        cat = p.get('category', '')
        if cat in CATEGORY_FIXES:
            p['category'] = CATEGORY_FIXES[cat]
            n_fixed += 1

    # Second pass: recategorize Autre using keyword rules
    for p in products:
        if p.get('category') != 'Autre':
            continue
        # Check original name (most complete info) and normalized_name
        original = p.get('name', '') or ''
        normalized = p.get('normalized_name', '') or ''
        text = f"{original} {normalized}"
        for pattern, target_cat in RECATEGORIZE_RULES:
            if pattern.search(text):
                p['category'] = target_cat
                recat_counts[target_cat] += 1
                n_recat += 1
                break

    if n_fixed:
        print(f"Invalid categories fixed: {n_fixed}")
    return n_recat, recat_counts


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
    "Liberte", "Lactantia", "St-Hubert", "Lafleur", "Saputo",
    "Dare", "Olymel", "Quaker",
    "Kim Phat", "Heinz", "Famille Fontaine", "Maple Leaf", "Campbell's",
    "Campbells", "General Mills", "Blue Dragon", "Catelli", "Primo",
    "Clover Leaf", "Oikos", "Olympic", "Activia",
    "Starbucks", "Gatorade", "CLIF", "Clif", "Orville Redenbacher",
    "McCafé", "McCafe", "Häagen-Dazs", "Haagen-Dazs", "Lay's", "Lays",
    "Isabelle Huot",
    "Bodyarmor", "Core Power", "Hertel", "La Parisienne", "Buldak",
    "Balocco", "Aurora", "Puck", "Montellier",
    # Additional brands from analysis
    "Cedar", "Phoenicia", "Adonis", "Al Rif", "Al'ard",
    "Beatrice", "Ben's Original", "Bens Original", "Betty Crocker",
    "Burnbrae", "Cavendish", "Coaticook", "Danone",
    "Dettol", "Downy", "Dawn", "Fantino & Mondello",
    "Frito-Lay", "Frito Lay", "Grace", "Habitant",
    "Hellmann's", "Hellmanns", "Hidden Valley", "Highline", "Hershey's",
    "Hersheys", "Irresistibles", "Janes", "Knorr", "Kraft Dinner",
    "La Cage", "Lantic", "Lesters", "Lipton", "Maxwell House",
    "McCain", "Natrel", "Nature's Path",
    "Natures Path", "Neilson", "Nielsen",
    "Old El Paso", "Olivieri", "Parmalat", "Pepperidge Farm",
    "Philadelphia", "Pillsbury", "Planters", "Post",
    "President's Choice", "Presidents Choice", "Redpath", "Robin Hood",
    "Schneiders", "Sealtest", "Sensations", "Smucker's", "Smuckers",
    "Swanson", "Swiss Chalet", "Tang", "Tetley", "Tim Hortons",
    "Tostitos", "Unico", "VH", "Voortman",
    "Weston", "Yoplait",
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
    # Beer / alcohol brands
    "Coors", "Coors Light", "Bud Light", "Budweiser", "Stella Artois",
    "Corona", "Corona Extra", "Michelob Ultra", "Michelob", "Miller Lite",
    "Miller", "Heineken", "Heineken Silver", "Molson", "Molson Canadian",
    "Molson Export", "Labatt", "Labatt Blue", "Sleeman", "Sleeman Clear",
    "Moosehead", "Alexander Keith", "Keith's", "Boreale", "Boréale",
    "Rickard's", "Rickards", "Sapporo", "Guinness", "Pabst",
    "Brasseur de Montreal", "Brasseur de Montréal",
    "Smirnoff", "White Claw", "Coors Seltzer", "Twisted Tea",
    "Mikes Hard", "Mike's Hard", "Palm Bay",
    "Archibald", "Unibroue", "Modelo", "Kronenbourg", "Sol",
    "Fontaine Santé", "Fontaine Sante",
    # Frozen brands
    "Arctic Gardens", "Arctic Garden",
    # Flour / sugar brands
    "Five Roses", "Five Rose",
    # Deli brands
    "Norel",
    # Coffee brands
    "Van Houtte", "Starbucks", "Tim Horton", "Folgers", "Nescafé", "Nescafe",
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
    # Bread brands — keep to distinguish bread products
    "pom", "villaggio", "dempster's", "dempsters", "st-méthode", "st-methode",
    "country harvest", "première moisson", "premiere moisson", "wonder", "bon matin",
    # Juice/nectar brands — keep to distinguish juice products
    "tropicana", "minute maid", "del monte", "oasis", "mott's", "motts",
    "nestlé", "nestle", "sunrype", "greenhouse",
    # Yogurt brands — keep to distinguish yogurt products
    "liberté", "liberte", "danone", "oikos", "activia", "iögo", "iogo",
    "olympic", "yoplait", "riviera", "danino", "danactive", "skyr",
    # Snack/pastry brands — keep to distinguish generic categories
    "hostess", "vachon", "crispers",
    # Additional bread brands
    "d'italiano", "boulangerie ace",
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

3. Donner un "normalized_name" DESCRIPTIF pour l'affichage aux utilisateurs.

RÈGLES POUR LE NOM NORMALISÉ:

a) GARDE le maximum de détails — marque, format, descripteurs:
   - "Tisane en sachet Celestial" → "Tisane en sachet Celestial"
   - "Détergent à lessive liquide Tide" → "Détergent à lessive liquide Tide"
   - "Fromage cheddar Black Diamond" → "Fromage cheddar Black Diamond"
   - "Papier hygiénique Charmin Ultra Doux" → "Papier hygiénique Charmin Ultra Doux"

b) RETIRE SEULEMENT: taille/poids (675g, 1L, 500ml), origines (du Québec), marketing redondant (premium, sélection du chef)

c) SINGULIER français: "Avocat" pas "Avocats"

d) Structure cohérente: [Produit] [Sous-type] [Descripteur] [Marque]

e) GARDE OBLIGATOIREMENT ces attributs qui distinguent des produits différents:
   - Sous-type de produit: "Yogourt grec" ≠ "Yogourt à boire" ≠ "Yogourt nature"
   - Type de fromage: "Fromage cheddar" ≠ "Fromage brie" ≠ "Fromage à la crème" ≠ "Fromage mozzarella"
   - Coupe de viande: "Poitrine de poulet" ≠ "Cuisse de poulet" ≠ "Aile de poulet"
   - Pourcentage de gras: "Lait 2%" ≠ "Lait 3.25%", "Boeuf haché maigre" ≠ "Boeuf haché mi-maigre"
   - Variété de fruit/légume: "Pomme Gala" ≠ "Pomme Honeycrisp"
   - Préparation: "haché", "fumé", "surgelé", "cru", "cuit", "pané"
   - Type de café: "Café moulu" ≠ "Café en grains" ≠ "Capsule de café"
   - Type de pain: "Pain blanc" ≠ "Pain de blé entier" ≠ "Pain hamburger"

   ATTENTION: NE JAMAIS normaliser à juste "Yogourt", "Fromage", "Soupe", "Croustille", "Céréale", "Pain", "Pâte", "Pizza", "Lait" ou "Jus" sans sous-type.

EXEMPLES:
   "Tisane en sachet Celestial" → "Tisane en sachet Celestial"
   "Biscuit Oreo" → "Biscuit Oreo"
   "Détergent à lessive liquide Tide" → "Détergent à lessive liquide Tide"
   "Filet de saumon de l'Atlantique" → "Filet de saumon"
   "Yogourt grec Liberté 2%" → "Yogourt grec 2% Liberté"
   "Yogourt Activia probiotique" → "Yogourt probiotique Activia"
   "Yogourt à boire DanActive" → "Yogourt à boire DanActive"
   "Yogourt Iögo nature" → "Yogourt nature Iögo"
   "Lait Natrel 2%" → "Lait 2% Natrel"
   "Lait au chocolat" → "Lait au chocolat"
   "Fromage cheddar Black Diamond" → "Fromage cheddar Black Diamond"
   "Fromage brie Président" → "Fromage brie Président"
   "Fromage à la crème Philadelphia" → "Fromage à la crème Philadelphia"
   "Fromage mozzarella râpé Saputo" → "Fromage mozzarella râpé Saputo"
   "Fromage Puck" → "Fromage blanc Puck"
   "Capsule de café Starbucks K-Cup" → "Capsule de café K-Cup Starbucks"
   "Café Nespresso Starbucks" → "Capsule de café Nespresso Starbucks"
   "Café moulu Maxwell House" → "Café moulu Maxwell House"
   "Pomme Gala biologique" → "Pomme Gala"
   "Céréales Kellogg's Frosted Flakes" → "Céréale Frosted Flake Kellogg's"
   "Céréales Cheerios" → "Céréale Cheerios"
   "Eau pétillante Montellier" → "Eau pétillante Montellier"
   "Soupe poulet et nouille Campbell's" → "Soupe poulet et nouille Campbell's"
   "Soupe tomate Habitant" → "Soupe tomate Habitant"
   "Croustille Lay's nature" → "Croustille nature Lay's"
   "Croustille Ruffles crème sure et oignon" → "Croustille crème sure et oignon Ruffles"
   "Pizza Delissio garnie" → "Pizza garnie surgelée Delissio"
   "Pain blanc Villaggio" → "Pain blanc Villaggio"
   "Pain hamburger POM" → "Pain hamburger Pom"
   "Pain tranché Bon Matin" → "Pain tranché Bon Matin"
   "Pain La Récolte de St-Méthode" → "Pain multigrains St-Méthode"
   "Pâtes spaghetti Catelli" → "Pâte spaghetti Catelli"
   "Pâté de foie" → "Pâté de foie"
   "Jus d'orange Tropicana" → "Jus d'orange Tropicana"
   "Jus de pomme Oasis" → "Jus de pomme Oasis"
   "Nectar de mangue Del Monte" → "Nectar de mangue Del Monte"
   "Jus réfrigéré Minute Maid" → "Jus d'orange Minute Maid"
   "Papier hygiénique Charmin Ultra Doux" → "Papier hygiénique Charmin Ultra Doux"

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
        response = None
        try:
            response = requests.post(
                "https://api.mistral.ai/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=120,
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
            if response is not None and response.status_code == 429:
                continue
            # Network errors (timeout, DNS, connection reset): retry with backoff
            if attempt < 5:
                wait = min(2 ** (attempt - 1) * 5, 60)
                print(f"  Network error: {e} — retrying in {wait}s (attempt {attempt})")
                time.sleep(wait)
                continue
            print(f"  Mistral error after {attempt} attempts: {e}")
            return []
        except Exception as e:
            print(f"  Error: {e}")
            return []


def normalize_file(input_path, output_path):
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

    # Filter non-products (loyalty points, contests, hallucinated categories)
    normalized_products, n_filtered = filter_non_products(normalized_products)
    if n_filtered:
        print(f"    Filtered {n_filtered} non-product entries")

    # Local post-processing: add comparable_name (shared with GPT pipeline)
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


# ---------------------------------------------------------------------------
# LLM-validated fuzzy grouping
# ---------------------------------------------------------------------------

VALIDATION_CACHE_FILE = Path("data/normalized_output/_validation_cache.json")

def _load_validation_cache():
    """Load cached LLM validation results."""
    if VALIDATION_CACHE_FILE.exists():
        return json.loads(VALIDATION_CACHE_FILE.read_text())
    return {}

def _save_validation_cache(cache):
    """Save LLM validation results to disk."""
    VALIDATION_CACHE_FILE.write_text(json.dumps(cache, indent=2, ensure_ascii=False))

def _validate_merge_llm(name_a, name_b, category, cache):
    """Ask Mistral whether two product names refer to the same product.

    Returns True if same product, False if different.
    Uses cache to avoid duplicate API calls.
    """
    # Canonical cache key (sorted to be order-independent)
    key = "|".join(sorted([name_a, name_b])) + "|" + category
    if key in cache:
        return cache[key]

    prompt = f"""Deux produits dans la catégorie "{category}":
A: "{name_a}"
B: "{name_b}"

Est-ce que A et B désignent le MÊME produit (juste des variantes d'écriture, singulier/pluriel, ou abréviations)?
Ou sont-ils des produits DIFFÉRENTS?

Réponds en JSON: {{"same": true}} ou {{"same": false}}"""

    result = call_mistral_text(prompt, max_tokens=200, temperature=0)
    if isinstance(result, dict):
        same = result.get("same", False)
    elif isinstance(result, list) and len(result) > 0 and isinstance(result[0], dict):
        same = result[0].get("same", False)
    else:
        same = False

    cache[key] = same
    return same


def build_fuzzy_groups_validated(products):
    """Like build_fuzzy_groups but validates ambiguous merges (0.90-0.95) with Mistral.

    Returns a dict mapping (category, comparable_raw) -> canonical_comparable.
    """
    by_category = defaultdict(list)
    for p in products:
        cat = p.get('category', 'Autre')
        comp = make_comparable(p.get('normalized_name', p.get('name', '')))
        by_category[cat].append(comp)

    cache = _load_validation_cache()
    initial_cache_size = len(cache)
    total_validated = 0
    total_rejected = 0

    canonical_map = {}
    for cat, names in by_category.items():
        freq = Counter(names)
        unique_names = list(freq.keys())
        unique_names.sort(key=lambda n: -freq[n])

        group_of = {}
        for name in unique_names:
            if name in group_of:
                continue
            group_of[name] = name
            for other in unique_names:
                if other in group_of:
                    continue
                ratio = SequenceMatcher(None, name, other).ratio()
                if ratio >= 0.95:
                    # Auto-accept high similarity
                    if frozenset((name, other)) in CONFUSABLE_BLACKLIST:
                        continue
                    group_of[other] = name
                elif ratio >= 0.90:
                    # Validate with LLM
                    if frozenset((name, other)) in CONFUSABLE_BLACKLIST:
                        continue
                    total_validated += 1
                    if _validate_merge_llm(name, other, cat, cache):
                        group_of[other] = name
                    else:
                        total_rejected += 1

        for name, canon in group_of.items():
            canonical_map[(cat, name)] = canon

    new_entries = len(cache) - initial_cache_size
    if new_entries > 0:
        _save_validation_cache(cache)
        print(f"  LLM validations: {total_validated} checked, {total_rejected} rejected, {new_entries} new cache entries")
    else:
        print(f"  LLM validations: {total_validated} checked (all cached), {total_rejected} rejected")

    return canonical_map


# ---------------------------------------------------------------------------
# Embedding-based fuzzy grouping
# ---------------------------------------------------------------------------

EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_THRESHOLD = 0.85  # cosine similarity threshold for grouping

def build_fuzzy_groups_embedding(products):
    """Group products by category using sentence embeddings instead of SequenceMatcher.

    Returns a dict mapping (category, comparable_raw) -> canonical_comparable.
    """
    import numpy as np
    from sentence_transformers import SentenceTransformer

    print(f"  Loading embedding model: {EMBEDDING_MODEL_NAME}")
    model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    by_category = defaultdict(list)
    for p in products:
        cat = p.get('category', 'Autre')
        comp = make_comparable(p.get('normalized_name', p.get('name', '')))
        by_category[cat].append(comp)

    canonical_map = {}
    total_merges = 0

    for cat, names in by_category.items():
        freq = Counter(names)
        unique_names = list(freq.keys())
        unique_names.sort(key=lambda n: -freq[n])

        if len(unique_names) <= 1:
            for name in unique_names:
                canonical_map[(cat, name)] = name
            continue

        # Encode all names in one batch
        embeddings = model.encode(unique_names, normalize_embeddings=True, show_progress_bar=False)

        # Compute cosine similarity matrix (embeddings are normalized, so dot product = cosine)
        sim_matrix = np.dot(embeddings, embeddings.T)

        # Union-Find style grouping
        group_of = {}
        for i, name in enumerate(unique_names):
            if name in group_of:
                continue
            group_of[name] = name
            for j in range(i + 1, len(unique_names)):
                other = unique_names[j]
                if other in group_of:
                    continue
                if sim_matrix[i, j] >= EMBEDDING_THRESHOLD:
                    if frozenset((name, other)) in CONFUSABLE_BLACKLIST:
                        continue
                    group_of[other] = name
                    total_merges += 1

        for name, canon in group_of.items():
            canonical_map[(cat, name)] = canon

    print(f"  Embedding merges: {total_merges}")
    return canonical_map


def classify_unit(quantity_str):
    """Classify a quantity string into a unit type for grouping.

    Returns one of: 'weight', 'volume', 'count', 'unknown'
    """
    if not quantity_str or not isinstance(quantity_str, str):
        return 'unknown'
    q = quantity_str.lower().strip()

    # Weight-based (allow digit-adjacent: "1lb", "454g")
    if re.search(r'(?:\d|^|\b)(kg|g|lb|lbs|oz)\b', q):
        return 'weight'
    # Volume-based
    if re.search(r'(?:\d|^|\b)(ml|l|litre|litres|fl)\b', q):
        return 'volume'
    # Count-based
    if re.search(r'\b(unit[ée]s?|un|pcs?|paires?|rouleaux?|feuilles?|sachets?|capsules?|dosettes?|tranches?|barres?)\b', q):
        return 'count'
    # Numeric with unit
    if re.search(r'\d+\s*x\s*\d+', q):
        return 'count'  # multi-packs like "6x200g"

    return 'unknown'


def parse_weight_kg(quantity_str):
    """Parse quantity string and return weight in kilograms, or None if not weight-based."""
    if not quantity_str or not isinstance(quantity_str, str):
        return None
    q = quantity_str.lower().strip().replace(',', '.')

    # Slash-separated: distinguish variant sizes from pack formats
    # "637/850 g" (ratio 0.75) → variant sizes → take max
    # "6/54 g" (ratio 0.11) → pack × unit → treat as multiplier
    slash_match = re.match(r'(\d[\d.]*)\s*/\s*(\d[\d.]*)', q)
    if slash_match:
        val1 = float(slash_match.group(1))
        val2 = float(slash_match.group(2))
        if val2 > 0 and val1 / val2 >= 0.3:
            # Similar magnitude → variant sizes, take max
            q = str(max(val1, val2)) + q[slash_match.end():]
        # else: pack format → skip, multiplier regex below handles it

    # Handle multiplier formats: "2x700g", "3 x 500 g", "6/54 g" (pack format)
    multiplier = 1.0
    mult_match = re.match(r'(\d+)\s*[x×/]\s*', q)
    if mult_match:
        multiplier = float(mult_match.group(1))
        q = q[mult_match.end():]

    # kg
    m = re.search(r'(\d[\d.]*)\s*kg', q)
    if m:
        return float(m.group(1)) * multiplier

    # g (grams)
    m = re.search(r'(\d[\d.]*)\s*g\b', q)
    if m:
        return float(m.group(1)) / 1000.0 * multiplier

    # lb (pounds)
    m = re.search(r'(\d[\d.]*)\s*(?:lb|lbs)\b', q)
    if m:
        return float(m.group(1)) * 0.453592 * multiplier

    # oz (ounces)
    m = re.search(r'(\d[\d.]*)\s*oz\b', q)
    if m:
        return float(m.group(1)) * 0.0283495 * multiplier

    return None


def parse_volume_litre(quantity_str):
    """Parse quantity string and return volume in litres, or None if not volume-based."""
    if not quantity_str or not isinstance(quantity_str, str):
        return None
    q = quantity_str.lower().strip().replace(',', '.')

    # Slash-separated: distinguish variant sizes from pack formats
    # "750/890 mL" (ratio 0.84) → variant sizes → take max
    # "48/355 ml" (ratio 0.14) → pack × unit → treat as multiplier
    slash_match = re.match(r'(\d[\d.]*)\s*/\s*(\d[\d.]*)', q)
    if slash_match:
        val1 = float(slash_match.group(1))
        val2 = float(slash_match.group(2))
        if val2 > 0 and val1 / val2 >= 0.3:
            # Similar magnitude → variant sizes, take max
            q = str(max(val1, val2)) + q[slash_match.end():]
        # else: pack format → skip, multiplier regex below handles it

    # Handle multiplier: "2x700ml", "3 x 500 ml", "48/355 ml" (pack format)
    multiplier = 1.0
    mult_match = re.match(r'(\d+)\s*[x×/]\s*', q)
    if mult_match:
        multiplier = float(mult_match.group(1))
        q = q[mult_match.end():]

    # L / litre
    m = re.search(r'(\d[\d.]*)\s*(?:l|litre|litres)\b', q)
    if m:
        return float(m.group(1)) * multiplier

    # ml
    m = re.search(r'(\d[\d.]*)\s*ml\b', q)
    if m:
        return float(m.group(1)) / 1000.0 * multiplier

    return None


def compute_unit_price(product):
    """Compute unit price ($/kg for weight, $/L for volume, raw price otherwise).

    Returns (unit_price, unit_type) or (None, None).
    """
    price = product.get('price')
    if not price or not isinstance(price, (int, float)) or price <= 0:
        return None, None

    qty = product.get('quantity', '')

    # Try weight
    kg = parse_weight_kg(qty)
    if kg and kg > 0:
        return round(price / kg, 2), '$/kg'

    # Try volume
    litres = parse_volume_litre(qty)
    if litres and litres > 0:
        return round(price / litres, 2), '$/L'

    # Count-based: parse "N unité" pattern
    m = re.match(r'(\d+)\s*unit', qty.lower())
    if m:
        count = int(m.group(1))
        if count > 0:
            return round(price / count, 2), '$/unit'

    # Default: raw price
    return price, '$/unit'


# ---------------------------------------------------------------------------
# Post-extraction anomaly validation
# ---------------------------------------------------------------------------

# Per-category unit price plausibility bounds (min, max).
# Based on actual p1/p99 distributions with 2-3x padding.
UNIT_PRICE_BOUNDS = {
    ("Fruits et légumes", "$/kg"): (0.20, 100.0),
    ("Fruits et légumes", "$/unit"): (0.15, 50.0),
    ("Fruits et légumes", "$/L"): (0.20, 50.0),
    ("Viandes et volailles", "$/kg"): (1.00, 150.0),
    ("Viandes et volailles", "$/unit"): (0.30, 250.0),
    ("Poissons et fruits de mer", "$/kg"): (2.00, 200.0),
    ("Poissons et fruits de mer", "$/unit"): (0.30, 80.0),
    ("Boissons", "$/L"): (0.10, 100.0),
    ("Boissons", "$/unit"): (0.15, 50.0),
    ("Produits laitiers et oeufs", "$/kg"): (1.00, 100.0),
    ("Produits laitiers et oeufs", "$/L"): (0.50, 35.0),
    ("Produits laitiers et oeufs", "$/unit"): (0.50, 50.0),
    ("Collations et confiseries", "$/kg"): (1.00, 100.0),
    ("Collations et confiseries", "$/unit"): (0.30, 35.0),
    ("Charcuterie et fromages", "$/kg"): (3.00, 250.0),
    ("Charcuterie et fromages", "$/unit"): (0.50, 60.0),
    ("Boulangerie et pâtisserie", "$/kg"): (1.00, 100.0),
    ("Boulangerie et pâtisserie", "$/unit"): (0.50, 40.0),
    ("Surgelés", "$/kg"): (1.00, 50.0),
    ("Surgelés", "$/unit"): (0.50, 50.0),
    ("Conserves et prêt-à-manger", "$/kg"): (1.00, 80.0),
    ("Conserves et prêt-à-manger", "$/unit"): (0.50, 30.0),
    ("Condiments et sauces", "$/kg"): (1.00, 50.0),
    ("Condiments et sauces", "$/L"): (0.50, 50.0),
    ("Condiments et sauces", "$/unit"): (0.50, 30.0),
    ("Pâtes, riz et céréales", "$/kg"): (0.50, 50.0),
    ("Pâtes, riz et céréales", "$/unit"): (0.50, 30.0),
    ("Produits ménagers", "$/L"): (0.50, 50.0),
    ("Produits ménagers", "$/unit"): (0.50, 50.0),
}
UNIT_PRICE_BOUNDS_DEFAULT = (0.01, 500.0)


def flag_unit_price_anomalies(products):
    """Flag products with implausible unit prices for their category.

    Adds 'implausible_unit_price_low' or '_high' to _anomaly_flags.
    Returns count of flagged products.
    """
    n_flagged = 0
    for p in products:
        up = p.get('unit_price')
        ut = p.get('unit_type')
        cat = p.get('category', 'Autre')
        if up is None or ut is None:
            continue
        bounds = UNIT_PRICE_BOUNDS.get((cat, ut), UNIT_PRICE_BOUNDS_DEFAULT)
        if up < bounds[0] or up > bounds[1]:
            flags = p.setdefault('_anomaly_flags', [])
            direction = 'low' if up < bounds[0] else 'high'
            flags.append(f'implausible_unit_price_{direction}')
            n_flagged += 1
    return n_flagged


def flag_cross_retailer_anomalies(all_products):
    """Flag products whose unit price is >5x the group median.

    Groups by (comparable_name, date, unit_type). Only runs on groups
    with 2+ items. Returns count of flagged products.
    """
    groups = defaultdict(list)
    for p in all_products:
        cn = p.get('comparable_name', '')
        date = p.get('date', '')
        ut = p.get('unit_type')
        up = p.get('unit_price')
        if cn and date and ut and up is not None and up > 0:
            groups[(cn, date, ut)].append(p)

    n_flagged = 0
    for key, items in groups.items():
        if len(items) < 2:
            continue
        prices = sorted(i['unit_price'] for i in items)
        median_price = prices[len(prices) // 2]
        if median_price <= 0:
            continue
        for p in items:
            ratio = p['unit_price'] / median_price
            if ratio > 5.0 or ratio < 0.2:
                flags = p.setdefault('_anomaly_flags', [])
                flags.append(f'cross_retailer_outlier_{ratio:.1f}x')
                n_flagged += 1
                # Mark as suspect if unit price is drastically below peers
                # (same product, same week, same unit type — very reliable signal)
                if ratio < 0.2:
                    p['_price_suspect'] = True
    return n_flagged


def flag_price_outliers(all_products):
    """Flag products whose sale price is an extreme outlier vs history.

    Four-tier comparison:
    1. normalized_name history (3+ obs): price < 10% of median → suspect
    2. comparable_name history (10+ obs): price < 5% of median → suspect
    3. comparable_name P5 floor (5+ obs): price < 25% of 5th percentile → suspect
       (catches products with no nn history but absurdly below the cheapest-ever
       variant in their family, e.g. $3 wine when cheapest wine is $10)
    4. unit_price outlier (5+ obs with same unit_type): unit_price < 25% of median
       → suspect. Unlike raw prices, unit prices ($/L, $/kg) are comparable across
       pack sizes, so a $10 48-pack at $0.59/L is caught when median beer is $4.50/L.

    All tiers are conservative because even same-name products come in
    different formats (1 avocado vs bag of 6, single can vs 12-pack).

    Sets p['_price_suspect'] = True on flagged products.
    Returns count of flagged products.
    """
    # Build price distributions
    prices_by_nn = defaultdict(list)  # normalized_name → prices
    prices_by_cn = defaultdict(list)  # comparable_name → prices
    for p in all_products:
        cn = p.get('comparable_name', '')
        nn = p.get('normalized_name', '')
        price = p.get('price')
        if isinstance(price, (int, float)) and price > 0:
            if cn:
                prices_by_cn[cn].append(price)
            if nn:
                prices_by_nn[nn].append(price)

    # Compute medians for Tier 1
    nn_median = {}
    for nn, prices in prices_by_nn.items():
        if len(prices) >= 3:
            sorted_p = sorted(prices)
            nn_median[nn] = sorted_p[len(sorted_p) // 2]

    # Compute median + P5 for Tiers 2 & 3
    cn_stats = {}  # cn → (median, p5)
    for cn, prices in prices_by_cn.items():
        sorted_p = sorted(prices)
        n = len(sorted_p)
        if n >= 5:
            median = sorted_p[n // 2]
            p5 = sorted_p[max(0, n // 20)]  # 5th percentile
            cn_stats[cn] = (median, p5)

    # Build unit price distributions for Tier 4
    # Group by (comparable_name, unit_type) for fair comparison
    unit_prices_by_cn_ut = defaultdict(list)
    for p in all_products:
        cn = p.get('comparable_name', '')
        ut = p.get('unit_type')
        up = p.get('unit_price')
        if cn and ut and isinstance(up, (int, float)) and up > 0:
            unit_prices_by_cn_ut[(cn, ut)].append(up)

    # Compute median unit prices for Tier 4
    cn_ut_median = {}
    for key, ups in unit_prices_by_cn_ut.items():
        if len(ups) >= 5:
            sorted_up = sorted(ups)
            cn_ut_median[key] = sorted_up[len(sorted_up) // 2]

    n_flagged = 0
    for p in all_products:
        cn = p.get('comparable_name', '')
        nn = p.get('normalized_name', '')
        price = p.get('price')
        if not isinstance(price, (int, float)) or price <= 0:
            continue

        suspect = False
        reason = ''

        # Tier 1: normalized_name check (conservative, same product)
        if nn in nn_median:
            median = nn_median[nn]
            if price < median * 0.10:
                suspect = True
                reason = f'nn_outlier_{price:.2f}_vs_median_{median:.2f}'

        # Tier 2: comparable_name median check (very loose, mixed formats)
        if not suspect and cn in cn_stats:
            median, p5 = cn_stats[cn]
            if len(prices_by_cn.get(cn, [])) >= 10 and price < median * 0.05:
                suspect = True
                reason = f'cn_outlier_{price:.2f}_vs_median_{median:.2f}'

        # Tier 3: below 25% of comparable_name 5th percentile
        # Catches products with no nn history that are absurdly cheap
        # relative to even the cheapest variant in their family.
        # Very conservative (25%) because cn groups mix formats (fresh vs canned,
        # single vs multi-pack), so P5 may already be much higher than small items.
        if not suspect and nn not in nn_median and cn in cn_stats:
            median, p5 = cn_stats[cn]
            if p5 > 0 and price < p5 * 0.25:
                suspect = True
                reason = f'below_p5_{price:.2f}_vs_p5_{p5:.2f}'

        # Tier 4: unit_price outlier ($/L and $/kg only)
        # Unlike raw prices, volume/weight unit prices are comparable across
        # pack sizes (a 6-pack and 24-pack have similar $/L).
        # Excludes $/unit which has bimodal distributions (per-can vs per-pack).
        if not suspect:
            ut = p.get('unit_type')
            up = p.get('unit_price')
            if ut in ('$/L', '$/kg') and isinstance(up, (int, float)) and up > 0:
                key = (cn, ut)
                if key in cn_ut_median:
                    median_up = cn_ut_median[key]
                    if up < median_up * 0.25:
                        suspect = True
                        reason = f'unit_price_outlier_{up:.2f}_vs_median_{median_up:.2f}_{ut}'

        if suspect:
            p['_price_suspect'] = True
            flags = p.setdefault('_anomaly_flags', [])
            flags.append(reason)
            n_flagged += 1

    return n_flagged


# ── lb/kg regular price confusion ────────────────────────────
# Quebec flyers show both $/lb and $/kg prices. The VLM sometimes reads the
# $/kg regular price instead of the $/lb regular price, inflating the discount.
# Detection: products with "lb" quantity where reg/price >= LB_KG_RATIO_THRESHOLD.
# Correction: divide regular_price by LB_KG_FACTOR.
LB_KG_FACTOR = 2.2046
LB_KG_RATIO_THRESHOLD = 2.5  # Only correct high-confidence cases (>60% fake discount)


def fix_lb_kg_regular_prices(all_products):
    """Correct regular prices that were extracted in $/kg instead of $/lb.

    Quebec flyers display both $/lb (prominent) and $/kg (legal requirement).
    The VLM sometimes reads the $/kg crossed-out price as the regular price
    when the sale price is in $/lb, making discounts appear ~2.2x larger.

    Two detection modes:
    1. Quantity contains "lb": ratio >= 2.5 (original, high confidence)
    2. Quantity does NOT contain "lb" BUT product is in a per-lb category
       (meat, poultry, seafood): ratio in [2.2, 2.95] AND corrected discount
       >= 5%. This catches cases where the VLM also mis-extracted the quantity
       (e.g., "Emballage de 4" read as "4 unité" instead of "1lb").

    Returns n_corrected.
    """
    # Categories where products are commonly sold per lb in Quebec flyers.
    # Flyers show both $/lb and $/kg — the VLM can pick the wrong unit.
    PER_LB_CATEGORIES = {'Viandes et volailles', 'Poissons et fruits de mer'}

    # Tighter range for non-lb products (closer to actual 2.2046 factor)
    NON_LB_RATIO_LOW = 2.2
    NON_LB_RATIO_HIGH = 2.95
    MIN_CORRECTED_DISCOUNT = 5.0  # % — corrected discount must be meaningful
    MIN_PRICE_FOR_NON_LB = 3.0   # $ — skip cheap items where 2x is natural

    n_corrected = 0
    for p in all_products:
        price = p.get('price')
        reg = p.get('regular_price')
        qty = (p.get('quantity') or '').lower()

        if not price or not reg or reg <= price:
            continue

        ratio = reg / price

        if 'lb' in qty:
            # Original mode: broad ratio threshold
            if ratio < LB_KG_RATIO_THRESHOLD:
                continue
        else:
            # Non-lb mode: only for per-lb categories, tighter ratio range
            cat = p.get('category', '')
            if cat not in PER_LB_CATEGORIES:
                continue
            if price < MIN_PRICE_FOR_NON_LB:
                continue
            if not (NON_LB_RATIO_LOW <= ratio <= NON_LB_RATIO_HIGH):
                continue

        corrected_reg = round(reg / LB_KG_FACTOR, 2)
        if corrected_reg <= price:
            continue  # Safety: don't create invalid prices

        # For non-lb products, require a meaningful corrected discount
        if 'lb' not in qty:
            corrected_discount = (1 - price / corrected_reg) * 100
            if corrected_discount < MIN_CORRECTED_DISCOUNT:
                continue

        p['regular_price'] = corrected_reg
        p.setdefault('_flags', []).append(f'lb_kg_corrected_{ratio:.2f}x')
        n_corrected += 1

    return n_corrected


# Maximum realistic discount percentage. Above this, regular_price is likely
# a VLM error (multipack price read as unit regular price, $/kg vs $/lb on
# non-lb products, "rabais de X$" read as sale price, etc.).
MAX_DISCOUNT_PCT = 65


def fix_suspicious_regular_prices(all_products):
    """Nullify regular prices that imply unrealistically high discounts.

    After lb/kg correction, remaining products with discount > MAX_DISCOUNT_PCT
    are almost certainly VLM extraction errors:
    - Multipack regular price mixed with per-unit sale price (lave-glace)
    - "Rabais de 25¢" read as a $0.25 sale price (wines)
    - Small-size sale price vs large-size regular price (dattes 200g vs 2kg)

    Rather than showing a fake 72-98% discount, we nullify the regular_price.
    The product still appears with its sale price, just without a discount badge.

    Returns n_nullified.
    """
    n_nullified = 0
    for p in all_products:
        price = p.get('price')
        reg = p.get('regular_price')
        if not price or not reg or reg <= price:
            continue

        discount_pct = (1 - price / reg) * 100
        if discount_pct > MAX_DISCOUNT_PCT:
            p['regular_price'] = None
            p.setdefault('_flags', []).append(
                f'reg_price_nullified_{discount_pct:.0f}pct'
            )
            n_nullified += 1

    return n_nullified


def fix_quantity_mismatches(all_products):
    """Correct unit-priced products that are likely multi-packs.

    When a product at "unité" is >2x the per-unit price of multi-pack
    versions at other retailers, and the regular price confirms the pattern,
    the quantity is corrected to match the typical multi-pack count.

    Products that are suspicious but lack reg_price confirmation are
    only flagged (not corrected).

    Returns (n_corrected, n_flagged).
    """
    groups = defaultdict(list)
    for p in all_products:
        cn = p.get('comparable_name', '')
        date = p.get('date', '')
        if cn and date:
            groups[(cn, date)].append(p)

    n_corrected = 0
    n_flagged = 0
    for key, items in groups.items():
        if len(items) < 2:
            continue

        single_unit = []  # qty = "unité" or 1 unit
        multi_unit = []   # qty = "N unité" where N > 1
        measured = []      # $/kg or $/L

        for p in items:
            ut = p.get('unit_type', '')
            qty_str = (p.get('quantity') or '').lower().strip()

            if ut in ('$/kg', '$/L'):
                measured.append(p)
            elif ut == '$/unit':
                m = re.match(r'(\d+)\s*unit', qty_str)
                if m and int(m.group(1)) > 1:
                    multi_unit.append((p, int(m.group(1))))
                else:
                    # Check if qty already has a specific count (e.g., "20 canettes",
                    # "12 tiges", "6 un.") — these should NOT be treated as single unit
                    m2 = re.match(r'(\d+)\b', qty_str)
                    if m2 and int(m2.group(1)) > 1:
                        pass  # Skip — already has a numeric count
                    else:
                        single_unit.append(p)

        if not single_unit:
            continue

        # Compare single-unit prices with multi-pack per-unit prices
        if multi_unit:
            per_unit_prices = []
            for mp, count in multi_unit:
                mp_price = mp.get('price') or 0
                if mp_price > 0 and count > 0:
                    per_unit_prices.append(mp_price / count)

            if per_unit_prices:
                median_per_unit = sorted(per_unit_prices)[len(per_unit_prices) // 2]
                typical_count = int(sorted(c for _, c in multi_unit)[len(multi_unit) // 2])

                for p in single_unit:
                    price = p.get('price') or 0
                    if price <= 0 or median_per_unit <= 0:
                        continue
                    ratio = price / median_per_unit
                    if ratio <= 2.0:
                        continue

                    has_price_ratio = True
                    reg_confirmed = False

                    # Check if regular price confirms multi-pack hypothesis
                    reg = p.get('regular_price')
                    if reg and reg > 0 and typical_count > 1:
                        reg_per_unit_if_multi = reg / typical_count
                        reg_ratio = reg_per_unit_if_multi / median_per_unit
                        if 0.3 < reg_ratio < 3.0:
                            reg_confirmed = True

                    if has_price_ratio and reg_confirmed:
                        # CORRECT: strong evidence — fix quantity
                        old_qty = p.get('quantity', 'unité')
                        p['_original_quantity'] = old_qty
                        p['quantity'] = f'{typical_count} unité'
                        p['_quantity_corrected'] = f'{old_qty} → {p["quantity"]}'
                        # Recalculate unit price
                        p['unit_price'] = round(price / typical_count, 2)
                        p['unit_type'] = '$/unit'
                        n_corrected += 1
                    elif has_price_ratio and ratio > 3.0:
                        # FLAG: suspicious but no reg_price confirmation
                        flags = p.setdefault('_anomaly_flags', [])
                        flags.append(f'likely_multipack(ratio={ratio:.1f}x)')
                        n_flagged += 1

        # Unit vs measured incompatibility
        if measured and not multi_unit:
            measured_types = set(m.get('unit_type') for m in measured)
            for p in single_unit:
                price = p.get('price') or 0
                if price > 3.0:
                    flags = p.setdefault('_anomaly_flags', [])
                    flags.append(f'unit_vs_{"_".join(measured_types)}')
                    n_flagged += 1

    return n_corrected, n_flagged


def _apply_cross_category_merges(canonical_map, all_products, threshold=0.95):
    """Merge products across different categories if name similarity >= threshold.

    This handles cases where the same product is categorized differently by
    different retailers (e.g., "bacon" in Charcuterie vs Viandes).
    Only merges if the comparable_name after within-category grouping is very similar.
    """
    # Build a map of canonical_name -> set of categories it appears in
    name_cats = defaultdict(set)
    name_freq = Counter()
    for (cat, raw), canon in canonical_map.items():
        name_cats[canon].add(cat)
        name_freq[canon] += 1

    # Get all unique canonical names across all categories
    all_canons = list(set(canonical_map.values()))
    all_canons.sort(key=lambda n: -name_freq[n])

    # Build cross-category merge map
    cross_merge = {}  # old_canon -> new_canon
    n_merges = 0

    for i, name_a in enumerate(all_canons):
        if name_a in cross_merge:
            continue
        for j in range(i + 1, len(all_canons)):
            name_b = all_canons[j]
            if name_b in cross_merge:
                continue
            # Only consider if they DON'T share a category (within-cat already handled)
            if name_cats[name_a] & name_cats[name_b]:
                continue
            ratio = SequenceMatcher(None, name_a, name_b).ratio()
            if ratio >= threshold:
                if frozenset((name_a, name_b)) in CONFUSABLE_BLACKLIST:
                    continue
                cross_merge[name_b] = name_a
                n_merges += 1

    # Apply cross-category merges to the canonical_map
    if cross_merge:
        for key in list(canonical_map.keys()):
            canon = canonical_map[key]
            if canon in cross_merge:
                canonical_map[key] = cross_merge[canon]

    return n_merges


def compute_quantity_stats(all_products):
    """Compute min/max/avg parsed quantity per comparable_name across all data."""
    qty_by_cn = defaultdict(list)
    for p in all_products:
        cn = p.get('comparable_name', '')
        qty_str = p.get('quantity', '')
        if not cn or not qty_str:
            continue
        kg = parse_weight_kg(qty_str)
        if kg and kg > 0:
            qty_by_cn[cn].append(('kg', kg))
            continue
        litre = parse_volume_litre(qty_str)
        if litre and litre > 0:
            qty_by_cn[cn].append(('L', litre))
            continue
        # Count-based parsing
        m = re.match(r'(\d+)\s*unit', qty_str.lower())
        qty_by_cn[cn].append(('unit', float(m.group(1)) if m else 1.0))

    stats = {}
    for cn, entries in qty_by_cn.items():
        dominant_unit = Counter(e[0] for e in entries).most_common(1)[0][0]
        values = [e[1] for e in entries if e[0] == dominant_unit]
        if values:
            stats[cn] = (round(min(values), 4), round(max(values), 4),
                         round(sum(values) / len(values), 4), dominant_unit)

    n = 0
    for p in all_products:
        cn = p.get('comparable_name', '')
        if cn in stats:
            mn, mx, avg, unit = stats[cn]
            p['qty_min'] = mn
            p['qty_max'] = mx
            p['qty_avg'] = avg
            p['qty_unit'] = unit
            n += 1
    return n


def compute_regular_price_stats(all_products):
    """Compute min/max/avg regular_price per comparable_name across all data."""
    reg_by_cn = defaultdict(list)
    for p in all_products:
        cn = p.get('comparable_name', '')
        reg = p.get('regular_price')
        if cn and isinstance(reg, (int, float)) and reg > 0:
            reg_by_cn[cn].append(reg)

    stats = {}
    for cn, prices in reg_by_cn.items():
        stats[cn] = (round(min(prices), 2), round(max(prices), 2),
                     round(sum(prices) / len(prices), 2))

    n = 0
    for p in all_products:
        cn = p.get('comparable_name', '')
        if cn in stats:
            mn, mx, avg = stats[cn]
            p['reg_price_min'] = mn
            p['reg_price_max'] = mx
            p['reg_price_avg'] = avg
            n += 1
    return n


def reprocess_local(retailer_filter=None, use_llm_validation=False, use_embeddings=False):
    """Re-run local post-processing on existing Mistral normalized files."""
    print("=" * 60)
    if use_llm_validation:
        print("  LOCAL REPROCESSING (with LLM validation)")
    elif use_embeddings:
        print("  LOCAL REPROCESSING (with embedding similarity)")
    else:
        print("  LOCAL REPROCESSING (no API calls)")
    print("=" * 60)
    print()

    files = sorted(NORMALIZED_DIR.glob("*_normalized.json"))
    if retailer_filter:
        files = [f for f in files if f.stem.startswith(retailer_filter + "_")]

    print(f"Files to reprocess: {len(files)}")

    all_products = []
    file_data = []
    n_empty_recovered = 0
    n_filtered_total = 0
    for f in files:
        data = json.loads(f.read_text())
        products = data.get("products", [])
        # Filter non-products (loyalty points, contests, hallucinated categories)
        products, n_filtered = filter_non_products(products)
        n_filtered_total += n_filtered
        # Recover empty normalized_names: fall back to original name stripped of brands
        for p in products:
            nn = p.get('normalized_name', '')
            if not nn or not nn.strip():
                original = p.get('_split_from', p.get('name', ''))
                if original:
                    recovered = strip_brands_from_name(original)
                    p['normalized_name'] = recovered if recovered else original
                    n_empty_recovered += 1
        file_data.append((f, data, products))
        all_products.extend(products)

    print(f"Total products: {len(all_products)}")
    print(f"Non-products filtered: {n_filtered_total}")
    print(f"Empty names recovered: {n_empty_recovered}")

    # Recategorize Autre products using keyword rules
    n_recat, recat_counts = recategorize_autre(all_products)
    print(f"Recategorized from Autre: {n_recat}")
    if recat_counts:
        for cat, cnt in recat_counts.most_common():
            print(f"  → {cat}: {cnt}")

    # De-generalize over-generic names using subtype info from original name
    n_degen = 0
    for p in all_products:
        nn = p.get('normalized_name', '')
        original = p.get('_split_from', p.get('name', ''))
        if nn and original:
            temp_comparable = make_comparable(nn)
            enriched = degeneralize_name(nn, original, temp_comparable)
            if enriched != nn:
                p['normalized_name'] = enriched
                n_degen += 1
    print(f"De-generalized: {n_degen}")

    # Singularize normalized_name (last word only)
    if ENABLE_SINGULARIZATION:
        n_sing = 0
        for p in all_products:
            nn = p.get('normalized_name', '')
            if nn:
                singular = singularize_product_name(nn)
                if singular != nn:
                    p['normalized_name'] = singular
                    n_sing += 1
        print(f"Names singularized: {n_sing}")
    print()

    # Build global fuzzy groups (within-category)
    if use_embeddings:
        print("Building fuzzy groups with embeddings...")
        canonical_map = build_fuzzy_groups_embedding(all_products)
    elif use_llm_validation:
        print("Building fuzzy groups with LLM validation...")
        canonical_map = build_fuzzy_groups_validated(all_products)
    else:
        print("Building fuzzy groups...")
        canonical_map = build_fuzzy_groups(all_products)

    # Cross-category matching: merge products in different categories if very high similarity
    n_cross = _apply_cross_category_merges(canonical_map, all_products)
    if n_cross:
        print(f"Cross-category merges: {n_cross}")

    unique_comparables = set(canonical_map.values())
    print(f"Unique comparable names: {len(unique_comparables)}")
    print()

    # Apply to each file: comparable_name + unit_price + dedup
    n_unit_prices = 0
    n_deduped_total = 0
    for filepath, data, products in file_data:
        for p in products:
            cat = p.get('category', 'Autre')
            raw_comparable = make_comparable(p.get('normalized_name', p.get('name', '')))
            canonical = canonical_map.get((cat, raw_comparable), raw_comparable)
            p['comparable_name'] = canonical
            # Compute unit price
            up, ut = compute_unit_price(p)
            if up is not None:
                p['unit_price'] = up
                p['unit_type'] = ut
                n_unit_prices += 1

        # Deduplicate within same (retailer, date, normalized_name)
        # Uses normalized_name (detailed) not comparable_name (taxonomy)
        # to avoid merging different products that share a root type
        seen = defaultdict(list)
        for p in products:
            seen[p.get('normalized_name', p.get('name', ''))].append(p)
        deduped = []
        for cn, group in seen.items():
            if len(group) == 1:
                deduped.append(group[0])
            else:
                # Keep lowest price; break ties by most complete data
                best = min(group, key=lambda x: (
                    x.get('price') if x.get('price') is not None else 999999,
                    -(1 if x.get('regular_price') else 0),
                    -(1 if x.get('quantity') else 0),
                ))
                deduped.append(best)
                n_deduped_total += len(group) - 1
        products = deduped
        data['products'] = products

    # --- Post-extraction anomaly validation (cross-file) ---
    all_deduped = [p for _, data, _ in file_data for p in data['products']]
    for p in all_deduped:
        p.pop('_anomaly_flags', None)
        p.pop('_price_suspect', None)
        # Restore original quantity if previously corrected (allows re-evaluation)
        orig_qty = p.pop('_original_quantity', None)
        if p.pop('_quantity_corrected', None) and orig_qty:
            p['quantity'] = orig_qty

    n_lb_kg = fix_lb_kg_regular_prices(all_deduped)
    n_suspicious = fix_suspicious_regular_prices(all_deduped)
    n_plausibility = flag_unit_price_anomalies(all_deduped)
    n_cross = flag_cross_retailer_anomalies(all_deduped)
    n_corrected, n_qty_flagged = fix_quantity_mismatches(all_deduped)
    n_price_outliers = flag_price_outliers(all_deduped)
    total_flagged = sum(1 for p in all_deduped if p.get('_anomaly_flags'))
    total_corrected = sum(1 for p in all_deduped if p.get('_quantity_corrected'))
    total_suspect = sum(1 for p in all_deduped if p.get('_price_suspect'))

    print(f"Anomaly validation:")
    print(f"  lb/kg reg price fix:     {n_lb_kg} corrected")
    print(f"  Suspicious reg nullified:{n_suspicious} nullified (>{MAX_DISCOUNT_PCT}% discount)")
    print(f"  Unit price plausibility: {n_plausibility} flagged")
    print(f"  Cross-retailer outliers: {n_cross} flagged")
    print(f"  Quantity corrected:      {n_corrected} (strong evidence)")
    print(f"  Quantity flagged:        {n_qty_flagged} (suspicious only)")
    print(f"  Price outliers:          {n_price_outliers} suspect")
    print(f"  Total products flagged:  {total_flagged}")
    print(f"  Total qty corrected:     {total_corrected}")
    print(f"  Total price suspect:     {total_suspect}")
    print()

    # Compute quantity and regular price stats across all data
    n_qty_stats = compute_quantity_stats(all_deduped)
    n_reg_stats = compute_regular_price_stats(all_deduped)
    print(f"Quantity stats: {n_qty_stats} products enriched")
    print(f"Regular price stats: {n_reg_stats} products enriched")
    print()

    # Write all files (with anomaly flags and stats)
    for filepath, data, _ in file_data:
        filepath.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    print(f"Reprocessed {len(files)} files.")
    print(f"Unit prices computed: {n_unit_prices}")
    print(f"Duplicates removed: {n_deduped_total}")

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


def main():
    parser = argparse.ArgumentParser(
        description="Normalize extracted flyer products (category + normalized_name)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dry-run", action="store_true", help="Show what would be processed")
    parser.add_argument("--retailer", type=str, help="Only process this retailer")
    parser.add_argument("--force", action="store_true", help="Force re-normalize")
    parser.add_argument("--concurrency", type=int, default=4, help="Parallel files (default: 4)")
    parser.add_argument("--reprocess", action="store_true",
                        help="Re-run local post-processing only (no API calls). "
                             "Updates comparable_name on existing normalized files.")
    parser.add_argument("--reprocess-with-validation", action="store_true",
                        help="Like --reprocess but validates ambiguous fuzzy merges with LLM API")
    parser.add_argument("--reprocess-with-embeddings", action="store_true",
                        help="Like --reprocess but uses embedding similarity instead of SequenceMatcher")
    parser.add_argument("--source", type=str, default="output",
                        choices=["output", "output_ocr"],
                        help="Source directory for input files (default: output)")

    args = parser.parse_args()

    if args.reprocess_with_validation:
        reprocess_local(args.retailer, use_llm_validation=True)
        return

    if args.reprocess_with_embeddings:
        reprocess_local(args.retailer, use_embeddings=True)
        return

    if args.reprocess:
        reprocess_local(args.retailer)
        return

    print("=" * 60)
    print(f"  PRODUCT NORMALIZATION (model: {MISTRAL_MODEL})")
    print("=" * 60)
    print()

    NORMALIZED_DIR.mkdir(parents=True, exist_ok=True)

    source_dir = Path(f"data/{args.source}") if args.source != "output" else OUTPUT_DIR
    work = scan_files(source_dir, NORMALIZED_DIR, args.retailer, args.force)
    total_existing = len(list(source_dir.glob("*.json"))) - len(work)

    print(f"Source: {source_dir}")
    print(f"Output files found: {len(list(source_dir.glob('*.json')))}")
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
