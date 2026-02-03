#!/usr/bin/env python3
"""
Test Step 2 (Extract Origins) Performance

Compares extraction results with ground truth and calculates accuracy.
"""

import sys
from pathlib import Path
from PIL import Image
from pdf2image import convert_from_path
from dotenv import load_dotenv
from difflib import SequenceMatcher

load_dotenv()
Image.MAX_IMAGE_PIXELS = None

sys.path.insert(0, str(Path(__file__).parent))

from src.test.step1_extract_names import extract_names
from src.test.step2_extract_origins import extract_origins


# Ground truth: (name, origin) pairs
# Origin is "N/A" for non-produce items
GROUND_TRUTH_PAGE_1 = [
    ("Rôti de filet mignon de boeuf frais", "N/A"),
    ("Raisins verts, rouges, noires sans pépins", "Afrique du Sud"),
    ("Oranges Cara Cara ou sanguine", "États-Unis"),
    ("Pilons de poulet", "N/A"),
    ("Brocoli couronne ou champignons blancs", "États-Unis, Mexique, Canada"),
    ("Poivrons verts ou tomates italiennes", "Canada, États-Unis, Mexique"),
    ("Darnes de thon", "N/A"),
    ("Gigot d'agneau raccourci frais", "N/A"),
    ("Oeufs blanc moyens Burnbrae", "N/A"),
    ("Roti de palette de veau de grain", "N/A"),
    ("Sardine fraîche", "N/A"),
    ("Fromage Alexis de Portneuf", "N/A"),
    ("Fromage fondue Emmi", "N/A"),
    ("Fromage raclette Monsieur Gustav", "N/A"),
    ("Prosciutto Marc Angelo", "N/A"),
    ("Pâté au poulet ou tourtière St-Hubert", "N/A"),
    ("Noix de grenoble ou mélange oriental Cedar", "N/A"),
    ("Jambon blanc Première Moisson", "N/A"),
    ("Combo poulet grillé", "N/A"),
    ("Eau de source naturelle Eska", "N/A"),
    ("Huile d'olive extra vierge Cleopatra", "N/A"),
    ("Épinard haché congelé ou okra Cedar", "N/A"),
    ("Café en grain Lavazza", "N/A"),
    ("Pâtes DeCecco ou coulis de tomates italiennes Cesar", "N/A"),
    ("Vinaigrette Le Grec", "N/A"),
    ("Bar brownie Leclerc chocomax", "N/A"),
    ("Boissons de soya biologique Natur-a", "N/A"),
    ("Riz basmati Kubba ou Phoenicia 555", "N/A"),
    ("Ketchup Heinz", "N/A"),
    ("Frite Cavendish ou pomme de terre Cedar", "N/A"),
]

GROUND_TRUTH_PAGE_7 = [
    ("Citron Meyer", "États-Unis"),
    ("Citrons", "États-Unis, Afrique du Sud"),
    ("Citrons", "États-Unis, Égypte"),  # 2lb version
    ("Limettes", "Mexique"),
    ("Tangelo Minneola", "États-Unis"),
    ("Oranges Cara Cara", "États-Unis"),
    ("Oranges Navel", "Afrique du Sud"),
    ("Oranges sanguines", "États-Unis"),
    ("Pomelo", "Chine"),
    ("Pamplemousse Rose", "Turquie"),
    ("Clémentines avec feuilles", "Espagne"),
    ("Mandarines Sumo", "États-Unis"),
    ("Clémentines", "Maroc"),  # 3lb bag
    ("Limes", "Mexique"),  # 1lb bag
    ("Pamplemousse Rose", "États-Unis"),  # 3lb bag
    ("Oranges", "Afrique du Sud"),  # 3lb bag
]


def normalize_origin(origin: str) -> set:
    """Normalize origin string to set of countries for comparison."""
    if not origin or origin.upper() == "N/A":
        return set()

    # Split by comma and normalize
    countries = [c.strip().lower() for c in origin.split(",")]

    # Normalize common variations
    normalized = set()
    for c in countries:
        c = c.replace("é", "e").replace("è", "e")
        c = c.replace("etats-unis", "usa").replace("états-unis", "usa")
        c = c.replace("egypte", "egypt").replace("égypte", "egypt")
        normalized.add(c)

    return normalized


def origins_match(extracted: str, expected: str) -> bool:
    """Check if extracted origin matches expected origin."""
    ext_set = normalize_origin(extracted)
    exp_set = normalize_origin(expected)

    # Both N/A
    if not ext_set and not exp_set:
        return True

    # One is N/A, other is not
    if not ext_set or not exp_set:
        return False

    # Check if sets are equal (order doesn't matter)
    return ext_set == exp_set


def name_similarity(a: str, b: str) -> float:
    """Calculate similarity ratio between two product names."""
    a_norm = a.lower().strip()
    b_norm = b.lower().strip()
    # Normalize accents
    for old, new in [("é", "e"), ("è", "e"), ("ê", "e"), ("à", "a"), ("â", "a"),
                     ("î", "i"), ("ï", "i"), ("ô", "o"), ("û", "u"), ("ù", "u"),
                     ("ç", "c"), ("œ", "oe")]:
        a_norm = a_norm.replace(old, new)
        b_norm = b_norm.replace(old, new)
    return SequenceMatcher(None, a_norm, b_norm).ratio()


def calculate_origin_performance(extracted_products: list, ground_truth: list):
    """
    Calculate origin extraction performance.

    Matches by name similarity (not index) to handle different extraction orders.
    For duplicate product names, prioritizes origin matching to avoid swaps.

    Args:
        extracted_products: List of dicts with 'name' and optionally 'origin'
        ground_truth: List of (name, origin) tuples
    """
    correct = 0
    incorrect = 0
    details = []

    # Track which extracted products have been matched
    matched_ext_indices = set()

    # For each ground truth item, find best matching extracted product
    for gt_name, gt_origin in ground_truth:
        best_match_idx = None
        best_score = 0
        best_ext_name = None
        best_ext_origin = None
        best_origin_matches = False

        # Find best matching extracted product by name, preferring origin match
        for idx, ext_prod in enumerate(extracted_products):
            if idx in matched_ext_indices:
                continue

            ext_name = ext_prod.get('name', '')
            ext_origin = ext_prod.get('origin', 'N/A')
            score = name_similarity(gt_name, ext_name)
            origin_matches = origins_match(ext_origin, gt_origin)

            # Decision logic for best match:
            # 1. Higher name similarity wins (if difference > 0.1)
            # 2. If name similarity is close (<= 0.1), prefer origin match
            # 3. If both are close and same origin status, prefer higher score
            should_update = False
            if best_match_idx is None:
                should_update = True
            elif score > best_score + 0.1:
                # Significantly better name match
                should_update = True
            elif score >= best_score - 0.1:
                # Close name match - prefer origin match
                if origin_matches and not best_origin_matches:
                    should_update = True
                elif origin_matches == best_origin_matches and score > best_score:
                    should_update = True

            if should_update:
                best_score = score
                best_match_idx = idx
                best_ext_name = ext_name
                best_ext_origin = ext_origin
                best_origin_matches = origin_matches

        # Check if we found a good match (threshold 0.7)
        if best_match_idx is not None and best_score >= 0.7:
            matched_ext_indices.add(best_match_idx)
            is_correct = origins_match(best_ext_origin, gt_origin)

            if is_correct:
                correct += 1
                details.append((gt_name, gt_origin, best_ext_origin, "✅"))
            else:
                incorrect += 1
                details.append((gt_name, gt_origin, best_ext_origin, "❌"))
        else:
            # No match found - count as incorrect
            incorrect += 1
            details.append((gt_name, gt_origin, "(not found)", "❌"))

    total = len(ground_truth)
    accuracy = correct / total if total > 0 else 0

    return {
        "correct": correct,
        "incorrect": incorrect,
        "total": total,
        "accuracy": accuracy,
        "details": details
    }


def test_page(page_num: int, image: Image.Image, ground_truth: list, provider: str = "openai"):
    """Test step 1 + step 2 on a single page."""
    print("=" * 80)
    print(f"TESTING PAGE {page_num}")
    print("=" * 80)
    print()

    # Step 1: Extract names
    print("--- STEP 1: Extract Names ---")
    data = {
        "retailer": "adonis",
        "date": "20260122",
        "page": page_num,
        "products": []
    }

    data = extract_names(image, data, debug=True, provider=provider)

    # Step 2: Extract origins
    print()
    print("--- STEP 2: Extract Origins ---")
    data = extract_origins(image, data, debug=True, provider=provider)

    # Calculate performance
    perf = calculate_origin_performance(data.get('products', []), ground_truth)

    # Print results
    print()
    print("-" * 80)
    print(f"ORIGIN EXTRACTION PERFORMANCE - PAGE {page_num}")
    print("-" * 80)
    print()
    print(f"📊 Correct: {perf['correct']}/{perf['total']}")
    print(f"📊 Incorrect: {perf['incorrect']}/{perf['total']}")
    print()
    print(f"📈 ACCURACY: {perf['accuracy']:.1%}")
    print()

    # Show details
    print("DETAILS:")
    for gt_name, gt_origin, ext_origin, status in perf['details']:
        if status == "✅":
            print(f"   {status} {gt_name[:40]:<40} | Expected: {gt_origin:<25} | Got: {ext_origin}")
        else:
            print(f"   {status} {gt_name[:40]:<40} | Expected: {gt_origin:<25} | Got: {ext_origin}")
    print()

    return perf


def main():
    print("=" * 80)
    print("STEP 2 PERFORMANCE TEST - EXTRACT ORIGINS")
    print("=" * 80)
    print()

    # Load PDF
    pdf_path = Path("data/flyers/adonis_20260122.pdf")
    print(f"📄 Loading PDF: {pdf_path}")
    images = convert_from_path(pdf_path, dpi=300, fmt='jpeg')
    print(f"   {len(images)} pages loaded")
    print()

    # Test page 1
    perf_page1 = test_page(1, images[0], GROUND_TRUTH_PAGE_1, provider="openai")

    print()
    print()

    # Test page 7
    perf_page7 = test_page(7, images[6], GROUND_TRUTH_PAGE_7, provider="openai")

    # Overall summary
    print()
    print("=" * 80)
    print("OVERALL SUMMARY")
    print("=" * 80)
    print()

    total_correct = perf_page1['correct'] + perf_page7['correct']
    total_items = perf_page1['total'] + perf_page7['total']
    overall_accuracy = total_correct / total_items if total_items > 0 else 0

    print(f"Page 1: Accuracy={perf_page1['accuracy']:.1%} ({perf_page1['correct']}/{perf_page1['total']})")
    print(f"Page 7: Accuracy={perf_page7['accuracy']:.1%} ({perf_page7['correct']}/{perf_page7['total']})")
    print()
    print(f"OVERALL: Accuracy={overall_accuracy:.1%} ({total_correct}/{total_items})")
    print()


if __name__ == "__main__":
    main()
