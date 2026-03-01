#!/usr/bin/env python3
"""
ÉTAPE 1: Extraction des noms de produits UNIQUEMENT

Objectif: 100% de précision sur les noms
Stratégie: VLM ultra-ciblé sur l'identification des produits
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


def extract_names(image: Image.Image, data: Dict, debug: bool = False, provider: str = "openai") -> Dict:
    """
    Extrait UNIQUEMENT les noms de produits

    Pour les pages denses (tall pages), divise l'image en sections pour une meilleure extraction.

    Args:
        image: Image PIL de la page
        data: Dictionnaire de données avec retailer, date, page
        debug: Mode debug
        provider: Provider VLM ("openai" ou "anthropic")

    Returns:
        data: Dictionnaire mis à jour avec products contenant name + metadata
    """
    print("🎯 MISSION: Extraire TOUS les noms de produits (100% précision)")
    print()

    # Extract metadata
    retailer = data.get('retailer')
    date = data.get('date')
    page = data.get('page')

    # Initialize VLM
    if provider == "anthropic":
        vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-6")
    elif provider == "mistral":
        vlm = LLMOCRExtractor(provider="mistral")
    else:
        vlm = LLMOCRExtractor(provider="openai", model="gpt-5.2")

    # Check if page is dense (tall or large) - if so, split into sections
    aspect_ratio = image.height / image.width
    total_pixels = image.width * image.height

    # Split if tall (aspect > 1.5) OR large (> 15MP) for better extraction
    if aspect_ratio > 1.5 or total_pixels > 15_000_000:
        # Dense page - split into sections for better extraction
        if debug:
            mp = total_pixels / 1_000_000
            print(f"📐 Page dense détectée (ratio={aspect_ratio:.2f}, {mp:.1f}MP) - Division en sections")
        products = _extract_names_split(image, vlm, debug=debug)
    else:
        # Normal page - process as single image
        if debug:
            print(f"📐 Page normale (ratio={aspect_ratio:.2f}) - Traitement standard")
        products = _extract_names_single(image, vlm, debug=debug)

    # Verification pass to find missed duplicate products
    products = _verify_duplicate_products(image, products, vlm, debug=debug)

    # Add metadata to each product
    for product in products:
        product['retailer'] = retailer
        product['date'] = date
        product['page'] = page

    if debug:
        print(f"✅ {len(products)} noms extraits au total")
        print()
        for i, p in enumerate(products, 1):
            print(f"   {i}. {p['name']}")
        print()

    # Update data with products
    data['products'] = products
    return data


def _verify_duplicate_products(image: Image.Image, products: List[Dict], vlm: LLMOCRExtractor, debug: bool = False) -> List[Dict]:
    """
    Verification pass to find products that might appear multiple times with different prices.

    Common cases: Citrons (unit vs bag), Pamplemousse (bulk vs bag), Oranges (lb vs bag)
    """
    # Find products that typically have duplicates (citrus, fruits sold by unit AND bag)
    potential_duplicates = []
    duplicate_patterns = ['citron', 'pamplemousse', 'orange', 'clémentine', 'clementine', 'lime', 'pomme']

    for product in products:
        name_lower = product['name'].lower()
        for pattern in duplicate_patterns:
            if pattern in name_lower:
                potential_duplicates.append(product['name'])
                break

    if not potential_duplicates:
        return products

    if debug:
        print(f"\n   🔍 Vérification des doublons potentiels: {len(potential_duplicates)} produits")

    # Do a focused verification call
    products_str = "\n".join([f"- {name}" for name in potential_duplicates])

    img_base64 = _encode_image(image)

    prompt = f"""VÉRIFICATION DES PRODUITS EN DOUBLE

Tu vois une circulaire d'épicerie. J'ai déjà extrait ces produits:

{products_str}

🔍 MISSION: Vérifie si ces produits apparaissent PLUSIEURS FOIS sur la page avec des PRIX ou FORMATS DIFFÉRENTS.

Par exemple:
- "Citrons" peut apparaître à 0.50$/unité ET à 4.99$/2lb = 2 produits différents
- "Pamplemousse rose" peut apparaître en vrac ET en sac de 3lb = 2 produits différents
- "Oranges" peut apparaître à 1.99$/lb ET à 3.99$/sac = 2 produits différents

⚠️ IMPORTANT:
- Compte le NOMBRE D'ENCADRÉS/PRIX différents pour chaque produit
- Si tu vois 2 encadrés avec des prix différents pour le même nom = 2 produits

📝 FORMAT JSON:
{{
  "duplicates": [
    {{"name": "Citrons", "count": 2}},
    {{"name": "Pamplemousse rose", "count": 1}},
    ...
  ]
}}

Retourne le nombre EXACT d'occurrences pour chaque produit listé."""

    try:
        response = vlm._call_llm(img_base64, prompt, max_tokens=1000)


        # Parse response - handle both 'duplicates' and 'products' formats
        if isinstance(response, dict):
            if 'duplicates' in response:
                # Expected format: {"duplicates": [{"name": "...", "count": N}]}
                for entry in response['duplicates']:
                    name = entry.get('name', '')
                    count = entry.get('count', 1)

                    if count > 1:
                        current_count = sum(1 for p in products if _names_similar(p['name'], name))
                        missing = count - current_count
                        if missing > 0:
                            if debug:
                                print(f"      ✏️  Ajout de {missing} doublon(s) pour: {name}")
                            for _ in range(missing):
                                products.append({"name": name})

            elif 'products' in response:
                # Fallback format: {"products": [{"name": "..."}]} - count occurrences
                from collections import Counter
                vlm_names = [p.get('name', '') for p in response['products']]
                name_counts = Counter()

                for vlm_name in vlm_names:
                    # Find which of our potential duplicates this matches
                    for pot_dup in potential_duplicates:
                        if _names_similar(vlm_name, pot_dup):
                            name_counts[pot_dup] += 1
                            break


                for name, count in name_counts.items():
                    if count > 1:
                        current_count = sum(1 for p in products if _names_similar(p['name'], name))
                        missing = count - current_count
                        if missing > 0:
                            if debug:
                                print(f"      ✏️  Ajout de {missing} doublon(s) pour: {name}")
                            for _ in range(missing):
                                products.append({"name": name})

    except Exception as e:
        if debug:
            print(f"      ⚠️  Erreur vérification: {e}")

    return products


def _names_similar(name1: str, name2: str) -> bool:
    """Check if two product names are similar."""
    from difflib import SequenceMatcher
    n1 = name1.lower().strip()
    n2 = name2.lower().strip()
    return SequenceMatcher(None, n1, n2).ratio() >= 0.8


def _extract_names_split(image: Image.Image, vlm: LLMOCRExtractor, debug: bool = False) -> List[Dict]:
    """
    Extract names by splitting the image into horizontal sections.

    This approach works better for dense flyer pages with many products.
    """
    # Determine number of sections based on aspect ratio
    # More sections = better accuracy on dense pages but more API calls
    aspect_ratio = image.height / image.width
    if aspect_ratio >= 2.0:
        num_sections = 4
    elif aspect_ratio >= 1.7:
        num_sections = 3
    else:
        num_sections = 2

    if debug:
        print(f"   Diviser en {num_sections} sections")

    # Split image into sections with 10% overlap to catch products at boundaries
    section_height = image.height // num_sections
    overlap = int(section_height * 0.1)

    all_products = []

    for i in range(num_sections):
        # Calculate section boundaries with overlap
        top = max(0, i * section_height - overlap)
        bottom = min(image.height, (i + 1) * section_height + overlap)

        # Crop section
        section = image.crop((0, top, image.width, bottom))

        if debug:
            print(f"\n   📷 Section {i+1}/{num_sections} (y={top}-{bottom})")

        # Extract names from this section
        section_products = _extract_names_single(section, vlm, debug=debug, section_info=f"{i+1}/{num_sections}")

        # Add section bounds to each product for later steps
        for product in section_products:
            product['_section_bounds'] = {
                'top': top,
                'bottom': bottom,
                'section_index': i,
                'total_sections': num_sections
            }

        if debug:
            print(f"      → {len(section_products)} produits trouvés")

        all_products.extend(section_products)

    # Deduplicate products (due to overlap, some might appear twice)
    unique_products = _deduplicate_products(all_products, debug=debug)

    if debug:
        print(f"\n   🔄 Déduplication: {len(all_products)} → {len(unique_products)} produits")

    return unique_products


def _deduplicate_products(products: List[Dict], debug: bool = False) -> List[Dict]:
    """
    Remove duplicate products based on name similarity.
    """
    if not products:
        return []

    from difflib import SequenceMatcher

    def similar(a: str, b: str, threshold: float = 0.95) -> bool:
        """Check if two names are similar enough to be considered duplicates.

        High threshold (0.95) to preserve legitimate duplicates like:
        - "Citrons" (unit) vs "Citrons" (2lb bag)
        - "Pamplemousse rose" vs "Pamplemousses rose"
        Only merge truly identical or near-identical names from section overlap.
        """
        a_norm = a.lower().strip()
        b_norm = b.lower().strip()
        return SequenceMatcher(None, a_norm, b_norm).ratio() >= threshold

    unique = []
    for product in products:
        name = product['name']
        is_duplicate = False

        for existing in unique:
            if similar(name, existing['name']):
                is_duplicate = True
                # Keep the longer/more complete name
                if len(name) > len(existing['name']):
                    existing['name'] = name
                break

        if not is_duplicate:
            unique.append(product)

    return unique


def _extract_names_single(image: Image.Image, vlm: LLMOCRExtractor, debug: bool = False, section_info: str = None) -> List[Dict]:
    """
    Extract names from a single image (or section).
    """
    # Encode image
    img_base64 = _encode_image(image)

    # Ultra-focused prompt for names ONLY
    prompt = """CIRCULAIRE D'ÉPICERIE - EXTRACTION DES NOMS DE PRODUITS

Tu vois une page d'une circulaire d'épicerie québécoise. Ta mission: extraire le NOM de chaque produit en promotion.

📋 MÉTHODE:
1. Scanne CHAQUE ENCADRÉ DE PROMOTION (zone avec un prix)
2. Pour chaque encadré, extrais UN nom de produit
3. Scanne de gauche à droite, haut en bas

⚠️ RÈGLE #1 - OFFRES COMBINÉES "X ou Y" ⚠️ ULTRA CRITIQUE

Dans les circulaires, certains encadrés montrent DEUX produits avec UN SEUL PRIX.
Ces produits sont connectés par "ou" / "or" - c'est une OFFRE COMBINÉE.

🔍 COMMENT RECONNAÎTRE UNE OFFRE COMBINÉE:
- Tu vois DEUX images de produits dans le MÊME encadré
- Il y a UN SEUL prix pour les deux
- Il y a souvent le mot "ou" ou "or" (parfois en petit)

✅ EXEMPLES D'OFFRES COMBINÉES (UN seul produit à extraire):
- Image de pâtes + image de sauce tomate + "ou" + un prix → "Pâtes DeCecco ou coulis de tomates Cesar"
- Image de brocoli + image de champignons + un prix → "Brocoli couronne ou champignons blancs"
- Image de noix + image de mélange + un prix → "Noix de Grenoble ou mélange oriental Cedar"
- Image de poulet + image de tourtière + un prix → "Pâté au poulet ou tourtière St-Hubert"
- Image de frites + image de pommes de terre + un prix → "Frites Cavendish ou pommes de terre Cedar"

❌ ERREUR À NE JAMAIS FAIRE:
- NE JAMAIS extraire "Pâtes DeCecco" ET "Coulis de tomates" comme 2 produits séparés
- Si tu vois 2 produits dans le MÊME encadré → c'est UN SEUL produit "X ou Y"

⚠️ RÈGLE #2 - PRODUITS EN DOUBLE = EXTRAIRE CHAQUE OCCURRENCE

Si le MÊME produit apparaît PLUSIEURS FOIS avec des PRIX DIFFÉRENTS:
- "Citrons" à 0.50$/unité ET "Citrons" à 4.99$/2lb = 2 produits distincts
- "Oranges" à 1.99$/lb ET "Oranges" à 3.99$/3lb = 2 produits distincts
- Chaque encadré avec un prix = 1 produit à extraire, MÊME si le nom est identique!

⚠️ RÈGLE #3 - EXTRAIS LE NOM COMPLET

- Marque si visible: "Café Lavazza", "Ketchup Heinz", "Fromage Emmi"
- Qualificatifs: "frais", "congelé", "biologique"
- Variétés: "Oranges Cara Cara", "Oranges Navel"

⚠️ RÈGLE #4 - NE PAS INCLURE

- Pays d'origine (États-Unis, Mexique, etc.)
- Prix (2.99$, 50¢)
- Poids (1lb, 500g, 454g)

⚠️ RÈGLE #5 - ANTI-HALLUCINATION

- Extrais UNIQUEMENT ce que tu vois CLAIREMENT
- Si tu n'es pas sûr, N'INCLUS PAS

📝 FORMAT JSON:

{
  "products": [
    {"name": "Rôti de filet mignon de boeuf frais"},
    {"name": "Brocoli couronne ou champignons blancs"},
    {"name": "Pâtes DeCecco ou coulis de tomates Cesar"},
    {"name": "Noix de Grenoble ou mélange oriental Cedar"},
    {"name": "Frites Cavendish ou pommes de terre Cedar"}
  ],
  "total_count": <nombre>
}

🔍 VÉRIFICATION FINALE:
- [ ] Chaque encadré avec 2 produits = UN seul nom "X ou Y"?
- [ ] Scanné toute la section/page jusqu'en bas à droite?
- [ ] Aucun produit inventé/deviné?
"""

    try:
        if debug:
            section_str = f" (section {section_info})" if section_info else ""
            print(f"      📞 Appel VLM{section_str}...")

        response = vlm._call_llm(img_base64, prompt, max_tokens=2000)

        # Parse response
        products = _parse_names_response(response, debug=False)  # Don't double-print parsing

        return products

    except Exception as e:
        print(f"❌ Erreur lors de l'extraction: {e}")
        import traceback
        traceback.print_exc()
        return []


def _encode_image(image: Image.Image, max_size_mb: float = 19.0) -> str:
    """
    Encode image to base64, compressing if needed to stay under max_size_mb

    Args:
        image: PIL Image
        max_size_mb: Maximum size in MB (default 19 for OpenAI API 20MB limit with margin)

    Note: OpenAI has 20MB limit, Claude has 5MB limit. We use higher quality for better OCR.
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
            # Success - log compression stats
            print(f"   📦 Image: {img.width}x{img.height} (scale={img_scale:.2f}, quality={quality}, size={size/1024/1024:.2f}MB)")
            return base64.b64encode(buffered.getvalue()).decode('utf-8')

    # Last resort: moderate compression
    buffered = BytesIO()
    small_img = image.resize((int(image.width * 0.5), int(image.height * 0.5)), Image.Resampling.LANCZOS)
    small_img.save(buffered, format="JPEG", quality=70)
    size = buffered.tell()
    print(f"   ⚠️  Compression: {small_img.width}x{small_img.height} (quality=70, size={size/1024/1024:.2f}MB)")
    return base64.b64encode(buffered.getvalue()).decode('utf-8')


def _parse_names_response(response, debug: bool = False) -> List[Dict]:
    """Parse VLM response to extract product names"""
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
                data = {"products": []}
        elif isinstance(response, str):
            # Try to extract JSON from string
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
            else:
                data = {"products": []}
        else:
            data = {"products": []}

        # Extract products
        if 'products' in data and isinstance(data['products'], list):
            products = []
            for p in data['products']:
                if isinstance(p, dict) and 'name' in p:
                    name = p['name'].strip()
                    if name and len(name) > 1:
                        products.append({"name": name})

            return products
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

    data = {
        "retailer": "adonis",
        "date": "20260122",
        "page": 7,
        "products": []
    }

    result = extract_names(page7, data, debug=True)

    # Save
    output_path = Path("src/test/adonis_20260122.json")
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"✅ Sauvegardé: {output_path}")
