#!/usr/bin/env python3
"""Benchmark GPT-5.2 extraction accuracy on the train set.

Loads pages from train_set.json, compares extraction results against ground truth,
and computes recall, precision, and F-score for all attributes per retailer.
"""

import json
import os
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAIN_DIR = os.path.join(BASE, "data", "train_and_test_data", "train")
GT_DIR = os.path.join(TRAIN_DIR, "ground_truth")
RESULTS_DIR = os.path.join(TRAIN_DIR, "results")
TRAIN_SET_PATH = os.path.join(TRAIN_DIR, "train_set.json")

# Load train set definition
with open(TRAIN_SET_PATH) as f:
    TRAIN_SET = json.load(f)

PAIRS = []
for page in TRAIN_SET["pages"]:
    gt_name = f"{page['retailer']}_{page['date']}_page{page['page']}_gt.json"
    res_name = f"{page['retailer']}_{page['date']}_page{page['page']}.json"
    gt_path = os.path.join(GT_DIR, gt_name)
    res_path = os.path.join(RESULTS_DIR, res_name)
    if not os.path.exists(gt_path):
        print(f"WARNING: Missing ground truth file {gt_name}")
        continue
    if not os.path.exists(res_path):
        print(f"WARNING: Missing extraction result {res_name}")
        continue
    PAIRS.append((gt_name, gt_path, res_path))


# ─── Normalization helpers ───────────────────────────────────────────────────

def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def normalize_name(s):
    """Normalize name for comparison: lowercase, strip accents, normalize ligatures, collapse spaces."""
    if s is None:
        return None
    s = s.strip().lower()
    s = s.replace("œ", "oe").replace("æ", "ae")
    s = strip_accents(s)
    # Strip "certaines variétés" and variants (filler descriptor)
    s = re.sub(r'\s*certaines\s+varietes?\s*(surgele\w*|fraich\w*)?', '', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def name_similarity(a, b):
    return SequenceMatcher(None, normalize_name(a), normalize_name(b)).ratio()


def normalize_origin_set(val):
    """Split origin string by ',' or 'ou', strip accents, normalize, return sorted set."""
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    parts = re.split(r'\s*,\s*|\s+ou\s+|\s+et\s+', val)
    return set(p.strip().replace("-", " ") for p in parts if p.strip())


def normalize_origin_words(val):
    """Normalize origin to a set of meaningful words (relaxed fallback for missing commas/separators)."""
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    val = val.replace("-", " ")
    val = re.sub(r'[,;]', ' ', val)
    words = val.split()
    stopwords = {'ou', 'et', 'de', 'du', 'des', 'd', 'l', 'le', 'la', 'les'}
    return set(w for w in words if w not in stopwords)


def normalize_quantity(val):
    """Normalize quantity for fuzzy comparison."""
    val = val.strip().lower()
    val = val.replace("œ", "oe").replace("æ", "ae")
    val = strip_accents(val)
    # Strip "sac"/"sachet"/"emballage de" prefix
    val = re.sub(r'^(sac|sachet)\s+', '', val)
    val = re.sub(r'^emballage\s+de\s+', '', val)
    val = val.replace(",", ".")
    # Normalize "à" (now "a" after accent strip) as range separator before removing spaces
    val = re.sub(r'\s+a\s+', '-', val)
    # Normalize "ou" as variant separator (same as "/") before removing spaces
    val = re.sub(r'\s+ou\s+', '/', val)
    val = val.replace(" ", "")
    val = re.sub(r'unites?', 'un', val)
    val = re.sub(r'unite', 'un', val)
    # Strip trailing periods and "un." → "un"
    val = val.replace("un.", "un")
    val = re.sub(r'\.+$', '', val)
    val = val.replace("/", "-")
    val = re.sub(r'(\d)x(\d)', r'\1-\2', val)
    # Normalize "choix varié" and "format familial" as equivalent to "unité"
    val = val.replace("choixvarie", "un")
    val = val.replace("formatfamilial", "un")
    if val == "1un":
        val = "un"
    return val


# ─── Fresh produce detection (origins only evaluated for these) ──────────────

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


PREPARED_FOOD_KEYWORDS = [
    'soupe', 'potage', 'rissolee', 'frite', 'pizza', 'sauce', 'jus ',
    'confiture', 'compote', 'tarte', 'gateau', 'biscuit', 'croquette',
    'chips', 'croustille', 'puree', 'crevette',
]


def is_fresh_fruit_or_vegetable(product_name):
    name_lower = normalize_name(product_name)
    # Exclude prepared/processed foods that happen to contain produce keywords
    for prep_kw in PREPARED_FOOD_KEYWORDS:
        if prep_kw in name_lower:
            return False
    for kw in FRESH_FRUIT_VEG_KEYWORDS:
        kw_norm = strip_accents(kw.lower().replace("œ", "oe"))
        if re.search(r'\b' + re.escape(kw_norm) + r'[es]?\b', name_lower):
            return True
    return False


# ─── Comparison functions ────────────────────────────────────────────────────

def _name_match_score(gt_name_raw, ext_name_raw):
    """Compute match score with substring bonus and containment fallback."""
    gt_n = normalize_name(gt_name_raw)
    ext_n = normalize_name(ext_name_raw)
    # Strip parenthetical additions before matching
    gt_n = re.sub(r'\s*\([^)]*\)', '', gt_n)
    ext_n = re.sub(r'\s*\([^)]*\)', '', ext_n)
    score = SequenceMatcher(None, gt_n, ext_n).ratio()
    # Containment bonus: if GT name is contained in EXT name (or vice versa), boost score
    if gt_n in ext_n or ext_n in gt_n:
        score = max(score, 0.75)
    # Word-overlap bonus: if all GT words appear in EXT (or vice versa), boost score
    gt_words = set(gt_n.split())
    ext_words = set(ext_n.split())
    if len(gt_words) >= 3 and (gt_words.issubset(ext_words) or ext_words.issubset(gt_words)):
        score = max(score, 0.70)
    return score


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
            score = _name_match_score(gt_name, ext["name"])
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


def compare_price(gt_val, ext_val, tolerance=0.02):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    return abs(float(gt_val) - float(ext_val)) <= tolerance


def compare_origin(gt_val, ext_val):
    if gt_val is None and ext_val is None:
        return True
    if gt_val is None or ext_val is None:
        return False
    gt_set = normalize_origin_set(gt_val)
    ext_set = normalize_origin_set(ext_val)
    # Exact set match (split by , / ou / et, normalize hyphens)
    if gt_set == ext_set:
        return True
    # GT ⊆ EXT: extraction found all GT countries (plus extras) — count as correct
    if gt_set and gt_set.issubset(ext_set):
        return True
    # Relaxed: word-bag match (handles missing commas, different separators)
    gt_words = normalize_origin_words(gt_val)
    ext_words = normalize_origin_words(ext_val)
    if gt_words == ext_words:
        return True
    # Word-bag superset: all GT words present in EXT words
    if gt_words and gt_words.issubset(ext_words):
        return True
    return False


def parse_qty_range(val):
    """Parse normalized quantity into (min_val, max_val, unit) or None."""
    # Range: "250g-510g" or "250-510g"
    m = re.match(r'^(\d+\.?\d*)(\w*)-(\d+\.?\d*)(\w*)$', val)
    if m:
        unit = m.group(4) or m.group(2)
        return float(m.group(1)), float(m.group(3)), unit
    # Single: "500g"
    m = re.match(r'^(\d+\.?\d*)(\w+)$', val)
    if m:
        return float(m.group(1)), float(m.group(1)), m.group(2)
    return None


def _convert_to_grams(value, unit):
    """Convert a weight value to grams for cross-unit comparison."""
    unit = unit.lower().strip()
    if unit in ('g', 'gr'):
        return value
    if unit == 'kg':
        return value * 1000
    if unit == 'lb':
        return value * 453.592
    return None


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
    # Bare count vs count + un: "2" matches "2un" (emballage de 2 = 2 unité)
    bare_g = re.match(r'^(\d+)$', g)
    count_e = re.match(r'^(\d+)un$', e)
    if bare_g and count_e and bare_g.group(1) == count_e.group(1):
        return True
    bare_e = re.match(r'^(\d+)$', e)
    count_g = re.match(r'^(\d+)un$', g)
    if bare_e and count_g and bare_e.group(1) == count_g.group(1):
        return True

    # GT multi-variant matching: GT has "A/B" (now "A-B" after norm), EXT matches one variant
    # Check original value for "/" or "ou" separating distinct size variants
    gt_lower = gt_val.lower().strip()
    if '/' in gt_lower or ' ou ' in gt_lower:
        gt_variants = re.split(r'\s*/\s*|\s+ou\s+', gt_lower)
        for var in gt_variants:
            var_norm = normalize_quantity(var.strip())
            if var_norm == e:
                return True

    # Targeted "ou" variant matching: check if any individual variant matches GT
    if " ou " in ext_val.lower() and " ou " not in gt_val.lower():
        variants = re.split(r'\s+ou\s+', ext_val.lower().strip())
        gt_parsed = parse_qty_range(g)
        for var in variants:
            var_norm = normalize_quantity(var.strip())
            if var_norm == g:
                return True
            # Check if variant value falls within GT range (same unit)
            if gt_parsed:
                var_parsed = parse_qty_range(var_norm)
                if var_parsed and var_parsed[2] == gt_parsed[2]:
                    # Single variant value within GT range
                    if var_parsed[0] == var_parsed[1] and gt_parsed[0] <= var_parsed[0] <= gt_parsed[1]:
                        return True
                    # Variant range contained within GT range
                    if var_parsed[0] >= gt_parsed[0] and var_parsed[1] <= gt_parsed[1]:
                        return True

    # Structured range comparison (unit position, containment, tolerance)
    gt_parsed = parse_qty_range(g)
    ext_parsed = parse_qty_range(e)
    if gt_parsed and ext_parsed:
        gt_min, gt_max, gt_unit = gt_parsed
        ext_min, ext_max, ext_unit = ext_parsed
        if gt_unit == ext_unit:
            # Exact match with normalized unit position ("250g-510g" == "250-510g")
            if gt_min == ext_min and gt_max == ext_max:
                return True
            # GT single value within EXT range ("500g" matches "325-500g")
            if gt_min == gt_max and ext_min <= gt_min <= ext_max:
                return True
            # EXT single value within GT range ("675g" matches "500-675g")
            # Ratio check avoids false match on multi-packs ("2x700g" parsed as [2,700])
            if ext_min == ext_max and gt_min <= ext_min <= gt_max and (gt_min == 0 or gt_max / gt_min < 5):
                return True
            # EXT range contained within GT range ("300-320g" matches "200-320g")
            if ext_min >= gt_min and ext_max <= gt_max:
                return True
            # Numeric tolerance on range endpoints (±5%)
            def close(a, b):
                if a == 0 and b == 0:
                    return True
                return abs(a - b) / max(a, b) < 0.05
            if close(gt_min, ext_min) and close(gt_max, ext_max):
                return True

        # Cross-unit weight comparison (g ↔ lb ↔ kg)
        gt_grams = _convert_to_grams(gt_min, gt_unit)
        ext_grams = _convert_to_grams(ext_min, ext_unit)
        if gt_grams is not None and ext_grams is not None:
            gt_max_grams = _convert_to_grams(gt_max, gt_unit)
            ext_max_grams = _convert_to_grams(ext_max, ext_unit)
            if gt_max_grams is not None and ext_max_grams is not None:
                def close_g(a, b):
                    if a == 0 and b == 0:
                        return True
                    return abs(a - b) / max(a, b) < 0.05
                if close_g(gt_grams, ext_grams) and close_g(gt_max_grams, ext_max_grams):
                    return True

    # Multi-pack with per-unit range: "12-330-355ml" vs "12-355ml"
    # Handles NxA-Bunit (GT range) vs NxCunit (EXT single within range)
    mp_range = re.match(r'^(\d+)-(\d+\.?\d*)-(\d+\.?\d*)(\w+)$', g)
    mp_single = re.match(r'^(\d+)-(\d+\.?\d*)(\w+)$', e)
    if mp_range and mp_single:
        if (mp_range.group(1) == mp_single.group(1) and
            mp_range.group(4) == mp_single.group(3) and
            float(mp_range.group(2)) <= float(mp_single.group(2)) <= float(mp_range.group(3))):
            return True
    # Also check reverse (GT single, EXT range)
    mp_range2 = re.match(r'^(\d+)-(\d+\.?\d*)-(\d+\.?\d*)(\w+)$', e)
    mp_single2 = re.match(r'^(\d+)-(\d+\.?\d*)(\w+)$', g)
    if mp_range2 and mp_single2:
        if (mp_range2.group(1) == mp_single2.group(1) and
            mp_range2.group(4) == mp_single2.group(3) and
            float(mp_range2.group(2)) <= float(mp_single2.group(2)) <= float(mp_range2.group(3))):
            return True

    # Multi-pack with weight vs count: "6-70g" matches "6un" (same item count)
    mp_weight = re.match(r'^(\d+)-(\d+\.?\d*)(g|kg|ml|l)$', g)
    count_un = re.match(r'^(\d+)un$', e)
    if mp_weight and count_un and mp_weight.group(1) == count_un.group(1):
        return True
    mp_weight2 = re.match(r'^(\d+)-(\d+\.?\d*)(g|kg|ml|l)$', e)
    count_un2 = re.match(r'^(\d+)un$', g)
    if mp_weight2 and count_un2 and mp_weight2.group(1) == count_un2.group(1):
        return True

    # Legacy: multi-pack with size range ("3-205-295g" matches "3-250g")
    range_match = re.match(r'(\d+)-(\d+\.?\d*)-(\d+\.?\d*)(\w+)', e)
    gt_simple = re.match(r'(\d+)-(\d+\.?\d*)(\w+)', g)
    if range_match and gt_simple:
        if (range_match.group(1) == gt_simple.group(1) and
            range_match.group(4) == gt_simple.group(3) and
            float(gt_simple.group(2)) >= float(range_match.group(2)) and
            float(gt_simple.group(2)) <= float(range_match.group(3))):
            return True
    return False


# ─── Main comparison logic ───────────────────────────────────────────────────

def make_empty_counts():
    return {
        "names": {"matched": 0, "gt_total": 0, "ext_total": 0},
        "origin": {"correct": 0, "gt_with": 0, "ext_with": 0, "false_positive": 0},
        "quantity": {"correct": 0, "gt_with": 0, "ext_with": 0},
        "price": {"correct": 0, "gt_with": 0, "ext_with": 0},
        "regular_price": {"correct": 0, "gt_with": 0, "ext_with": 0},
    }


def run_comparison():
    page_stats = []
    global_counts = make_empty_counts()
    retailer_stats = defaultdict(make_empty_counts)

    for gt_file, gt_path, out_path in PAIRS:
        with open(gt_path) as f:
            gt_products = json.load(f)["products"]
        with open(out_path) as f:
            ext_products = json.load(f)["products"]

        retailer = gt_file.split("_")[0]
        matches, unmatched_ext = match_products(gt_products, ext_products)

        page_errors = []
        page_name_matches = 0
        page_counts = {attr: {"correct": 0, "gt_with": 0, "ext_with": 0}
                       for attr in ("origin", "quantity", "price", "regular_price")}

        for gt, ext in matches:
            global_counts["names"]["gt_total"] += 1
            retailer_stats[retailer]["names"]["gt_total"] += 1

            if ext is None:
                page_errors.append(f"  MISSING product: '{gt['name']}'")
                # Count GT attributes as missed (recall denominator)
                if gt.get("origin") is not None and is_fresh_fruit_or_vegetable(gt["name"]):
                    global_counts["origin"]["gt_with"] += 1
                    retailer_stats[retailer]["origin"]["gt_with"] += 1
                    page_counts["origin"]["gt_with"] += 1
                for attr in ("quantity", "price", "regular_price"):
                    if gt.get(attr) is not None:
                        global_counts[attr]["gt_with"] += 1
                        retailer_stats[retailer][attr]["gt_with"] += 1
                        page_counts[attr]["gt_with"] += 1
                continue

            page_name_matches += 1
            global_counts["names"]["matched"] += 1
            retailer_stats[retailer]["names"]["matched"] += 1

            # ── Origin (fresh produce only) ──
            gt_origin = gt.get("origin")
            ext_origin = ext.get("origin")
            is_produce = is_fresh_fruit_or_vegetable(gt["name"])

            if gt_origin is not None and is_produce:
                global_counts["origin"]["gt_with"] += 1
                retailer_stats[retailer]["origin"]["gt_with"] += 1
                page_counts["origin"]["gt_with"] += 1
            if ext_origin is not None and is_produce:
                global_counts["origin"]["ext_with"] += 1
                retailer_stats[retailer]["origin"]["ext_with"] += 1
                page_counts["origin"]["ext_with"] += 1

            if gt_origin is not None and is_produce:
                if compare_origin(gt_origin, ext_origin):
                    global_counts["origin"]["correct"] += 1
                    retailer_stats[retailer]["origin"]["correct"] += 1
                    page_counts["origin"]["correct"] += 1
                else:
                    page_errors.append(f"  Origin mismatch: '{gt['name']}' GT='{gt_origin}' EXT='{ext_origin}'")
            elif gt_origin is None and ext_origin is not None:
                global_counts["origin"]["false_positive"] += 1

            # ── Quantity, Price, Regular Price ──
            for attr, compare_fn, label in [
                ("quantity", compare_quantity, "Quantity"),
                ("price", compare_price, "Price"),
                ("regular_price", lambda g, e: compare_price(g, e, tolerance=0.10), "Regular price"),
            ]:
                gt_val = gt.get(attr)
                ext_val = ext.get(attr)

                if gt_val is not None:
                    global_counts[attr]["gt_with"] += 1
                    retailer_stats[retailer][attr]["gt_with"] += 1
                    page_counts[attr]["gt_with"] += 1
                if ext_val is not None:
                    global_counts[attr]["ext_with"] += 1
                    retailer_stats[retailer][attr]["ext_with"] += 1
                    page_counts[attr]["ext_with"] += 1

                if gt_val is not None:
                    if compare_fn(gt_val, ext_val):
                        global_counts[attr]["correct"] += 1
                        retailer_stats[retailer][attr]["correct"] += 1
                        page_counts[attr]["correct"] += 1
                    else:
                        page_errors.append(f"  {label} mismatch: '{gt['name']}' GT={gt_val} EXT={ext_val}")

        # Count extra products for precision denominators
        global_counts["names"]["ext_total"] += len(ext_products)
        retailer_stats[retailer]["names"]["ext_total"] += len(ext_products)

        for ext in unmatched_ext:
            page_errors.append(f"  EXTRA product: '{ext['name']}'")
            # Extra products with attributes count toward ext_with (precision denominator)
            if ext.get("origin") is not None and is_fresh_fruit_or_vegetable(ext.get("name", "")):
                global_counts["origin"]["ext_with"] += 1
                retailer_stats[retailer]["origin"]["ext_with"] += 1
            for attr in ("quantity", "price", "regular_price"):
                if ext.get(attr) is not None:
                    global_counts[attr]["ext_with"] += 1
                    retailer_stats[retailer][attr]["ext_with"] += 1

        page_stats.append({
            "file": gt_file.replace("_gt.json", ""),
            "retailer": retailer,
            "gt_count": len(gt_products),
            "ext_count": len(ext_products),
            "name_matches": page_name_matches,
            "counts": page_counts,
            "errors": page_errors,
        })

    return global_counts, page_stats, retailer_stats


# ─── Metric computation ─────────────────────────────────────────────────────

def compute_rpf(correct, gt_total, ext_total):
    """Compute recall, precision, F-score. Returns (recall%, precision%, f-score%) or (None, None, None)."""
    recall = correct / gt_total * 100 if gt_total > 0 else None
    precision = correct / ext_total * 100 if ext_total > 0 else None
    if recall is not None and precision is not None and (recall + precision) > 0:
        fscore = 2 * recall * precision / (recall + precision)
    else:
        fscore = None
    return recall, precision, fscore


def fmt(val):
    """Format a percentage value or return N/A."""
    return f"{val:.1f}%" if val is not None else "N/A"


# ─── Report generation ──────────────────────────────────────────────────────

def generate_report(global_counts, page_stats, retailer_stats):
    gc = global_counts
    lines = []

    lines.append("# GPT-5.2 Train Set — Accuracy Report")
    lines.append("")
    lines.append(f"**Model**: OpenAI GPT-5.2")
    lines.append(f"**Train set**: {TRAIN_SET['name']}")
    lines.append(f"**Pages evaluated**: {len(page_stats)}")
    total_gt = sum(p['gt_count'] for p in page_stats)
    total_ext = sum(p['ext_count'] for p in page_stats)
    lines.append(f"**Total ground truth products**: {total_gt}")
    lines.append(f"**Total extracted products**: {total_ext}")
    lines.append("")

    # ── Overall metrics ──
    lines.append("## Overall Metrics")
    lines.append("")
    lines.append("| Attribute | Correct | GT Total | EXT Total | Recall | Precision | F-score |")
    lines.append("|-----------|---------|----------|-----------|--------|-----------|---------|")

    # Names
    nr, np_, nf = compute_rpf(gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    lines.append(f"| **Product Names** | {gc['names']['matched']} | {gc['names']['gt_total']} | {gc['names']['ext_total']} | **{fmt(nr)}** | **{fmt(np_)}** | **{fmt(nf)}** |")

    # Other attributes
    attr_labels = [
        ("origin", "Origins (produce)"),
        ("quantity", "Quantities"),
        ("price", "Sale Prices"),
        ("regular_price", "Regular Prices"),
    ]
    for attr, label in attr_labels:
        r, p, f = compute_rpf(gc[attr]["correct"], gc[attr]["gt_with"], gc[attr]["ext_with"])
        lines.append(f"| **{label}** | {gc[attr]['correct']} | {gc[attr]['gt_with']} | {gc[attr]['ext_with']} | **{fmt(r)}** | **{fmt(p)}** | **{fmt(f)}** |")

    lines.append("")
    lines.append(f"> Origin false positives (extraction added origin where GT has none): {gc['origin']['false_positive']}")
    lines.append("")

    # ── Per-retailer metrics ──
    lines.append("## Metrics by Retailer")
    lines.append("")

    for p in page_stats:
        retailer = p["retailer"]
        rs = retailer_stats[retailer]
        lines.append(f"### {retailer.capitalize()} — {p['file']}")
        lines.append("")
        lines.append(f"GT: {p['gt_count']} products, Extracted: {p['ext_count']}, Matched: {p['name_matches']}")
        lines.append("")
        lines.append("| Attribute | Recall | Precision | F-score |")
        lines.append("|-----------|--------|-----------|---------|")

        # Names
        nr, np_, nf = compute_rpf(rs["names"]["matched"], rs["names"]["gt_total"], rs["names"]["ext_total"])
        lines.append(f"| Product Names | {fmt(nr)} | {fmt(np_)} | {fmt(nf)} |")

        for attr, label in attr_labels:
            r, p_val, f = compute_rpf(rs[attr]["correct"], rs[attr]["gt_with"], rs[attr]["ext_with"])
            lines.append(f"| {label} | {fmt(r)} | {fmt(p_val)} | {fmt(f)} |")

        lines.append("")

    # ── Comparison with GPT-4o ──
    lines.append("## Comparison with Previous Benchmark (GPT-4o, 20260205)")
    lines.append("")
    lines.append("| Attribute | GPT-4o (20260205) | GPT-5.2 (20260212) | Change |")
    lines.append("|-----------|-------------------|--------------------|---------| ")

    prev = {"name_recall": 97.2, "name_prec": 90.9, "origins": 92.1, "qty": 85.1, "prices": 94.2, "reg_prices": 71.7}

    def delta(new, old):
        if new is None:
            return "N/A"
        d = new - old
        return f"+{d:.1f}pp" if d > 0 else (f"{d:.1f}pp" if d < 0 else "0")

    name_r, name_p, _ = compute_rpf(gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    origin_r = gc["origin"]["correct"] / gc["origin"]["gt_with"] * 100 if gc["origin"]["gt_with"] > 0 else 0
    qty_r = gc["quantity"]["correct"] / gc["quantity"]["gt_with"] * 100 if gc["quantity"]["gt_with"] > 0 else 0
    price_r = gc["price"]["correct"] / gc["price"]["gt_with"] * 100 if gc["price"]["gt_with"] > 0 else 0
    regprice_r = gc["regular_price"]["correct"] / gc["regular_price"]["gt_with"] * 100 if gc["regular_price"]["gt_with"] > 0 else 0

    lines.append(f"| Name Recall | {prev['name_recall']:.1f}% | {fmt(name_r)} | {delta(name_r, prev['name_recall'])} |")
    lines.append(f"| Name Precision | {prev['name_prec']:.1f}% | {fmt(name_p)} | {delta(name_p, prev['name_prec'])} |")
    lines.append(f"| Origins | {prev['origins']:.1f}% | {origin_r:.1f}% | {delta(origin_r, prev['origins'])} |")
    lines.append(f"| Quantities | {prev['qty']:.1f}% | {qty_r:.1f}% | {delta(qty_r, prev['qty'])} |")
    lines.append(f"| Sale Prices | {prev['prices']:.1f}% | {price_r:.1f}% | {delta(price_r, prev['prices'])} |")
    lines.append(f"| Regular Prices | {prev['reg_prices']:.1f}% | {regprice_r:.1f}% | {delta(regprice_r, prev['reg_prices'])} |")
    lines.append("")

    # ── Detailed errors ──
    lines.append("## Detailed Errors by Page")
    lines.append("")

    for p in page_stats:
        lines.append(f"### {p['file']}")
        lines.append("")
        lines.append(f"GT products: {p['gt_count']}, Extracted: {p['ext_count']}, Matched: {p['name_matches']}")
        lines.append("")
        if p["errors"]:
            lines.append("```")
            for err in p["errors"]:
                lines.append(err)
            lines.append("```")
        else:
            lines.append("No errors detected.")
        lines.append("")

    return "\n".join(lines)


# ─── Main ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    global_counts, page_stats, retailer_stats = run_comparison()
    report = generate_report(global_counts, page_stats, retailer_stats)

    output_path = os.path.join(TRAIN_DIR, "ACCURACY_REPORT.md")
    with open(output_path, "w") as f:
        f.write(report)

    print(f"Report written to {output_path}")
    print()

    gc = global_counts
    print("=== GPT-5.2 TRAIN SET BENCHMARK ===")
    print(f"{'Attribute':<20} {'Recall':>8} {'Precision':>10} {'F-score':>9}")
    print("-" * 50)

    nr, np_, nf = compute_rpf(gc["names"]["matched"], gc["names"]["gt_total"], gc["names"]["ext_total"])
    print(f"{'Names':<20} {fmt(nr):>8} {fmt(np_):>10} {fmt(nf):>9}")

    for attr, label in [("origin", "Origins"), ("quantity", "Quantities"),
                        ("price", "Sale Prices"), ("regular_price", "Reg. Prices")]:
        r, p, f = compute_rpf(gc[attr]["correct"], gc[attr]["gt_with"], gc[attr]["ext_with"])
        print(f"{label:<20} {fmt(r):>8} {fmt(p):>10} {fmt(f):>9}")
