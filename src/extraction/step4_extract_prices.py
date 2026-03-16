#!/usr/bin/env python3
"""
ÉTAPE 4: Extraction des prix en vente pour chaque produit

Objectif: 100% de précision sur les prix promotionnels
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


def extract_prices(image: Image.Image, data: Dict, debug: bool = False, provider: str = "openai") -> Dict:
    """
    Extrait les prix en vente (promotionnels) pour chaque produit

    Uses section bounds from step 1 to process products per zone for better accuracy.

    Args:
        image: Image PIL de la page
        data: Dictionnaire avec products (contenant déjà les noms, origines, quantités)
        debug: Mode debug
        provider: Provider VLM ("openai" ou "anthropic")

    Returns:
        data: Dictionnaire mis à jour avec price ajouté à chaque produit
    """
    print("🎯 MISSION: Extraire les PRIX EN VENTE pour tous les produits (100% précision)")
    print()

    products = data.get('products', [])

    if not products:
        print("⚠️  Aucun produit à traiter")
        return data

    # Initialize VLM
    if provider == "anthropic":
        vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-6")
    elif provider == "mistral":
        vlm = LLMOCRExtractor(provider="mistral")
    else:
        vlm = LLMOCRExtractor(provider="openai", model="gpt-5.2")

    # Check if products have section bounds from step 1
    has_sections = any('_section_bounds' in p for p in products)

    if has_sections:
        # Process by sections for better accuracy
        return _extract_prices_by_section(image, data, vlm, debug=debug)

    # Fallback: process whole image
    img_base64 = _encode_image(image)

    # Build product list for prompt
    product_names = [p['name'] for p in products]
    product_list_str = "\n".join([f"{i+1}. {name}" for i, name in enumerate(product_names)])

    # Ultra-focused prompt for prices ONLY
    prompt = f"""CIRCULAIRE D'ÉPICERIE - EXTRACTION DES PRIX EN VENTE UNIQUEMENT

Tu vois une PAGE COMPLÈTE d'une circulaire d'épicerie québécoise.

🎯 MISSION ULTRA-CIBLÉE: Pour CHAQUE produit listé ci-dessous, trouver UNIQUEMENT son PRIX EN VENTE (prix promotionnel).

⚠️ IMPORTANT: Tu dois SEULEMENT extraire les PRIX EN VENTE, PAS les prix réguliers, PAS les origines, PAS les quantités!

📋 LISTE DES {len(product_names)} PRODUITS (dans l'ordre GAUCHE → DROITE, HAUT → BAS):

{product_list_str}

📝 STRATÉGIE POUR TROUVER LES PRIX EN VENTE:

1. **Commence au COIN EN HAUT À GAUCHE** avec le produit #1
2. **Pour CHAQUE produit dans l'ordre**:
   - Trouve visuellement le produit sur la page
   - Cherche le PRIX LE PLUS VISIBLE/EN ÉVIDENCE (généralement le plus gros)
   - C'est le prix EN VENTE (prix promotionnel)
   - Ignore le prix régulier (barré/grisé/petit)
3. **Parcours TOUS les produits de 1 à {len(product_names)} dans l'ordre**

⚠️ RÈGLES CRITIQUES POUR LES PRIX EN VENTE:

**1. Identifier le bon prix:**
   - Prix EN VENTE = le prix le PLUS GROS, le plus visible, en couleur
   - NE PAS prendre le prix régulier (barré, grisé, marqué "rég.")
   - Le prix en vente est toujours affiché de façon proéminente

**2. Format des prix:**
   - TOUJOURS un nombre décimal avec 2 décimales
   - Exemples: 2.99, 0.50, 4.99, 1.99, 6.99
   - PAS de symbole $, juste le nombre

**3. Conversion des centimes:**
   - 50¢ → 0.50 (PAS 0.5, PAS 50!)
   - 66¢ → 0.66
   - 79¢ → 0.79
   - 99¢ → 0.99

**4. Prix multiples (offres spéciales):**
   - "3 pour $4.99" → calculer prix unitaire: 4.99 / 3 = 1.66
   - "2 pour $5.00" → calculer prix unitaire: 5.00 / 2 = 2.50
   - "10 pour $4.99" → calculer prix unitaire: 4.99 / 10 = 0.50
   - Arrondir à 2 décimales

🔍 OÙ CHERCHER LE PRIX EN VENTE:

- Le chiffre le PLUS GROS sur la zone du produit
- Souvent en ROUGE, ORANGE ou couleur vive
- Format typique: gros "$2.99" ou "2$99"
- À côté ou sous le nom du produit

✅ EXEMPLES CONCRETS:

Image montre "Citrons Meyer $2.99" (gros) et "rég. $4.99" (petit/barré):
→ Price: 2.99

Image montre "Limettes 50¢" (gros):
→ Price: 0.50

Image montre "Oranges sac $3.99" (gros):
→ Price: 3.99

Image montre "Citrons 10/$4.99":
→ Price: 0.50 (4.99 / 10 = 0.499 arrondi à 0.50)

Image montre "Limettes 3/$1.99":
→ Price: 0.66 (1.99 / 3 = 0.663... arrondi à 0.66)

✅ VÉRIFICATION FINALE avant de répondre:

- [ ] Parcouru TOUS les {len(product_names)} produits dans l'ordre?
- [ ] Pour chaque produit, pris le prix LE PLUS GROS/VISIBLE?
- [ ] Format correct: nombre décimal avec 2 décimales (ex: 2.99)?
- [ ] Conversion des centimes effectuée (50¢ → 0.50)?
- [ ] Prix multiples calculés et arrondis?
- [ ] Aucun symbole $ dans les valeurs?

📝 FORMAT JSON REQUIS (PRIX EN VENTE UNIQUEMENT):

⚠️ TU DOIS RETOURNER EXACTEMENT CE FORMAT - SEULEMENT product_index et price:

{{
  "prices": [
    {{"product_index": 1, "price": 2.99}},
    {{"product_index": 2, "price": 0.50}},
    {{"product_index": 3, "price": 4.99}},
    {{"product_index": 4, "price": 0.66}},
    {{"product_index": 5, "price": 2.99}},
    {{"product_index": 6, "price": 1.99}},
    {{"product_index": 7, "price": 1.99}},
    {{"product_index": 8, "price": 1.95}},
    {{"product_index": 9, "price": 2.99}},
    {{"product_index": 10, "price": 1.99}},
    {{"product_index": 11, "price": 2.99}},
    {{"product_index": 12, "price": 4.99}},
    {{"product_index": 13, "price": 6.99}},
    {{"product_index": 14, "price": 3.99}},
    {{"product_index": 15, "price": 6.99}},
    {{"product_index": 16, "price": 3.99}}
  ]
}}

🚨 RAPPEL FINAL CRITIQUE:
- Retourne EXACTEMENT {len(product_names)} entrées dans le tableau "prices"
- Chaque entrée: {{"product_index": N, "price": X.XX}}
- NE RETOURNE PAS: name, origin, quantity, regular_price, ou autres champs!
- Prix = NOMBRE DÉCIMAL avec 2 décimales (ex: 2.99, 0.50)
- Prends le prix LE PLUS GROS/VISIBLE (prix en vente)
- Ignore le prix régulier (barré/petit)
- Convertis les centimes (50¢ → 0.50)
- Calcule les prix multiples (3/$4.99 → 1.66)
"""

    try:
        if debug:
            print("📞 Appel VLM pour extraction des prix en vente...")

        response = vlm._call_llm(img_base64, prompt, max_tokens=2000)

        if debug:
            print(f"🔍 Réponse brute du VLM (type: {type(response)}):")
            print(response)
            print()

        # Parse response
        prices_data = _parse_prices_response(response, debug=debug)

        if debug:
            print(f"✅ {len(prices_data)} prix extraits")
            print()

        # Update products with prices
        for price_entry in prices_data:
            idx = price_entry.get('product_index', 0) - 1  # Convert to 0-indexed
            price = price_entry.get('price', 0)

            if 0 <= idx < len(products):
                # Add price
                if price > 0:
                    products[idx]['price'] = float(price)

                if debug:
                    product_name = products[idx]['name']
                    print(f"   {idx+1}. {product_name}: ${price:.2f}")

        print()
        data['products'] = products
        return data

    except Exception as e:
        print(f"❌ Erreur lors de l'extraction: {e}")
        import traceback
        traceback.print_exc()
        return data


def _extract_prices_by_section(image: Image.Image, data: Dict, vlm, debug: bool = False) -> Dict:
    """
    Extract prices by processing each section separately.

    This improves accuracy by only asking about products visible in that section,
    reducing confusion between similar products in different parts of the page.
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

    # Process each section with full-width images
    # Note: half-width was tested but causes price confusion between adjacent products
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

        prompt = f"""EXTRACTION DES PRIX EN VENTE - SECTION D'UNE CIRCULAIRE

Tu vois une section d'une circulaire d'épicerie québécoise.

🎯 MISSION: Pour CHAQUE produit listé, trouver son PRIX EN VENTE (prix promotionnel).

📋 PRODUITS DANS CETTE SECTION ({len(section_products)} produits):

{product_list_str}

📝 RÈGLES POUR LES PRIX EN VENTE:
- Prends le prix le PLUS GROS/VISIBLE (c'est le prix en vente)
- Ignore le prix régulier (barré, grisé, marqué "rég.")
- Format: nombre décimal avec 2 décimales (ex: 2.99, 0.50)
- Conversion centimes: 50¢ → 0.50, 66¢ → 0.66
- Prix multiples: "3/$4.99" → calculer: 4.99/3 = 1.66

⚠️ IMPORTANT:
- Si tu vois un prix comme "$2.99/lb" → prix = 2.99
- Si tu vois "10/$4.99" → prix unitaire = 4.99/10 = 0.50
- Ne retourne PAS de symbole $, juste le nombre

📝 FORMAT JSON:
{{
  "prices": [
    {{"product_index": 1, "price": 2.99}},
    {{"product_index": 2, "price": 0.50}},
    ...
  ]
}}

Retourne {len(section_products)} entrées, une par produit."""

        try:
            response = vlm._call_llm(img_base64, prompt, max_tokens=1500)
            prices_data = _parse_prices_response(response, debug=False)

            # Map back to global indices
            for entry in prices_data:
                local_idx = entry.get('product_index', 0)
                global_idx = idx_map.get(local_idx)
                if global_idx is not None:
                    price = entry.get('price', 0)
                    if price > 0:
                        products[global_idx]['price'] = float(price)
                        if debug:
                            print(f"      ✅ {products[global_idx]['name'][:30]}: ${price:.2f}")

        except Exception as e:
            if debug:
                print(f"      ⚠️  Erreur: {e}")

    print()
    data['products'] = products
    return data


def _encode_image(image: Image.Image, max_size_mb: float = 19.0) -> str:
    """
    Encode image to base64, compressing if needed to stay under max_size_mb

    Args:
        image: PIL Image
        max_size_mb: Maximum size in MB (default 19 for OpenAI API 20MB limit with margin)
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


def _parse_prices_response(response, debug: bool = False) -> List[Dict]:
    """Parse VLM response to extract prices"""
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
                data = {"prices": []}
        elif isinstance(response, str):
            # Try to extract JSON from string
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
            else:
                data = {"prices": []}
        else:
            data = {"prices": []}

        # Extract prices
        if 'prices' in data and isinstance(data['prices'], list):
            prices = []
            for entry in data['prices']:
                if isinstance(entry, dict) and 'product_index' in entry and 'price' in entry:
                    prices.append({
                        'product_index': int(entry['product_index']),
                        'price': float(entry['price'])
                    })
            return prices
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

    result = extract_prices(page7, data, debug=True)

    # Save
    output_path = Path("src/test/adonis_20260122.json")
    output_path.write_text(json.dumps({"products": result['products']}, indent=2, ensure_ascii=False))
    print(f"✅ Sauvegardé: {output_path}")
