#!/usr/bin/env python3
"""
ÉTAPE 3: Extraction des quantités pour chaque produit

Objectif: 100% de précision sur les quantités
Stratégie: VLM ultra-ciblé qui lit le JSON existant et match chaque produit dans l'ordre
"""

import base64
import json
from io import BytesIO
from typing import Dict, List
from PIL import Image

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.ocr_llm import LLMOCRExtractor


def extract_quantities(image: Image.Image, data: Dict, debug: bool = False, provider: str = "openai") -> Dict:
    """
    Extrait les quantités pour chaque produit

    Uses section bounds from step 1 to process products per zone for better accuracy.

    Args:
        image: Image PIL de la page
        data: Dictionnaire avec products (contenant déjà les noms et origines)
        debug: Mode debug
        provider: Provider VLM ("openai" ou "anthropic")

    Returns:
        data: Dictionnaire mis à jour avec quantity ajouté à chaque produit
    """
    print("🎯 MISSION: Extraire les QUANTITÉS pour tous les produits (100% précision)")
    print()

    products = data.get('products', [])

    if not products:
        print("⚠️  Aucun produit à traiter")
        return data

    # Initialize VLM
    if provider == "anthropic":
        vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-5-20250929")
    else:
        vlm = LLMOCRExtractor(provider="openai", model="gpt-4o")

    # Check if products have section bounds from step 1
    has_sections = any('_section_bounds' in p for p in products)

    if has_sections:
        # Process by sections for better accuracy
        return _extract_quantities_by_section(image, data, vlm, debug=debug)

    # Fallback: process whole image
    img_base64 = _encode_image(image)

    # Build product list for prompt
    product_names = [p['name'] for p in products]
    product_list_str = "\n".join([f"{i+1}. {name}" for i, name in enumerate(product_names)])

    # Ultra-focused prompt for quantities ONLY
    prompt = f"""CIRCULAIRE D'ÉPICERIE - EXTRACTION DES QUANTITÉS UNIQUEMENT

Tu vois une PAGE COMPLÈTE d'une circulaire d'épicerie québécoise.

🎯 MISSION ULTRA-CIBLÉE: Pour CHAQUE produit listé ci-dessous, trouver UNIQUEMENT sa QUANTITÉ.

⚠️ IMPORTANT: Tu dois SEULEMENT extraire les QUANTITÉS, PAS les prix, PAS les origines, PAS les noms!

📋 LISTE DES {len(product_names)} PRODUITS (dans l'ordre GAUCHE → DROITE, HAUT → BAS):

{product_list_str}

📝 STRATÉGIE POUR TROUVER LES QUANTITÉS:

1. **Commence au COIN EN HAUT À GAUCHE** avec le produit #1
2. **Pour CHAQUE produit dans l'ordre**:
   - Trouve visuellement le produit sur la page
   - LIS ATTENTIVEMENT le texte complet autour du prix
   - Cherche SPÉCIFIQUEMENT: "/2lb", "/3lb", "2 lb", "3 lb", "/lb", "ch.", "each"
   - Si tu vois un NOMBRE suivi de "lb" → utilise ce nombre (ex: "2lb" → "2lb")
   - Si pas de nombre mais juste "/lb" → "1lb"
   - Si "ch." ou "each" → "unité"
   - Détermine le type de quantité selon les cas ci-dessous
3. **Parcours TOUS les produits de 1 à {len(product_names)} dans l'ordre**

⚠️ CAS DE FIGURE POUR LES QUANTITÉS:

**1. Produit à l'unité (RARE - seulement si explicite):**
   - Si EXPLICITEMENT marqué "à l'unité", "chacun", "ch.", "each", "unité"
   - ET pas de mention de "/lb" ou poids
   - Exemples: "50¢ ch.", "0.99 unité" → "unité"
   - ⚠️ ATTENTION: Par défaut, les produits frais sont vendus AU POIDS (1lb), pas à l'unité!

**2. Produit au poids (livre) - CAS LE PLUS FRÉQUENT:**
   - Si vendu "à la livre" ou "per lb" ou "/lb" ou juste un prix sans "ch." → "1lb"
   - Exemples: "$2.99/lb", "$1.99 lb", "$2.99" (sans "ch.") → "1lb"
   - Pour fruits/légumes, si AUCUNE indication d'unité visible → PROBABLEMENT "1lb"

**3. Produit avec poids spécifique (TRÈS IMPORTANT):**
   - Si tu vois "/2lb" → "2lb" (prix pour 2 livres)
   - Si tu vois "/3lb" → "3lb" (prix pour 3 livres)
   - Si tu vois "2 lb" ou "2lb" dans le texte → "2lb"
   - Si tu vois "3 lb" ou "3lb" dans le texte → "3lb"
   - Exemples: "$4.99/2lb" → "2lb", "2 lb $4.99" → "2lb"

**4. Sac/paquet avec poids (TRÈS IMPORTANT):**
   - Cherche ATTENTIVEMENT le texte "sac de Xlb" ou "bag Xlb"
   - Si sac de 3 livres → "3lb"
   - Si sac de 2 livres → "2lb"  ⚠️ CHERCHE "sac de 2lb" ou "2 lb"!
   - Si sac de 1 livre → "1lb"
   - Exemples: "sac 3lb $6.99", "sac de 2lb $4.99", "bag 2lb" → "3lb" ou "2lb"
   - ATTENTION: Même si le produit a un prix multiple (ex: 10/$4.99), si c'est un SAC avec poids, utilise le poids du sac!

**5. Grammes (TRÈS COURANT pour fromages, charcuteries, noix):**
   - ⚠️ CHERCHE ATTENTIVEMENT "XXXg" ou "XXX g" près du produit
   - Fromages: souvent 200g, 300g, 400g, 500g
   - Charcuteries: souvent 100g, 200g
   - Noix/mélanges: souvent 454g (1lb = 454g)
   - Exemples: "200g", "300g", "400g", "454g" → "200g", "300g", "400g", "454g"

**6. Millilitres/Litres (boissons, huiles, sauces):**
   - Cherche "XXXml", "XL", "X,XL"
   - Huiles: souvent 750ml, 1L, 2L, 3L
   - Boissons: souvent 500ml, 1L, 2L, "24x500ml"
   - Exemples: "450ml" → "450ml", "1L" → "1L", "3L" → "3L"
   - Pour packs multiples: "24x500ml" → "24x500ml"

**7. Kilogrammes:**
   - Riz, café: souvent 1kg, 2kg, 4kg, "4.54kg"
   - Exemples: "1kg" → "1kg", "4.54kg" → "4.54kg"

**8. Quantité multiple (oeufs, bouteilles):**
   - Oeufs: "12", "18", "30" oeufs → "12 unité", "18 unité", "30 unité"
   - Packs: "6x...", "12x...", "24x..." → garder le format exact

🔍 OÙ CHERCHER LA QUANTITÉ:

- **DANS LE NOM DU PRODUIT**: souvent la quantité est écrite dans le nom "Fromage 300g", "Café 1kg"
- **SUR L'EMBALLAGE VISIBLE**: l'image du produit montre souvent le poids
- **Près du prix**: format typique "$2.99/lb" ou "$0.50 ch." ou "$6.99/3lb"
- **En petit texte**: peut être écrit en petit à côté du prix ou sous le nom
- CHERCHE SPÉCIFIQUEMENT:
  * Pour lb: "/2lb", "/3lb", "2 lb", "3 lb", "sac 3lb"
  * Pour grammes: "200g", "300g", "400g", "454g", "500g", "800g"
  * Pour litres: "1L", "2L", "3L", "500ml", "24x500ml"
  * Pour kg: "1kg", "2kg", "4.54kg"
- ⚠️ NE CONFONDS PAS:
  * "10/$4.99" (prix pour 10 unités) → "unité"
  * "$4.99/2lb" (prix pour 2 livres) → "2lb"

✅ EXEMPLES CONCRETS:

Image montre "Citrons Meyer $2.99/lb":
→ Quantity: "1lb"

Image montre "Citrons USA, Egypt sac de 2lb $4.99" ou "Citrons 2lb $4.99" ou "10/$4.99 sac de 2lb":
→ Quantity: "2lb" (CHERCHE "sac de 2lb" ou "2lb" dans le texte!)

Image montre "Pomelo $2.99/lb":
→ Quantity: "1lb"

Image montre "Limettes 3 for $1.99" ou "3/$1.99" (PRIX MULTIPLE mais pas de poids):
→ Quantity: "unité" (c'est un prix pour 3 unités)

Image montre "Limettes 66¢ ch." ou "66¢ each":
→ Quantity: "unité"

Image montre "Oranges sac 3lb $3.99":
→ Quantity: "3lb"

Image montre "Jus 450ml $2.99":
→ Quantity: "450ml"

Image montre "Fromage 200g $4.99":
→ Quantity: "200g"

⚠️ RÈGLE IMPORTANTE:
- Si tu vois "/lb" ou "lb" → toujours mettre le nombre de livres (1lb, 2lb, 3lb)
- Si tu vois "ch." ou "each" ou "unité" → mettre "unité"
- Si tu vois un PRIX MULTIPLE genre "3/$4.99" SANS mention de poids → "unité"
- Par défaut pour fruits/légumes: "1lb" (PAS "unité"!)

✅ VÉRIFICATION FINALE avant de répondre:

- [ ] Parcouru TOUS les {len(product_names)} produits dans l'ordre?
- [ ] Pour chaque produit, cherché l'unité près du prix?
- [ ] Format correct: "unité", "1lb", "2lb", "3lb", "XXXg", "XXXml"?
- [ ] Conversion des kg en g et L en ml?
- [ ] Distinction entre produit au poids (1lb) et sac (2lb, 3lb)?
- [ ] Vérifié que les citrons/pomelos sont en "lb" pas "unité" (sauf si "ch." visible)?
- [ ] Prix multiples (3/$X) sans poids = "unité", avec poids (/2lb) = poids spécifique?

📝 FORMAT JSON REQUIS (QUANTITÉS UNIQUEMENT - PAS DE PRIX, PAS D'ORIGINES):

⚠️ TU DOIS RETOURNER EXACTEMENT CE FORMAT - SEULEMENT product_index et quantity:

EXEMPLE POUR UNE PAGE DE CITRUS (comme cette page):
{{
  "quantities": [
    {{"product_index": 1, "quantity": "1lb"}},      // Citrons Meyer /lb
    {{"product_index": 2, "quantity": "unité"}},    // Citrons 10/$4.99 (prix multiple SANS mention de sac/poids)
    {{"product_index": 3, "quantity": "2lb"}},      // Citrons sac de 2lb (CHERCHE "sac de 2lb" dans le texte!)
    {{"product_index": 4, "quantity": "unité"}},    // Limettes 3/$1.99 (prix multiple)
    {{"product_index": 5, "quantity": "1lb"}},      // Tangelo /lb
    {{"product_index": 6, "quantity": "1lb"}},      // Oranges Cara Cara /lb
    {{"product_index": 7, "quantity": "1lb"}},      // Oranges Navel /lb
    {{"product_index": 8, "quantity": "1lb"}},      // Oranges sanguines /lb
    {{"product_index": 9, "quantity": "1lb"}},      // Pomelo /lb
    {{"product_index": 10, "quantity": "1lb"}},     // Pamplemousse /lb
    {{"product_index": 11, "quantity": "1lb"}},     // Clémentines avec feuilles /lb
    {{"product_index": 12, "quantity": "1lb"}},     // Mandarines /lb
    {{"product_index": 13, "quantity": "3lb"}},     // Clémentines sac 3lb
    {{"product_index": 14, "quantity": "1lb"}},     // Limes sac 1lb
    {{"product_index": 15, "quantity": "3lb"}},     // Pamplemousse sac 3lb
    {{"product_index": 16, "quantity": "3lb"}}      // Oranges sac 3lb
  ]
}}

🚨 RAPPEL FINAL CRITIQUE:
- Retourne EXACTEMENT {len(product_names)} entrées dans le tableau "quantities"
- Chaque entrée: {{"product_index": N, "quantity": "..."}}
- NE RETOURNE PAS: name, price, origin, discount, ou autres champs!
- Formats acceptés: "unité", "1lb", "2lb", "3lb", "XXXg", "XXXml"
- Parcours les produits dans l'ORDRE (1 à {len(product_names)})
- Cherche l'unité PRÈS du prix
- ⚠️ IMPORTANT:
  * Si tu vois "/lb", "/2lb", "/3lb" → utilise le poids spécifique
  * Si tu vois "sac de 2lb", "sac de 3lb", "2 lb", "3 lb" → utilise le poids du sac!
  * Si tu vois "ch." ou "each" ou prix multiple sans poids (3/$X) → "unité"
  * ⚠️ ATTENTION: Un prix multiple (10/$X) PEUT avoir un poids de sac (sac de 2lb) → cherche le poids du sac!
  * Si AUCUNE indication ET produit frais → par défaut "1lb"
  * Les CITRONS, POMELOS, ORANGES sont généralement en "lb" PAS "unité"!
"""

    try:
        if debug:
            print("📞 Appel VLM pour extraction des quantités...")

        response = vlm._call_llm(img_base64, prompt, max_tokens=2000)

        if debug:
            print(f"🔍 Réponse brute du VLM (type: {type(response)}):")
            print(response)
            print()

        # Parse response
        quantities_data = _parse_quantities_response(response, debug=debug)

        if debug:
            print(f"✅ {len(quantities_data)} quantités extraites")
            print()

        # Update products with quantities
        for quantity_entry in quantities_data:
            idx = quantity_entry.get('product_index', 0) - 1  # Convert to 0-indexed
            quantity = quantity_entry.get('quantity', '')

            if 0 <= idx < len(products):
                # Add quantity
                if quantity and quantity.strip():
                    products[idx]['quantity'] = quantity.strip()

                if debug:
                    product_name = products[idx]['name']
                    print(f"   {idx+1}. {product_name}: {quantity}")

        print()
        data['products'] = products
        return data

    except Exception as e:
        print(f"❌ Erreur lors de l'extraction: {e}")
        import traceback
        traceback.print_exc()
        return data


def _extract_quantities_by_section(image: Image.Image, data: Dict, vlm, debug: bool = False) -> Dict:
    """
    Extract quantities by processing each section separately.

    This improves accuracy by only asking about products visible in that section.
    """
    products = data.get('products', [])

    # Group products by section
    from collections import defaultdict
    sections = defaultdict(list)

    for idx, product in enumerate(products):
        bounds = product.get('_section_bounds', {})
        section_key = (bounds.get('top', 0), bounds.get('bottom', image.height))
        sections[section_key].append((idx, product))

    if debug:
        print(f"📐 Traitement par sections: {len(sections)} sections")

    # Process each section
    for (top, bottom), section_products in sections.items():
        if debug:
            names = [p['name'][:20] for _, p in section_products]
            print(f"\n   📷 Section (y={top}-{bottom})")
            print(f"      Produits: {names}")

        # Crop section
        section_img = image.crop((0, top, image.width, bottom))
        img_base64 = _encode_image(section_img)

        # Build prompt for just this section's products
        product_list = []
        idx_map = {}  # Map local index to global index
        for local_idx, (global_idx, product) in enumerate(section_products):
            product_list.append(f"{local_idx + 1}. {product['name']}")
            idx_map[local_idx + 1] = global_idx

        product_list_str = "\n".join(product_list)

        prompt = f"""EXTRACTION DES QUANTITÉS - SECTION D'UNE CIRCULAIRE

Tu vois UNE SECTION d'une circulaire d'épicerie québécoise.

🎯 MISSION: Pour CHAQUE produit listé, trouver sa QUANTITÉ.

📋 PRODUITS DANS CETTE SECTION ({len(section_products)} produits):

{product_list_str}

📝 RÈGLES POUR LES QUANTITÉS:
- Fruits/légumes en vrac: "/lb" ou "/kg" → "1lb" ou "1kg"
- Sacs/emballages: "sac 3lb" → "3lb", "2lb" → "2lb"
- Grammes: "300g", "454g" → garder le format
- Unités: "ch.", "each", prix multiple (3/$X) → "unité"
- Oeufs: nombre visible (30) → "30 unité"
- Litres: "3L", "24x500ml" → garder le format

📝 FORMAT JSON:
{{
  "quantities": [
    {{"product_index": 1, "quantity": "1lb"}},
    {{"product_index": 2, "quantity": "unité"}},
    ...
  ]
}}

Retourne {len(section_products)} entrées, une par produit."""

        try:
            response = vlm._call_llm(img_base64, prompt, max_tokens=1500)
            quantities_data = _parse_quantities_response(response, debug=False)

            # Map back to global indices
            for entry in quantities_data:
                local_idx = entry.get('product_index', 0)
                global_idx = idx_map.get(local_idx)
                if global_idx is not None:
                    quantity = entry.get('quantity', '')
                    if quantity and quantity.strip():
                        products[global_idx]['quantity'] = quantity.strip()
                        if debug:
                            print(f"      ✅ {products[global_idx]['name'][:30]}: {quantity}")

        except Exception as e:
            if debug:
                print(f"      ⚠️  Erreur: {e}")

    print()
    data['products'] = products
    return data


def _encode_image(image: Image.Image, max_size_mb: float = 4.5) -> str:
    """
    Encode image to base64, compressing if needed to stay under max_size_mb

    Args:
        image: PIL Image
        max_size_mb: Maximum size in MB (default 4.5 for Claude API 5MB limit with margin)

    Note: Claude API has a 5 MB limit. We compress progressively to stay under limit
    while maintaining sufficient quality for OCR.
    """
    max_bytes = int(max_size_mb * 1024 * 1024)

    # For very large images (>10MP), start with aggressive compression
    pixels = image.width * image.height
    if pixels > 10_000_000:
        # Start with 60% scale for very large images
        scale = 0.6
    elif pixels > 5_000_000:
        scale = 0.75
    else:
        scale = 1.0

    # Try progressively smaller sizes and qualities
    attempts = [
        (scale, 85),
        (scale * 0.9, 80),
        (scale * 0.8, 75),
        (scale * 0.7, 70),
        (scale * 0.6, 65),
        (scale * 0.5, 60),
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
            # Success - log compression stats
            compression_ratio = (image.width * image.height) / (img.width * img.height)
            print(f"   📦 Image compressée: {img.width}x{img.height} (scale={img_scale:.2f}, quality={quality}, size={size/1024/1024:.2f}MB)")
            return base64.b64encode(buffered.getvalue()).decode('utf-8')

        # Reduce quality for next iteration
        quality -= 10

    # Last resort: very aggressive compression
    buffered = BytesIO()
    small_img = image.resize((int(image.width * 0.5), int(image.height * 0.5)), Image.Resampling.LANCZOS)
    small_img.save(buffered, format="JPEG", quality=60)
    return base64.b64encode(buffered.getvalue()).decode('utf-8')


def _parse_quantities_response(response, debug: bool = False) -> List[Dict]:
    """Parse VLM response to extract quantities"""
    if debug:
        print("📝 Parsing de la réponse VLM...")

    try:
        # Response can be dict, list, or string
        if isinstance(response, dict):
            data = response
        elif isinstance(response, list):
            if response and isinstance(response[0], dict):
                data = response[0]
            else:
                data = {"quantities": []}
        elif isinstance(response, str):
            # Try to extract JSON from string
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
            else:
                data = {"quantities": []}
        else:
            data = {"quantities": []}

        # Extract quantities
        if 'quantities' in data and isinstance(data['quantities'], list):
            quantities = []
            for entry in data['quantities']:
                if isinstance(entry, dict) and 'product_index' in entry and 'quantity' in entry:
                    quantities.append({
                        'product_index': int(entry['product_index']),
                        'quantity': entry['quantity']
                    })
            return quantities
        else:
            return []

    except Exception as e:
        if debug:
            print(f"⚠️  Erreur de parsing: {e}")
        return []


if __name__ == "__main__":
    # Test standalone
    from pdf2image import convert_from_path
    from dotenv import load_dotenv

    load_dotenv()
    Image.MAX_IMAGE_PIXELS = None

    pdf_path = Path("data/flyers/adonis_20260122.pdf")
    images = convert_from_path(pdf_path, dpi=300, fmt='jpeg')
    page7 = images[6]

    # Load existing JSON
    json_path = Path("src/test/adonis_20260122.json")
    data = json.loads(json_path.read_text())

    result = extract_quantities(page7, data, debug=True)

    # Save
    output_path = Path("src/test/adonis_20260122.json")
    output_path.write_text(json.dumps({"products": result['products']}, indent=2, ensure_ascii=False))
    print(f"✅ Sauvegardé: {output_path}")
