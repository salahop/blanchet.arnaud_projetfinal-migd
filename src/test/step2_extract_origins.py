#!/usr/bin/env python3
"""
ÉTAPE 2: Extraction des origines (provenance) pour chaque produit

Objectif: 100% de précision sur les origines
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


def extract_origins(image: Image.Image, data: Dict, debug: bool = False, provider: str = "openai") -> Dict:
    """
    Extrait les origines (provenance) pour chaque produit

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
        vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-5-20250929")
    else:
        vlm = LLMOCRExtractor(provider="openai", model="gpt-4o")

    # Encode image
    img_base64 = _encode_image(image)

    # Build product list for prompt
    product_names = [p['name'] for p in products]
    product_list_str = "\n".join([f"{i+1}. {name}" for i, name in enumerate(product_names)])

    # Ultra-detailed prompt for 100% accuracy on origins (restore original that worked)
    prompt = f"""CIRCULAIRE D'ÉPICERIE - EXTRACTION DES ORIGINES (PROVENANCE) UNIQUEMENT

Tu vois une PAGE COMPLÈTE d'une circulaire d'épicerie québécoise.

🎯 MISSION ULTRA-CIBLÉE: Pour CHAQUE produit listé ci-dessous, trouver UNIQUEMENT son ORIGINE (pays/provenance).

⚠️ IMPORTANT: Tu dois SEULEMENT extraire les ORIGINES (pays), PAS les prix, PAS les unités, PAS les noms complets!

⚠️ RÈGLE CRITIQUE SUR LES ORIGINES:
   - **SEULEMENT les FRUITS et LÉGUMES FRAIS ont des origines!**
   - Viandes, poissons, fromages, produits transformés, épicerie → "N/A"
   - Si le produit N'EST PAS un fruit/légume frais → automatiquement "N/A"
   - Si c'est un fruit/légume MAIS aucune origine visible → "N/A"

📋 LISTE DES {len(product_names)} PRODUITS (dans l'ordre GAUCHE → DROITE, HAUT → BAS):

{product_list_str}

📝 STRATÉGIE POUR TROUVER LES ORIGINES:

1. **Commence au COIN EN HAUT À GAUCHE** avec le produit #1
2. **Pour CHAQUE produit dans l'ordre**:
   - Trouve visuellement le produit sur la page
   - Lis le texte SOUS ou JUSTE APRÈS le nom du produit
   - Cherche le pays/région d'origine (ex: "USA", "États-Unis", "Mexique", "Espagne", "Chine", "Afrique du Sud", etc.)
   - Si AUCUNE origine visible: mettre "N/A"
3. **Parcours TOUS les produits de 1 à {len(product_names)} dans l'ordre**

⚠️ RÈGLES CRITIQUES POUR LES ORIGINES:

**1. Format des origines:**
   - Un seul pays: "États-Unis" ou "Mexique" ou "Espagne"
   - Plusieurs pays: "États-Unis, Afrique du Sud" ou "États-Unis, Égypte"
   - Aucune origine visible: "N/A"

**2. Normalisation des noms de pays:**
   - "USA" → "États-Unis"
   - "US" → "États-Unis"
   - "Mexico" → "Mexique"
   - "Spain" → "Espagne"
   - "China" → "Chine"
   - "South Africa" → "Afrique du Sud"
   - "Turkey" → "Turquie"
   - "Morocco" → "Maroc"
   - "Egypt" → "Égypte"
   - "Canada" → "Canada"
   - "Florida" → "États-Unis"

**3. Où chercher l'origine:**
   - Texte SOUS le nom du produit
   - Texte À CÔTÉ du nom (généralement en plus petit)
   - Texte PRÈS du prix
   - Format typique: "Product Name [Country] $Price"

**4. Pas d'origine = "N/A":**
   - Si tu ne vois AUCUN pays/provenance: "N/A"
   - Ne devine JAMAIS
   - Mieux vaut "N/A" qu'une origine incorrecte

🔍 EXEMPLES CONCRETS:

Image montre "Citrons Meyer USA $2.99":
→ Origin: "États-Unis"

Image montre "Oranges Navel South Africa $1.99":
→ Origin: "Afrique du Sud"

Image montre "Citrons US, Egypt $4.99":
→ Origin: "États-Unis, Égypte"

Image montre "Pommes $3.99" (pas de pays visible):
→ Origin: "N/A"

✅ VÉRIFICATION FINALE avant de répondre:

- [ ] Parcouru TOUS les {len(product_names)} produits dans l'ordre?
- [ ] Pour chaque produit, cherché le texte sous/près du nom?
- [ ] Origines en FRANÇAIS (États-Unis pas USA)?
- [ ] "N/A" seulement si AUCUNE origine visible?
- [ ] Plusieurs pays séparés par virgule si applicable?

📝 FORMAT JSON REQUIS (ORIGINES UNIQUEMENT - PAS DE PRIX, PAS D'UNITÉS):

⚠️ TU DOIS RETOURNER EXACTEMENT CE FORMAT - SEULEMENT product_index et origin:

{{
  "origins": [
    {{"product_index": 1, "origin": "États-Unis"}},
    {{"product_index": 2, "origin": "États-Unis, Afrique du Sud"}},
    {{"product_index": 3, "origin": "États-Unis, Égypte"}},
    {{"product_index": 4, "origin": "Mexique"}},
    {{"product_index": 5, "origin": "États-Unis"}},
    {{"product_index": 6, "origin": "États-Unis"}},
    {{"product_index": 7, "origin": "Afrique du Sud"}},
    {{"product_index": 8, "origin": "États-Unis"}},
    {{"product_index": 9, "origin": "Chine"}},
    {{"product_index": 10, "origin": "Turquie"}},
    {{"product_index": 11, "origin": "Espagne"}},
    {{"product_index": 12, "origin": "États-Unis"}},
    {{"product_index": 13, "origin": "Maroc"}},
    {{"product_index": 14, "origin": "Mexique"}},
    {{"product_index": 15, "origin": "États-Unis"}},
    {{"product_index": 16, "origin": "Afrique du Sud"}}
  ]
}}

🚨 RAPPEL FINAL CRITIQUE:
- Retourne EXACTEMENT {len(product_names)} entrées dans le tableau "origins"
- Chaque entrée: {{"product_index": N, "origin": "..."}}
- NE RETOURNE PAS: name, price, unit, discount, ou autres champs!
- Parcours les produits dans l'ORDRE (1 à {len(product_names)})
- Cherche le pays SOUS/PRÈS de chaque nom de produit
- Noms de pays en FRANÇAIS
- "N/A" si aucune origine visible
"""

    # PAS de try/except - laisser les exceptions remonter à l'orchestrateur pour retry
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

    # Si aucune origine extraite (VLM n'a rien trouvé sur la page), remplir avec N/A
    if not origins_data:
        if debug:
            print("   ℹ️  Aucune origine trouvée - remplissage avec N/A (normal pour certaines pages)")
            print()
        # Ne rien faire - laisser les produits sans champ 'origin'
        # C'est OK, cela signifie que cette page n'a pas d'origines
    else:
        # Update products with origins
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
