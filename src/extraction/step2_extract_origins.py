#!/usr/bin/env python3
"""
ÉTAPE 2: Extraction des origines (provenance) pour chaque produit

Objectif: 100% de précision sur les origines
Stratégie: VLM ciblé qui trouve le pays d'origine affiché près de chaque produit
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


def extract_origins(image: Image.Image, data: Dict, debug: bool = False, provider: str = "openai") -> Dict:
    """
    Extrait les origines (provenance) pour chaque produit

    Pour les pages avec beaucoup de produits, divise l'image en sections pour une meilleure extraction.

    Args:
        image: Image PIL de la page
        data: Dictionnaire avec products (contenant déjà les noms)
        debug: Mode debug
        provider: Provider VLM ("openai" ou "anthropic")

    Returns:
        data: Dictionnaire mis à jour avec origin ajouté à chaque produit
    """
    print("🎯 MISSION: Extraire les ORIGINES pour tous les produits (100% précision)")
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
        # Process by sections for better accuracy (using step 1 section bounds)
        if debug:
            print(f"📐 Utilisation des sections de l'étape 1")
        return _extract_origins_by_section(image, data, vlm, debug=debug)

    # Fallback: For pages with many products or tall pages, use split approach
    aspect_ratio = image.height / image.width
    num_products = len(products)

    if aspect_ratio > 1.5 or num_products > 12:
        # Use split-page approach for dense pages
        if debug:
            print(f"📐 Page dense (ratio={aspect_ratio:.2f}, {num_products} produits) - Division en sections")
        origins_data = _extract_origins_split(image, products, vlm, debug=debug)
    else:
        # Normal page - process as single image
        if debug:
            print(f"📐 Page normale (ratio={aspect_ratio:.2f}, {num_products} produits)")
        origins_data = _extract_origins_single(image, products, vlm, debug=debug, start_index=1)

    # Update products with origins
    if origins_data:
        for origin_entry in origins_data:
            idx = origin_entry.get('product_index', 0) - 1  # Convert to 0-indexed
            origin = origin_entry.get('origin', 'N/A')

            if 0 <= idx < len(products):
                # Only add origin if it's not "N/A"
                if origin and origin.strip() and origin.upper() != 'N/A':
                    products[idx]['origin'] = origin.strip()

                if debug:
                    product_name = products[idx]['name']
                    origin_display = origin if origin.upper() != 'N/A' else "(pas d'origine)"
                    print(f"   {idx+1}. {product_name}: {origin_display}")

    # Verification pass for similar products (e.g., different orange varieties)
    similar_groups = _find_similar_product_groups(products)
    if similar_groups and debug:
        print(f"\n   🔍 Vérification des groupes similaires: {len(similar_groups)} groupes")

    for _, indices in similar_groups.items():
        if len(indices) >= 2:
            # Do a focused verification for this group
            verified_origins = _verify_similar_products(image, products, indices, vlm, debug=debug)
            if verified_origins:
                for idx, origin in verified_origins.items():
                    if origin and origin.upper() != 'N/A':
                        old_origin = products[idx].get('origin', 'N/A')
                        if old_origin != origin:
                            products[idx]['origin'] = origin
                            if debug:
                                print(f"      ✏️  Corrigé: {products[idx]['name']}: {old_origin} → {origin}")

    print()
    data['products'] = products
    return data


def _find_similar_product_groups(products: List[Dict]) -> Dict[str, List[int]]:
    """
    Find groups of products with similar names that need verification.

    Returns dict mapping group name to list of product indices.
    """
    groups = {}

    # Common base names to look for
    base_patterns = ['orange', 'citron', 'pamplemousse', 'clémentine', 'clementine', 'pomme', 'raisin']

    for i, product in enumerate(products):
        name_lower = product['name'].lower()

        for pattern in base_patterns:
            if pattern in name_lower:
                if pattern not in groups:
                    groups[pattern] = []
                groups[pattern].append(i)
                break

    # Only return groups with 2+ products
    return {k: v for k, v in groups.items() if len(v) >= 2}


def _verify_similar_products(image: Image.Image, products: List[Dict], indices: List[int], vlm, debug: bool = False) -> Dict[int, str]:
    """
    Verify origins for a group of similar products with a focused VLM call.

    This helps catch origin swaps between similar products (e.g., Oranges Cara Cara vs Navel).
    """
    # Build a focused list of just these products
    product_list = []
    for idx in indices:
        name = products[idx]['name']
        current_origin = products[idx].get('origin', 'N/A')
        product_list.append(f"- {name} (origine actuelle: {current_origin})")

    products_str = "\n".join(product_list)

    # Encode image
    img_base64 = _encode_image(image)

    prompt = f"""VÉRIFICATION DES ORIGINES - PRODUITS SIMILAIRES

Tu vois une circulaire d'épicerie. Je dois VÉRIFIER les origines de ces produits SIMILAIRES:

{products_str}

⚠️ ATTENTION: Ces produits ont des noms similaires mais peuvent avoir des ORIGINES DIFFÉRENTES!

Par exemple:
- "Oranges Cara Cara" peut venir des États-Unis
- "Oranges Navel" peut venir d'Afrique du Sud
- Ce sont des VARIÉTÉS DIFFÉRENTES avec potentiellement des ORIGINES DIFFÉRENTES

🔍 INSTRUCTIONS:
1. Trouve CHAQUE produit sur l'image
2. Lis ATTENTIVEMENT le pays d'origine IMPRIMÉ près de CHAQUE produit
3. Ne confonds PAS les origines entre produits similaires

📝 FORMAT JSON:
{{
  "verified_origins": [
    {{"product_name": "...", "origin": "..."}}
  ]
}}

Retourne l'origine EXACTE imprimée pour chaque produit. Si aucune origine visible, mets "N/A"."""

    try:
        response = vlm._call_llm(img_base64, prompt, max_tokens=1000)

        # Parse response
        if isinstance(response, dict) and 'verified_origins' in response:
            result = {}
            for entry in response['verified_origins']:
                name = entry.get('product_name', '')
                origin = entry.get('origin', 'N/A')

                # Match to product index
                for idx in indices:
                    if _names_match(products[idx]['name'], name):
                        result[idx] = origin
                        break

            return result

    except Exception as e:
        if debug:
            print(f"      ⚠️  Erreur vérification: {e}")

    return {}


def _names_match(name1: str, name2: str) -> bool:
    """Check if two product names refer to the same product."""
    from difflib import SequenceMatcher
    n1 = name1.lower().strip()
    n2 = name2.lower().strip()
    return SequenceMatcher(None, n1, n2).ratio() >= 0.8


def _extract_origins_by_section(image: Image.Image, data: Dict, vlm, debug: bool = False) -> Dict:
    """
    Extract origins by processing each section separately.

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

        prompt = f"""EXTRACTION DES ORIGINES - SECTION D'UNE CIRCULAIRE

Tu vois UNE SECTION d'une circulaire d'épicerie québécoise.

🎯 MISSION: Pour CHAQUE produit listé, trouver son PAYS D'ORIGINE imprimé DIRECTEMENT sur la circulaire.

📋 PRODUITS DANS CETTE SECTION ({len(section_products)} produits):

{product_list_str}

⚠️ RÈGLE FONDAMENTALE - TYPES DE PRODUITS:

**PRODUITS FRAIS (fruits, légumes, viandes, poissons):**
- Ces produits ont SOUVENT un pays d'origine IMPRIMÉ sur la circulaire
- Cherche le nom du pays en PETIT TEXTE près du produit
- Exemples: "USA", "Mexique", "South Africa", "Chine", "Espagne"

**PRODUITS QUI NE DOIVENT JAMAIS AVOIR D'ORIGINE (→ toujours N/A):**
- Produits laitiers: yogourt, fromage, lait, crème, beurre
- Boissons: jus, eau, boisson, café, thé, bière, vin
- Conserves et emballés: conserve, soupe, sauce, pâtes, riz, céréales
- Surgelés: surgelé, congelé, pizza, frites
- Ménage: papier, détergent, savon, nettoyant
- Boulangerie: pain, muffin, bagel, croissant
- Charcuterie emballée: pepperoni, bacon
- Condiments: huile, vinaigre, moutarde, ketchup, mayonnaise
- NE DEVINE PAS l'origine basée sur la marque!
- SEULS les fruits, légumes, viandes et poissons FRAIS peuvent avoir une origine

**PRODUITS FRAIS (fruits, légumes, viandes, poissons):**
- Ces produits ont SOUVENT un pays d'origine IMPRIMÉ sur la circulaire
- Cherche le nom du pays en PETIT TEXTE près du produit
- MAIS si tu vois un DRAPEAU ou texte d'origine IMPRIMÉ sur la circulaire → extrais-le!
  Ex: Un drapeau québécois (bleu + fleur de lys) → "Québec"
  Ex: "Produit du Canada" imprimé → "Canada"

🔍 COMMENT TROUVER L'ORIGINE:
- Cherche un NOM DE PAYS écrit EN PETIT TEXTE sous le nom du produit ou près du prix
- Cherche aussi des DRAPEAUX ou icônes de pays près du produit
- L'origine doit être IMPRIMÉE sur la circulaire, pas sur l'emballage du produit
- Si tu ne vois pas de pays écrit CLAIREMENT → N/A

📝 DRAPEAUX QUÉBEC vs CANADA:
- Drapeau QUÉBEC = fond BLEU avec fleur de lys blanche → "Québec"
- Drapeau CANADA = fond rouge-blanc avec feuille d'érable → "Canada"
- Si tu vois un fond BLEU avec fleur de lys → c'est "Québec" (pas "Canada"!)

📝 CONVERTIS en français:
- "USA" ou "US" → "États-Unis"
- "Mexico" → "Mexique"
- "South Africa" → "Afrique du Sud"
- "China" → "Chine"
- Si plusieurs pays: "États-Unis, Égypte"

📝 FORMAT JSON:
{{
  "origins": [
    {{"product_index": 1, "origin": "États-Unis"}},
    {{"product_index": 2, "origin": "N/A"}},
    ...
  ]
}}

Retourne {len(section_products)} entrées, une par produit."""

        try:
            response = vlm._call_llm(img_base64, prompt, max_tokens=1500)
            origins_data = _parse_origins_response(response, debug=False)

            # Map back to global indices and update products
            for entry in origins_data:
                local_idx = entry.get('product_index', 0)
                global_idx = idx_map.get(local_idx)
                if global_idx is not None:
                    origin = entry.get('origin', 'N/A')
                    if origin and origin.strip() and origin.upper() != 'N/A':
                        products[global_idx]['origin'] = origin.strip()
                        if debug:
                            print(f"      ✅ {products[global_idx]['name'][:30]}: {origin}")

        except Exception as e:
            if debug:
                print(f"      ⚠️  Erreur: {e}")

    print()
    data['products'] = products
    return data


def _extract_origins_split(image: Image.Image, products: List[Dict], vlm, debug: bool = False) -> List[Dict]:
    """
    Extract origins by splitting the image into horizontal sections.

    This approach works better for dense flyer pages with many products.
    """
    aspect_ratio = image.height / image.width
    num_products = len(products)

    # Determine number of sections
    if aspect_ratio >= 2.0 or num_products > 25:
        num_sections = 4
    elif aspect_ratio >= 1.5 or num_products > 15:
        num_sections = 3
    else:
        num_sections = 2

    if debug:
        print(f"   Diviser en {num_sections} sections")

    # Split image into sections with overlap
    section_height = image.height // num_sections
    overlap = int(section_height * 0.15)

    all_origins = []
    products_per_section = (num_products + num_sections - 1) // num_sections

    for i in range(num_sections):
        # Calculate section boundaries with overlap
        top = max(0, i * section_height - overlap)
        bottom = min(image.height, (i + 1) * section_height + overlap)

        # Crop section
        section = image.crop((0, top, image.width, bottom))

        # Determine which products are likely in this section
        start_idx = i * products_per_section
        end_idx = min((i + 1) * products_per_section, num_products)
        section_products = products[start_idx:end_idx]

        if not section_products:
            continue

        if debug:
            print(f"\n   📷 Section {i+1}/{num_sections} (y={top}-{bottom})")
            print(f"      Produits {start_idx+1}-{end_idx}: {[p['name'][:20] for p in section_products]}")

        # Extract origins from this section
        section_origins = _extract_origins_single(section, section_products, vlm, debug=False, start_index=start_idx+1)

        if debug:
            origins_found = sum(1 for o in section_origins if o.get('origin', 'N/A').upper() != 'N/A')
            print(f"      → {origins_found}/{len(section_origins)} origines trouvées")

        all_origins.extend(section_origins)

    return all_origins


def _extract_origins_single(image: Image.Image, products: List[Dict], vlm, debug: bool = False, start_index: int = 1) -> List[Dict]:
    """
    Extract origins from a single image (or section).
    """
    # Encode image with high quality
    img_base64 = _encode_image(image)

    # Build product list
    product_names = [p['name'] for p in products]
    product_list_str = "\n".join([f"{start_index + i}. {name}" for i, name in enumerate(product_names)])

    # Focused prompt that distinguishes printed origin from brand origin
    prompt = f"""Tu vois une IMAGE d'une circulaire d'épicerie. Pour chaque produit listé, trouve le PAYS D'ORIGINE qui est IMPRIMÉ sur la circulaire près du produit.

📋 PRODUITS À ANALYSER:

{product_list_str}

⚠️ RÈGLE FONDAMENTALE - TYPES DE PRODUITS:

**PRODUITS QUI NE DOIVENT JAMAIS AVOIR D'ORIGINE (→ toujours N/A):**
- Produits laitiers: yogourt, fromage, lait, crème, beurre
- Boissons: jus, eau, boisson, café, thé, bière, vin
- Conserves et emballés: conserve, soupe, sauce, pâtes, riz, céréales
- Surgelés: surgelé, congelé, pizza, frites
- Ménage: papier, détergent, savon, nettoyant
- Boulangerie: pain, muffin, bagel, croissant
- Charcuterie emballée: pepperoni, bacon
- Condiments: huile, vinaigre, moutarde, ketchup, mayonnaise
- NE DEVINE PAS l'origine basée sur la marque!
- SEULS les fruits, légumes, viandes et poissons FRAIS peuvent avoir une origine

**PRODUITS FRAIS (fruits, légumes, viandes, poissons):**
- Ces produits ont SOUVENT un pays d'origine IMPRIMÉ sur la circulaire
- Cherche le nom du pays en PETIT TEXTE près du produit
- Exemples: "USA", "Mexique", "South Africa", "Chine", "Espagne"
- MAIS si tu vois un DRAPEAU ou texte d'origine IMPRIMÉ sur la circulaire → extrais-le!
  Ex: Un drapeau québécois (bleu + fleur de lys) → "Québec"
  Ex: "Produit du Canada" imprimé → "Canada"

🔍 COMMENT TROUVER L'ORIGINE:
- Cherche un NOM DE PAYS écrit EN PETIT TEXTE sous le nom du produit ou près du prix
- Cherche aussi des DRAPEAUX ou icônes de pays près du produit
- L'origine doit être IMPRIMÉE sur la circulaire elle-même, pas sur l'emballage du produit
- Si tu ne vois pas de pays écrit CLAIREMENT en petit texte → N/A

📝 DRAPEAUX QUÉBEC vs CANADA:
- Drapeau QUÉBEC = fond BLEU avec fleur de lys blanche → "Québec"
- Drapeau CANADA = fond rouge-blanc avec feuille d'érable → "Canada"
- Si tu vois un fond BLEU avec fleur de lys → c'est "Québec" (pas "Canada"!)

📝 CONVERTIS en français:
- "USA" ou "US" → "États-Unis"
- "Mexico" → "Mexique"
- "South Africa" → "Afrique du Sud"
- "China" → "Chine"
- "Spain" → "Espagne"
- "Turkey" → "Turquie"
- "Morocco" → "Maroc"
- "Egypt" → "Égypte"
- Si plusieurs pays: "États-Unis, Égypte"

📝 FORMAT JSON REQUIS:

{{
  "origins": [
    {{"product_index": {start_index}, "origin": "États-Unis"}},
    {{"product_index": {start_index + 1}, "origin": "N/A"}},
    ...
  ]
}}

Retourne EXACTEMENT {len(product_names)} entrées, une pour chaque produit."""

    if debug:
        print("📞 Appel VLM pour extraction des origines...")

    response = vlm._call_llm(img_base64, prompt, max_tokens=2000)

    if debug:
        print(f"🔍 Réponse brute du VLM (type: {type(response)}):")
        print(response)
        print()

    # Parse response
    origins_data = _parse_origins_response(response, debug=debug)

    if debug:
        print(f"✅ {len(origins_data)} origines extraites")
        print()

    return origins_data


def _encode_image(image: Image.Image, max_size_mb: float = 19.0) -> str:
    """
    Encode image to base64, compressing if needed to stay under max_size_mb

    Args:
        image: PIL Image
        max_size_mb: Maximum size in MB (default 19 for OpenAI API 20MB limit with margin)

    Note: OpenAI has 20MB limit. We use higher quality for better OCR accuracy.
    """
    max_bytes = int(max_size_mb * 1024 * 1024)

    # For very large images (>10MP), start with moderate compression
    pixels = image.width * image.height
    if pixels > 20_000_000:
        scale = 0.7
    elif pixels > 10_000_000:
        scale = 0.8
    else:
        scale = 1.0

    # Try progressively smaller sizes and qualities - prioritize quality for OCR
    attempts = [
        (scale, 95),
        (scale, 90),
        (scale * 0.9, 90),
        (scale * 0.8, 85),
        (scale * 0.7, 80),
        (scale * 0.6, 75),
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
            print(f"   📦 Image: {img.width}x{img.height} (scale={img_scale:.2f}, quality={quality}, size={size/1024/1024:.2f}MB)")
            return base64.b64encode(buffered.getvalue()).decode('utf-8')

    # Last resort: moderate compression
    buffered = BytesIO()
    small_img = image.resize((int(image.width * 0.5), int(image.height * 0.5)), Image.Resampling.LANCZOS)
    small_img.save(buffered, format="JPEG", quality=70)
    size = buffered.tell()
    print(f"   ⚠️  Compression: {small_img.width}x{small_img.height} (quality=70, size={size/1024/1024:.2f}MB)")
    return base64.b64encode(buffered.getvalue()).decode('utf-8')


def _parse_origins_response(response, debug: bool = False) -> List[Dict]:
    """Parse VLM response to extract origins"""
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
                data = {"origins": []}
        elif isinstance(response, str):
            # Try to extract JSON from string
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
            else:
                data = {"origins": []}
        else:
            data = {"origins": []}

        # Extract origins
        if 'origins' in data and isinstance(data['origins'], list):
            origins = []
            for entry in data['origins']:
                if isinstance(entry, dict) and 'product_index' in entry and 'origin' in entry:
                    origins.append({
                        'product_index': int(entry['product_index']),
                        'origin': entry['origin']
                    })
            return origins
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

    result = extract_origins(page7, data, debug=True)

    # Save
    output_path = Path("src/test/adonis_20260122.json")
    output_path.write_text(json.dumps({"products": result['products']}, indent=2, ensure_ascii=False))
    print(f"✅ Sauvegardé: {output_path}")
