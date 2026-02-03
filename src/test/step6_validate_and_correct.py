#!/usr/bin/env python3
"""
ÉTAPE 6: Validation et correction automatique

Objectif: Identifier et corriger les erreurs d'extraction
Stratégie:
1. Validation croisée avec un deuxième appel VLM
2. Calcul de scoring de confiance pour chaque champ
3. Correction ciblée des champs problématiques
"""

import base64
import json
from io import BytesIO
from typing import Dict, List, Tuple
from PIL import Image

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.ocr_llm import LLMOCRExtractor


def validate_and_correct(image: Image.Image, data: Dict, debug: bool = False, provider: str = "openai") -> Dict:
    """
    Valide et corrige les extractions avec un deuxième appel VLM

    Args:
        image: Image PIL de la page
        data: Dictionnaire avec produits déjà extraits
        debug: Mode debug
        provider: Provider VLM

    Returns:
        data: Dictionnaire mis à jour avec corrections et scores de confiance
    """
    print("🔍 VALIDATION ET CORRECTION AUTOMATIQUE")
    print()

    products = data.get('products', [])

    if not products:
        print("⚠️  Aucun produit à valider")
        return data

    # Initialize VLM
    if provider == "anthropic":
        vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-5-20250929")
    else:
        vlm = LLMOCRExtractor(provider="openai", model="gpt-4o")

    # Encode image
    img_base64 = _encode_image(image)

    # Build validation prompt with extracted data
    prompt = _build_validation_prompt(products)

    try:
        if debug:
            print("📞 Appel VLM pour validation croisée...")

        response = vlm._call_llm(img_base64, prompt, max_tokens=3000)

        # Parse validation response
        validation_results = _parse_validation_response(response, debug=debug)

        # Apply corrections
        corrected_products = _apply_corrections(products, validation_results, debug=debug)

        # Update data
        data['products'] = corrected_products
        data['validation_metadata'] = {
            'validated': True,
            'corrections_applied': len(validation_results.get('corrections', [])),
            'confidence_scores': validation_results.get('confidence_scores', {})
        }

        if debug:
            print(f"✅ {len(corrected_products)} produits validés et corrigés")
            print()

        return data

    except Exception as e:
        print(f"❌ Erreur lors de la validation: {e}")
        import traceback
        traceback.print_exc()
        return data


def _encode_image(image: Image.Image, max_size_mb: float = 4.5) -> str:
    """Encode image to base64 with compression"""
    max_bytes = int(max_size_mb * 1024 * 1024)

    pixels = image.width * image.height
    if pixels > 10_000_000:
        scale = 0.6
    elif pixels > 5_000_000:
        scale = 0.75
    else:
        scale = 1.0

    attempts = [
        (scale, 85),
        (scale * 0.9, 80),
        (scale * 0.8, 75),
        (scale * 0.7, 70),
    ]

    for img_scale, quality in attempts:
        buffered = BytesIO()

        if img_scale < 1.0:
            new_size = (int(image.width * img_scale), int(image.height * img_scale))
            img = image.resize(new_size, Image.Resampling.LANCZOS)
        else:
            img = image

        img.save(buffered, format="JPEG", quality=quality)
        size = buffered.tell()

        if size <= max_bytes:
            print(f"   📦 Image compressée: {img.width}x{img.height} (scale={img_scale:.2f}, quality={quality}, size={size/1024/1024:.2f}MB)")
            return base64.b64encode(buffered.getvalue()).decode('utf-8')

    # Last resort
    buffered = BytesIO()
    small_img = image.resize((int(image.width * 0.4), int(image.height * 0.4)), Image.Resampling.LANCZOS)
    small_img.save(buffered, format="JPEG", quality=50)
    return base64.b64encode(buffered.getvalue()).decode('utf-8')


def _build_validation_prompt(products: List[Dict]) -> str:
    """Construit un prompt de validation avec les données extraites"""

    # Format extracted data for validation
    products_summary = []
    for i, p in enumerate(products, 1):
        summary = f"{i}. {p.get('name', 'N/A')}"
        if p.get('quantity'):
            summary += f" | Quantité: {p['quantity']}"
        if p.get('price'):
            summary += f" | Prix: {p['price']}"
        if p.get('origin'):
            summary += f" | Origine: {p['origin']}"
        if p.get('regular_price'):
            summary += f" | Prix rég: {p['regular_price']}"
        products_summary.append(summary)

    products_text = "\n".join(products_summary)

    prompt = f"""VALIDATION CROISÉE - CIRCULAIRE D'ÉPICERIE

Tu vois une page de circulaire d'épicerie. Des données ont déjà été extraites par un autre système.
Ta mission est de VALIDER et CORRIGER ces extractions.

📋 DONNÉES EXTRAITES À VALIDER:
{products_text}

🎯 TA MISSION:

1. **Vérifie CHAQUE produit** en comparant avec l'image
2. **Identifie les erreurs** dans:
   - Noms de produits (incomplets, incorrects, mal orthographiés)
   - Quantités (manquantes, incorrectes)
   - Prix en vente (manquants, incorrects)
   - Origines (manquantes pour fruits/légumes, incorrectes)
   - Prix réguliers (manquants, incorrects)

3. **Pour chaque erreur détectée**, fournis:
   - Le numéro du produit (1-based index)
   - Le champ problématique ("name", "quantity", "price", "origin", "regular_price")
   - La valeur correcte
   - Score de confiance (0-100)

4. **Détecte les produits manquants** qui sont dans l'image mais pas dans la liste

📝 FORMAT JSON DE RÉPONSE:

{{
  "corrections": [
    {{
      "product_index": 1,
      "field": "name",
      "current_value": "Fondue St-Hubert",
      "corrected_value": "Pâté au poulet ou tourtière St-Hubert",
      "confidence": 95,
      "reason": "Le nom complet inclut 'pâté au poulet ou tourtière'"
    }},
    {{
      "product_index": 2,
      "field": "quantity",
      "current_value": "unité",
      "corrected_value": "30",
      "confidence": 98,
      "reason": "La quantité affichée est '30' pas 'unité'"
    }}
  ],
  "missing_products": [
    {{
      "name": "Fromage Alexis de Portneuf",
      "reason": "Visible dans l'image mais absent de la liste"
    }}
  ],
  "validation_summary": {{
    "total_products_validated": {len(products)},
    "errors_found": 0,
    "high_confidence_corrections": 0,
    "products_needing_attention": []
  }}
}}

⚠️ RÈGLES CRITIQUES:

1. **Noms complets obligatoires**: "Pâté au poulet ou tourtière St-Hubert" pas "Fondue St-Hubert"
2. **Quantités précises**: "30" pas "unité" si le nombre est affiché
3. **Prix réguliers**: Vérifie qu'AUCUN produit ne manque son prix régulier
4. **Origines**: Seulement pour fruits/légumes, NULL pour autres produits
5. **Sois conservateur**: Ne corrige que si tu es sûr (confiance > 80)

🚨 FOCUS PRIORITAIRE: Noms complets et prix réguliers manquants!
"""

    return prompt


def _parse_validation_response(response, debug: bool = False) -> Dict:
    """Parse la réponse de validation"""
    if debug:
        print("📝 Parsing de la réponse de validation...")

    try:
        if isinstance(response, dict):
            return response
        elif isinstance(response, str):
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())

        return {
            "corrections": [],
            "missing_products": [],
            "validation_summary": {}
        }

    except Exception as e:
        if debug:
            print(f"⚠️  Erreur de parsing: {e}")
        return {
            "corrections": [],
            "missing_products": [],
            "validation_summary": {}
        }


def _apply_corrections(products: List[Dict], validation_results: Dict, debug: bool = False) -> List[Dict]:
    """Applique les corrections aux produits"""

    corrections = validation_results.get('corrections', [])

    if not corrections:
        if debug:
            print("✅ Aucune correction nécessaire")
        return products

    if debug:
        print(f"🔧 Application de {len(corrections)} correction(s)...")

    # Apply high-confidence corrections (>80)
    corrected_count = 0
    for correction in corrections:
        confidence = correction.get('confidence', 0)

        if confidence < 80:
            if debug:
                print(f"   ⏭️  Skip correction (confiance trop basse: {confidence})")
            continue

        product_index = correction.get('product_index', 0) - 1  # Convert to 0-based
        field = correction.get('field')
        corrected_value = correction.get('corrected_value')

        if 0 <= product_index < len(products) and field and corrected_value is not None:
            products[product_index][field] = corrected_value
            corrected_count += 1

            if debug:
                print(f"   ✅ Produit {product_index + 1}: {field} = {corrected_value} (confiance: {confidence})")

    if debug:
        print(f"✅ {corrected_count} correction(s) appliquée(s)")
        print()

    return products


if __name__ == "__main__":
    # Test standalone
    from pdf2image import convert_from_path
    from dotenv import load_dotenv

    load_dotenv()
    Image.MAX_IMAGE_PIXELS = None

    # Load test data
    test_data = {
        "retailer": "adonis",
        "date": "20260122",
        "page": 1,
        "products": [
            {"name": "Fondue St-Hubert", "quantity": "unité", "price": 7.99},
            {"name": "Oeufs blanc moyens Burnbrae", "quantity": "unité", "price": 8.75}
        ]
    }

    pdf_path = Path("data/flyers/adonis_20260122.pdf")
    images = convert_from_path(pdf_path, dpi=300, first_page=1, last_page=1, fmt='jpeg')
    page1 = images[0]

    result = validate_and_correct(page1, test_data, debug=True, provider="openai")

    print(json.dumps(result, indent=2, ensure_ascii=False))
