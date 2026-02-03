#!/usr/bin/env python3
"""
Test Step 1 (Extract Names) Performance

Compares extraction results with ground truth and calculates:
- Precision: correct / extracted
- Recall: correct / expected
- F1 Score: 2 * (precision * recall) / (precision + recall)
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


# Ground truth extracted from RTF files
GROUND_TRUTH_PAGE_1 = [
    "Rôti de filet mignon de boeuf frais",
    "Raisins verts, rouges, noires sans pépins",
    "Oranges Cara Cara ou sanguine",
    "Pilons de poulet",
    "Brocoli couronne ou champignons blancs",
    "Poivrons verts ou tomates italiennes",
    "Darnes de thon",
    "Gigot d'agneau raccourci frais",
    "Oeufs blanc moyens Burnbrae",
    "Roti de palette de veau de grain",
    "Sardine fraîche",
    "Fromage Alexis de Portneuf",
    "Fromage fondue Emmi",
    "Fromage raclette Monsieur Gustav",
    "Prosciutto Marc Angelo",
    "Pâté au poulet ou tourtière St-Hubert",
    "Noix de grenoble ou mélange oriental Cedar",
    "Jambon blanc Première Moisson",
    "Combo poulet grillé",
    "Eau de source naturelle Eska",
    "Huile d'olive extra vierge Cleopatra",
    "Épinard haché congelé ou okra Cedar",
    "Café en grain Lavazza",
    "Pâtes DeCecco ou coulis de tomates italiennes Cesar",
    "Vinaigrette Le Grec",
    "Bar brownie Leclerc chocomax",
    "Boissons de soya biologique Natur-a",
    "Riz basmati Kubba ou Phoenicia 555",
    "Ketchup Heinz",
    "Frite Cavendish ou pomme de terre Cedar",
]

GROUND_TRUTH_PAGE_7 = [
    "Citron Meyer",
    "Citrons",
    "Citrons",  # 2lb version
    "Limettes",
    "Tangelo Minneola",
    "Oranges Cara Cara",
    "Oranges Navel",
    "Oranges sanguines",
    "Pomelo",
    "Pamplemousse Rose",
    "Clémentines avec feuilles",
    "Mandarines Sumo",
    "Clémentines",  # 3lb bag - "sac" not needed, weight captured in step 3
    "Limes",        # 1lb bag
    "Pamplemousse Rose",  # 3lb bag (distinct from bulk by weight)
    "Oranges",      # 3lb bag
]


def normalize_name(name: str) -> str:
    """Normalize product name for comparison"""
    name = name.lower().strip()
    # Remove common variations
    name = name.replace("é", "e").replace("è", "e").replace("ê", "e")
    name = name.replace("à", "a").replace("â", "a")
    name = name.replace("î", "i").replace("ï", "i")
    name = name.replace("ô", "o")
    name = name.replace("û", "u").replace("ù", "u")
    name = name.replace("ç", "c")
    name = name.replace("œ", "oe")
    name = name.replace("'", "'").replace("'", "'")
    return name


def similarity(a: str, b: str) -> float:
    """Calculate similarity ratio between two strings"""
    return SequenceMatcher(None, normalize_name(a), normalize_name(b)).ratio()


def find_best_match(extracted: str, ground_truth: list, threshold: float = 0.8) -> tuple:
    """Find best matching ground truth item for an extracted name"""
    best_match = None
    best_score = 0

    for gt in ground_truth:
        score = similarity(extracted, gt)
        if score > best_score:
            best_score = score
            best_match = gt

    if best_score >= threshold:
        return best_match, best_score
    return None, best_score


def calculate_performance(extracted_names: list, ground_truth: list, threshold: float = 0.8):
    """
    Calculate precision, recall, and F1 score

    Handles duplicate products correctly (same name can appear multiple times).

    Returns dict with:
    - precision: correct / extracted
    - recall: correct / expected
    - f1: harmonic mean
    - matches: list of (extracted, ground_truth, score)
    - false_positives: extracted but not in ground truth
    - false_negatives: in ground truth but not extracted
    """
    matches = []
    false_positives = []

    # Track which ground truth indices have been matched (to handle duplicates)
    matched_gt_indices = set()

    # For each extracted name, find best match in remaining ground truth
    for ext_name in extracted_names:
        best_match = None
        best_score = 0
        best_idx = None

        # Find best match among unmatched ground truth items
        for idx, gt in enumerate(ground_truth):
            if idx in matched_gt_indices:
                continue
            score = similarity(ext_name, gt)
            if score > best_score:
                best_score = score
                best_match = gt
                best_idx = idx

        if best_match and best_score >= threshold:
            matches.append((ext_name, best_match, best_score))
            matched_gt_indices.add(best_idx)
        else:
            false_positives.append((ext_name, best_score))

    # Find false negatives (ground truth indices not matched)
    false_negatives = [ground_truth[i] for i in range(len(ground_truth)) if i not in matched_gt_indices]

    # Calculate metrics
    true_positives = len(matches)
    precision = true_positives / len(extracted_names) if extracted_names else 0
    recall = true_positives / len(ground_truth) if ground_truth else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "true_positives": true_positives,
        "false_positives_count": len(false_positives),
        "false_negatives_count": len(false_negatives),
        "extracted_count": len(extracted_names),
        "expected_count": len(ground_truth),
        "matches": matches,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
    }


def test_page(page_num: int, image: Image.Image, ground_truth: list, provider: str = "openai"):
    """Test step 1 on a single page"""
    print("=" * 80)
    print(f"TESTING PAGE {page_num}")
    print("=" * 80)
    print()

    # Run extraction
    data = {
        "retailer": "adonis",
        "date": "20260122",
        "page": page_num,
        "products": []
    }

    result = extract_names(image, data, debug=True, provider=provider)

    # Get extracted names
    extracted_names = [p['name'] for p in result.get('products', [])]

    # Calculate performance
    perf = calculate_performance(extracted_names, ground_truth)

    # Print results
    print()
    print("-" * 80)
    print(f"PERFORMANCE METRICS - PAGE {page_num}")
    print("-" * 80)
    print()
    print(f"📊 Extracted: {perf['extracted_count']} products")
    print(f"📊 Expected:  {perf['expected_count']} products")
    print()
    print(f"✅ True Positives:  {perf['true_positives']}")
    print(f"❌ False Positives: {perf['false_positives_count']}")
    print(f"❌ False Negatives: {perf['false_negatives_count']}")
    print()
    print(f"📈 PRECISION: {perf['precision']:.1%}")
    print(f"📈 RECALL:    {perf['recall']:.1%}")
    print(f"📈 F1 SCORE:  {perf['f1']:.1%}")
    print()

    # Show matches
    if perf['matches']:
        print("✅ MATCHES:")
        for ext, gt, score in perf['matches']:
            if score < 1.0:
                print(f"   '{ext}' ↔ '{gt}' (similarity: {score:.0%})")
            else:
                print(f"   '{ext}' ✓")
        print()

    # Show false positives (extracted but not expected)
    if perf['false_positives']:
        print("❌ FALSE POSITIVES (extracted but not in ground truth):")
        for ext, score in perf['false_positives']:
            print(f"   '{ext}'")
        print()

    # Show false negatives (expected but not extracted)
    if perf['false_negatives']:
        print("❌ FALSE NEGATIVES (expected but not extracted):")
        for fn in perf['false_negatives']:
            print(f"   '{fn}'")
        print()

    return perf


def main():
    print("=" * 80)
    print("STEP 1 PERFORMANCE TEST - EXTRACT NAMES")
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

    total_tp = perf_page1['true_positives'] + perf_page7['true_positives']
    total_extracted = perf_page1['extracted_count'] + perf_page7['extracted_count']
    total_expected = perf_page1['expected_count'] + perf_page7['expected_count']

    overall_precision = total_tp / total_extracted if total_extracted else 0
    overall_recall = total_tp / total_expected if total_expected else 0
    overall_f1 = 2 * overall_precision * overall_recall / (overall_precision + overall_recall) if (overall_precision + overall_recall) > 0 else 0

    print(f"Page 1: Precision={perf_page1['precision']:.1%}, Recall={perf_page1['recall']:.1%}, F1={perf_page1['f1']:.1%}")
    print(f"Page 7: Precision={perf_page7['precision']:.1%}, Recall={perf_page7['recall']:.1%}, F1={perf_page7['f1']:.1%}")
    print()
    print(f"OVERALL: Precision={overall_precision:.1%}, Recall={overall_recall:.1%}, F1={overall_f1:.1%}")
    print()


if __name__ == "__main__":
    main()
