#!/usr/bin/env python3
"""
ÉTAPE 6: Validation et correction des extractions

Objectif: Améliorer la qualité finale des données extraites
Stratégie: 3 tâches de validation/correction:
  1. Détection et suppression des doublons
  2. Re-extraction des origines manquantes pour les produits frais
  3. Re-extraction des prix réguliers manquants (si certains produits en ont)
"""

import base64
import json
import re
from io import BytesIO
from typing import Dict, List, Tuple, Optional
from PIL import Image, ImageEnhance
from collections import defaultdict
from difflib import SequenceMatcher

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.ocr_llm import LLMOCRExtractor


def _enhance_for_small_text(image: Image.Image) -> Image.Image:
    """Enhance image to make small text more readable for VLM re-extraction."""
    if image.mode != 'RGB':
        image = image.convert('RGB')
    enhancer = ImageEnhance.Contrast(image)
    img = enhancer.enhance(1.5)
    enhancer = ImageEnhance.Sharpness(img)
    img = enhancer.enhance(2.0)
    return img


# Keywords that indicate fresh produce (fruits, vegetables, meat, fish)
FRESH_PRODUCE_KEYWORDS = [
    # Fruits
    'pomme', 'orange', 'banane', 'raisin', 'fraise', 'framboise', 'bleuet', 'cerise',
    'poire', 'pêche', 'nectarine', 'abricot', 'prune', 'mangue', 'ananas', 'melon',
    'cantaloup', 'pastèque', 'kiwi', 'citron', 'lime', 'limette', 'pamplemousse',
    'clémentine', 'mandarine', 'avocat', 'grenade', 'figue', 'datte', 'litchi',
    'fruit de la passion', 'papaye', 'goyave', 'carambole', 'mûre', 'groseille',
    # Légumes
    'tomate', 'concombre', 'laitue', 'salade', 'épinard', 'chou', 'brocoli',
    'chou-fleur', 'carotte', 'céleri', 'poivron', 'piment', 'oignon', 'ail',
    'échalote', 'poireau', 'asperge', 'haricot', 'pois', 'maïs', 'pomme de terre',
    'patate', 'aubergine', 'courgette', 'courge', 'citrouille', 'radis', 'navet',
    'betterave', 'fenouil', 'artichaut', 'champignon', 'persil', 'coriandre',
    'basilic', 'menthe', 'aneth', 'thym', 'romarin', 'estragon', 'ciboulette',
    'gourgane', 'fève',
    # Viandes
    'poulet', 'boeuf', 'porc', 'agneau', 'veau', 'dinde', 'canard', 'lapin',
    'côtelette', 'steak', 'rôti', 'filet', 'cuisse', 'aile', 'poitrine',
    'haché', 'saucisse', 'merguez', 'chorizo',
    'pilon', 'darne', 'gigot', 'longe', 'palette', 'escalope',
    'prosciutto', 'jambon',
    # Poissons et fruits de mer
    'saumon', 'truite', 'tilapia', 'morue', 'sole', 'thon', 'sardine', 'maquereau',
    'crevette', 'homard', 'crabe', 'moule', 'huître', 'pétoncle', 'calmar',
    'pieuvre', 'poulpe',
    'doré', 'flétan', 'bar', 'vivaneau',
]


# Keywords for ONLY fresh fruits & vegetables (NOT meat, fish, dairy)
# Used by origin false positive filter — origins are only relevant for produce
FRESH_FRUIT_VEG_KEYWORDS = [
    # Fruits
    'pomme', 'orange', 'banane', 'raisin', 'fraise', 'framboise', 'bleuet', 'cerise',
    'poire', 'pêche', 'nectarine', 'abricot', 'prune', 'mangue', 'ananas', 'melon',
    'cantaloup', 'pastèque', 'kiwi', 'citron', 'lime', 'limette', 'pamplemousse',
    'clémentine', 'mandarine', 'avocat', 'grenade', 'figue', 'datte', 'litchi',
    'fruit de la passion', 'papaye', 'goyave', 'carambole', 'mûre', 'groseille',
    'fruit', 'agrume', 'baie',
    # Légumes
    'tomate', 'concombre', 'laitue', 'salade', 'épinard', 'chou', 'brocoli',
    'chou-fleur', 'carotte', 'céleri', 'poivron', 'piment', 'oignon', 'ail',
    'échalote', 'poireau', 'asperge', 'haricot vert', 'pois', 'maïs', 'pomme de terre',
    'patate', 'aubergine', 'courgette', 'courge', 'citrouille', 'radis', 'navet',
    'betterave', 'fenouil', 'artichaut', 'champignon', 'persil', 'coriandre',
    'basilic', 'menthe', 'aneth', 'thym', 'romarin', 'estragon', 'ciboulette',
    'gourgane', 'fève', 'légume', 'verdure', 'fines herbes',
    'tangelo', 'pomelo', 'kumquat', 'plantain',
]


def _is_fresh_fruit_or_vegetable(product_name: str) -> bool:
    """Check if a product is a fresh fruit or vegetable (NOT meat, fish, dairy)."""
    name_lower = product_name.lower()
    # Use word boundary matching to avoid false positives (e.g., "ail" in "ailes")
    for keyword in FRESH_FRUIT_VEG_KEYWORDS:
        pattern = r'\b' + re.escape(keyword) + r'[es]?\b'
        if re.search(pattern, name_lower):
            return True
    return False


def validate_extraction(image: Image.Image, data: Dict, debug: bool = False, provider: str = "openai") -> Dict:
    """
    Étape 6: Validation et correction des extractions

    Effectue 3 tâches de validation:
    1. Détection et suppression des doublons
    2. Re-extraction des origines manquantes pour les produits frais
    3. Re-extraction des prix réguliers manquants

    Args:
        image: Image PIL de la page
        data: Dictionnaire avec products (extraction complète des étapes 1-5)
        debug: Mode debug
        provider: Provider VLM ("openai" ou "anthropic")

    Returns:
        data: Dictionnaire avec products validés et corrigés
    """
    print("🎯 MISSION: Valider et corriger les extractions (3 tâches)")
    print()

    products = data.get('products', [])

    if not products:
        print("⚠️  Aucun produit à valider")
        return data

    # Initialize VLM with the specified provider
    if provider == "anthropic":
        vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-6")
    elif provider == "mistral":
        vlm = LLMOCRExtractor(provider="mistral")
    else:
        vlm = LLMOCRExtractor(provider="openai", model="gpt-5.2")

    initial_count = len(products)

    # =========================================================================
    # TÂCHE 1: Détection et suppression des doublons
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 1: Détection des doublons")
    print("=" * 60)
    print()

    products = _remove_duplicates(image, products, vlm, debug=debug)

    duplicates_removed = initial_count - len(products)
    if duplicates_removed > 0:
        print(f"   ✅ {duplicates_removed} doublon(s) supprimé(s)")
    else:
        print("   ✅ Aucun doublon détecté")
    print()

    # =========================================================================
    # TÂCHE 2: Re-extraction des origines manquantes (produits frais)
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 2: Re-extraction des origines manquantes")
    print("=" * 60)
    print()

    products = _extract_missing_origins(image, products, vlm, debug=debug)
    print()

    # =========================================================================
    # TÂCHE 3: Re-extraction des prix réguliers manquants
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 3: Re-extraction des prix réguliers manquants")
    print("=" * 60)
    print()

    products = _extract_missing_regular_prices(image, products, vlm, debug=debug)
    print()

    # =========================================================================
    # TÂCHE 4: Vérification croisée des prix réguliers avec Anthropic
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 4: Vérification croisée des prix réguliers")
    print("=" * 60)
    print()

    products = _verify_regular_prices_ensemble(image, products, debug=debug)
    print()

    # =========================================================================
    # TÂCHE 5: Vérification universelle des rabais (attrape les erreurs 10x)
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 5: Vérification universelle des rabais")
    print("=" * 60)
    print()

    products = _sanity_check_discounts(products, debug=debug)
    print()

    # =========================================================================
    # TÂCHE 6a: Extraction des badges rabais (pour badge math)
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 6a: Extraction des badges rabais")
    print("=" * 60)
    print()

    products = _extract_badges(image, products, vlm, debug=debug)
    print()

    # =========================================================================
    # TÂCHE 6b: Validation badge math (remplir/corriger prix réguliers via badges)
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 6b: Validation badge math")
    print("=" * 60)
    print()

    products = _validate_badge_math(products, debug=debug)
    print()

    # =========================================================================
    # TÂCHE 7: Filtre des faux positifs d'origines (non-produce → null)
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 7: Filtre origines faux positifs")
    print("=" * 60)
    print()

    products = _filter_origin_false_positives(products, debug=debug)
    print()

    # =========================================================================
    # TÂCHE 8: Vérification des quantités (unité → poids pour produits frais)
    # =========================================================================
    print("=" * 60)
    print("TÂCHE 8: Vérification des quantités")
    print("=" * 60)
    print()

    products = _verify_quantities(image, products, vlm, debug=debug)
    print()

    # Update data
    data['products'] = products
    data['_validation_completed'] = True  # Marker for orchestrator to know step 6 completed

    # Summary
    print("=" * 60)
    print("RÉSUMÉ VALIDATION")
    print("=" * 60)
    print(f"   Produits initiaux: {initial_count}")
    print(f"   Produits finaux: {len(products)}")
    print(f"   Doublons supprimés: {duplicates_removed}")
    origins_count = sum(1 for p in products if p.get('origin'))
    regular_prices_count = sum(1 for p in products if p.get('regular_price'))
    print(f"   Produits avec origine: {origins_count}/{len(products)}")
    print(f"   Produits avec prix régulier: {regular_prices_count}/{len(products)}")
    print()

    return data


def _is_fresh_produce(product_name: str) -> bool:
    """Check if a product is fresh produce based on its name."""
    name_lower = product_name.lower()
    return any(keyword in name_lower for keyword in FRESH_PRODUCE_KEYWORDS)


def _validate_product_count(image: Image.Image, products: List[Dict], vlm: LLMOCRExtractor, debug: bool = False) -> List[Dict]:
    """
    Validate the product count by asking the VLM to count products on the page.
    If the extracted count significantly exceeds the VLM count, ask the VLM to identify
    false positives (products not actually visible on the page).

    Like CropFirst's "VERIFICATION DU DECOMPTE" step.
    """
    extracted_count = len(products)
    if extracted_count == 0:
        return products

    # Step 1: Ask VLM to count products on the page
    img_b64 = _encode_image(image)

    count_prompt = """Compte le nombre EXACT de produits DISTINCTS visibles sur cette page de circulaire.

RÈGLES DE COMPTAGE:
- Chaque produit avec son propre encart/espace = 1 produit
- Les variantes dans un même encart (ex: "Poulet entier ou cuisses") = 1 produit (pas 2)
- Les produits groupés sous un même prix (ex: "Beurre d'arachide ou confiture") = 1 produit
- NE compte PAS les bannières/headers/logos/publicités
- NE compte PAS les coupons ou offres de fidélité sans produit spécifique

Réponds UNIQUEMENT avec un JSON:
{"product_count": <nombre>}"""

    try:
        response = vlm._call_llm(
            img_b64,
            count_prompt,
            max_tokens=100,
            temperature=0,
        )

        if isinstance(response, dict):
            count_data = response
        elif isinstance(response, str):
            count_data = json.loads(response)
        else:
            count_data = {}

        vlm_count = count_data.get('product_count', extracted_count)
        print(f"   Décompte VLM: {vlm_count}, Extrait: {extracted_count}")

    except (json.JSONDecodeError, Exception) as e:
        print(f"   ⚠️  Erreur lors du comptage VLM: {e}")
        return products

    # Step 2: If extracted count is significantly higher, identify false positives
    # Tolerance: allow up to 2 extra products (VLM counting can be slightly off)
    excess = extracted_count - vlm_count
    if excess <= 2:
        print(f"   ✅ Décompte OK (différence: {excess})")
        return products

    print(f"   ⚠️  {excess} produit(s) en excès — vérification des faux positifs")

    # Step 3: Send product list to VLM and ask which ones are NOT on the page
    product_list = "\n".join([f"{i+1}. {p.get('name', '???')}" for i, p in enumerate(products)])

    verify_prompt = f"""J'ai extrait {extracted_count} produits de cette page de circulaire, mais le décompte visuel indique environ {vlm_count} produits.

Voici la liste extraite:
{product_list}

Examine attentivement l'image et identifie les produits qui NE SONT PAS réellement visibles sur la page (faux positifs, hallucinations).

ATTENTION:
- Un produit qui apparaît dans un encart partagé (ex: "X ou Y") est VALIDE même s'il n'a pas son propre encart
- Un produit partiellement visible (coupé en bordure) est VALIDE
- Seuls les produits complètement ABSENTS de la page sont des faux positifs

Réponds avec un JSON:
{{"false_positives": [<numéros des produits faux positifs, ex: 5, 12, 23>]}}

Si tous les produits sont valides, réponds: {{"false_positives": []}}"""

    try:
        response = vlm._call_llm(
            img_b64,
            verify_prompt,
            max_tokens=200,
            temperature=0,
        )

        if isinstance(response, dict):
            verify_data = response
        elif isinstance(response, str):
            verify_data = json.loads(response)
        else:
            verify_data = {}
        false_positive_indices = verify_data.get('false_positives', [])

        if not false_positive_indices:
            print(f"   VLM confirme: tous les produits sont valides")
            return products

        # Convert 1-indexed to 0-indexed and validate
        to_remove = set()
        for idx in false_positive_indices:
            zero_idx = idx - 1
            if 0 <= zero_idx < len(products):
                to_remove.add(zero_idx)
                if debug:
                    print(f"      ❌ Faux positif: #{idx} {products[zero_idx].get('name', '???')}")

        if to_remove:
            products = [p for i, p in enumerate(products) if i not in to_remove]
            print(f"   {len(to_remove)} faux positif(s) identifié(s) et supprimé(s)")
        else:
            print(f"   Aucun faux positif confirmé")

    except (json.JSONDecodeError, Exception) as e:
        print(f"   ⚠️  Erreur lors de la vérification: {e}")

    return products


def _name_similarity(name1: str, name2: str) -> float:
    """Calculate similarity ratio between two product names."""
    n1 = name1.lower().strip()
    n2 = name2.lower().strip()
    return SequenceMatcher(None, n1, n2).ratio()


def _find_potential_duplicates(products: List[Dict]) -> List[Tuple[int, int]]:
    """
    Find pairs of products that might be duplicates.

    Returns list of (index1, index2) pairs where names are very similar.
    """
    duplicates = []
    n = len(products)

    for i in range(n):
        for j in range(i + 1, n):
            similarity = _name_similarity(products[i]['name'], products[j]['name'])
            if similarity >= 0.85:  # 85% similarity threshold
                duplicates.append((i, j))

    return duplicates


def _count_attributes(product: Dict) -> int:
    """Count the number of non-empty attributes a product has."""
    count = 0
    if product.get('name'):
        count += 1
    if product.get('origin'):
        count += 1
    if product.get('quantity'):
        count += 1
    if product.get('price') is not None:
        count += 1
    if product.get('regular_price') is not None:
        count += 1
    return count


def _remove_null_price_ghosts(products: List[Dict], debug: bool = False) -> List[Dict]:
    """
    Pre-dedup pass: remove section-overlap ghosts.

    When overlapping sections extract the same product, one copy may have price=null
    (partial read from a crop edge). If another product with similar name HAS a price,
    the null-price entry is a ghost and should be removed.
    """
    indices_to_remove = set()
    n = len(products)

    for i in range(n):
        if i in indices_to_remove:
            continue
        if products[i].get('price') is not None:
            continue  # Has a price, not a ghost

        # This product has no price — check if a similar-named product has one
        for j in range(n):
            if i == j or j in indices_to_remove:
                continue
            if products[j].get('price') is None:
                continue  # Also no price, can't determine which is the ghost

            similarity = _name_similarity(products[i]['name'], products[j]['name'])
            if similarity >= 0.70:
                # Product i is a null-price ghost of product j
                if debug:
                    print(f"   🗑️ Ghost supprimé: '{products[i]['name'][:50]}' (price=null, doublon de '{products[j]['name'][:50]}')")
                indices_to_remove.add(i)
                break

    if indices_to_remove:
        products = [p for i, p in enumerate(products) if i not in indices_to_remove]
        if debug:
            print(f"   → {len(indices_to_remove)} ghost(s) supprimé(s)")

    return products


def _remove_duplicates(image: Image.Image, products: List[Dict], vlm, debug: bool = False) -> List[Dict]:
    """
    TÂCHE 1: Detect and remove duplicate products.

    Strategy:
    0. Pre-pass: remove null-price ghosts from section overlaps
    1. Find potential duplicates based on name similarity
    2. For each pair, verify with VLM if they are truly duplicates
    3. Remove the duplicate with fewer attributes or worse data quality
    """
    # Pre-pass: remove section-overlap ghosts (null-price entries)
    products = _remove_null_price_ghosts(products, debug=debug)

    potential_duplicates = _find_potential_duplicates(products)

    if not potential_duplicates:
        if debug:
            print("   Aucun doublon potentiel trouvé")
        return products

    if debug:
        print(f"   {len(potential_duplicates)} paire(s) de doublons potentiels trouvée(s)")

    # Track indices to remove
    indices_to_remove = set()

    for idx1, idx2 in potential_duplicates:
        if idx1 in indices_to_remove or idx2 in indices_to_remove:
            continue  # Already handled

        p1 = products[idx1]
        p2 = products[idx2]

        if debug:
            print(f"   🔍 Vérification: '{p1['name'][:40]}' vs '{p2['name'][:40]}'")

        # Verify with VLM if they are truly duplicates
        is_duplicate = _verify_duplicate_with_vlm(image, p1, p2, vlm, debug=debug)

        if is_duplicate:
            # Determine which one to remove based on attribute count and data quality
            attrs1 = _count_attributes(p1)
            attrs2 = _count_attributes(p2)

            # Prefer keeping the one with more attributes
            if attrs1 > attrs2:
                indices_to_remove.add(idx2)
                if debug:
                    print(f"      → Suppression de #{idx2+1} (moins d'attributs: {attrs2} vs {attrs1})")
            elif attrs2 > attrs1:
                indices_to_remove.add(idx1)
                if debug:
                    print(f"      → Suppression de #{idx1+1} (moins d'attributs: {attrs1} vs {attrs2})")
            else:
                # Same number of attributes - prefer the one with regular price
                if p1.get('regular_price') and not p2.get('regular_price'):
                    indices_to_remove.add(idx2)
                    if debug:
                        print(f"      → Suppression de #{idx2+1} (pas de prix régulier)")
                elif p2.get('regular_price') and not p1.get('regular_price'):
                    indices_to_remove.add(idx1)
                    if debug:
                        print(f"      → Suppression de #{idx1+1} (pas de prix régulier)")
                else:
                    # Remove the second one (arbitrary)
                    indices_to_remove.add(idx2)
                    if debug:
                        print(f"      → Suppression de #{idx2+1} (doublons identiques)")
        else:
            if debug:
                print(f"      → Pas un doublon (produits distincts)")

    # Remove duplicates
    if indices_to_remove:
        products = [p for i, p in enumerate(products) if i not in indices_to_remove]

    return products


def _verify_duplicate_with_vlm(image: Image.Image, p1: Dict, p2: Dict, vlm, debug: bool = False) -> bool:
    """
    Use VLM to verify if two products are truly duplicates.

    Returns True if they are duplicates, False if they are distinct products.
    """
    # Get section bounds for both products
    bounds1 = p1.get('_section_bounds', {})
    bounds2 = p2.get('_section_bounds', {})

    # Determine the area to look at
    top = min(bounds1.get('top', 0), bounds2.get('top', 0))
    bottom = max(bounds1.get('bottom', image.height), bounds2.get('bottom', image.height))

    # Crop the relevant section
    section_img = image.crop((0, top, image.width, bottom))
    img_base64 = _encode_image(section_img)

    prompt = f"""VÉRIFICATION DE DOUBLON

Tu vois une section d'une circulaire d'épicerie. Je dois vérifier si ces deux produits sont des DOUBLONS (même produit listé deux fois) ou des PRODUITS DISTINCTS.

PRODUIT A: {p1['name']}
- Prix en vente: ${p1.get('price', 0):.2f}
- Quantité: {p1.get('quantity', 'N/A')}
- Origine: {p1.get('origin', 'N/A')}

PRODUIT B: {p2['name']}
- Prix en vente: ${p2.get('price', 0):.2f}
- Quantité: {p2.get('quantity', 'N/A')}
- Origine: {p2.get('origin', 'N/A')}

🔍 QUESTION: Est-ce que ces deux produits sont:
1. Le MÊME produit listé deux fois (DOUBLON) ?
2. Deux produits DISTINCTS avec des caractéristiques différentes ?

⚠️ INDICES POUR DÉTERMINER:
- Si le prix est différent → probablement DISTINCTS
- Si la quantité est différente → probablement DISTINCTS
- Si un a une origine et l'autre non, mais le reste est identique → probablement DOUBLON
- Si les noms sont très similaires mais légèrement différents (ex: variétés) → probablement DISTINCTS

📝 RÉPONDS EN JSON:
{{
  "is_duplicate": true ou false,
  "reason": "explication courte"
}}"""

    try:
        response = vlm._call_llm(img_base64, prompt, max_tokens=500)

        # Parse response
        if isinstance(response, dict):
            return response.get('is_duplicate', False)
        elif isinstance(response, str):
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return data.get('is_duplicate', False)

    except Exception as e:
        if debug:
            print(f"      ⚠️  Erreur VLM: {e}")

    # Default: assume not duplicate to be safe
    return False


def _extract_missing_origins(image: Image.Image, products: List[Dict], vlm, debug: bool = False) -> List[Dict]:
    """
    TÂCHE 2: Re-extract origins for products that don't have one.

    Attempts extraction for:
    1. Fresh produce (fruits, vegetables, meat, fish) without an origin
    2. Non-fresh products without an origin, IF the page has a high density of origins
       (indicating this flyer page prints origin indicators like flags)
    """
    # Find fresh produce without origin
    missing_origins = []
    non_fresh_missing = []
    for idx, product in enumerate(products):
        if not product.get('origin'):
            if _is_fresh_produce(product['name']):
                missing_origins.append((idx, product))
            else:
                non_fresh_missing.append((idx, product))

    # If many products on this page already have origins, also re-check non-fresh products
    # (indicates this page's flyer prints origin flags/text for all product types)
    products_with_origin = [p for p in products if p.get('origin')]
    origin_ratio = len(products_with_origin) / max(len(products), 1)
    if origin_ratio >= 0.25 and non_fresh_missing:
        if debug:
            print(f"   📊 {len(products_with_origin)}/{len(products)} produits ont une origine ({origin_ratio:.0%})")
            print(f"      → Inclusion de {len(non_fresh_missing)} produit(s) non-frais pour re-extraction")
        missing_origins.extend(non_fresh_missing)

    if not missing_origins:
        if debug:
            print("   Aucun produit sans origine à re-extraire")
        return products

    print(f"   {len(missing_origins)} produit(s) sans origine détecté(s)")

    # Group by section for efficiency
    sections = defaultdict(list)
    for idx, product in missing_origins:
        bounds = product.get('_section_bounds', {})
        section_key = (bounds.get('top', 0), bounds.get('bottom', image.height))
        sections[section_key].append((idx, product))

    # Process each section
    for (top, bottom), section_products in sections.items():
        if debug:
            names = [p['name'][:25] for _, p in section_products]
            print(f"   📷 Section (y={top}-{bottom}): {names}")

        # Crop section and enhance for small text readability
        section_img = image.crop((0, top, image.width, bottom))
        section_img = _enhance_for_small_text(section_img)
        img_base64 = _encode_image(section_img)

        # Build prompt
        product_list = []
        idx_map = {}
        for local_idx, (global_idx, product) in enumerate(section_products):
            product_list.append(f"{local_idx + 1}. {product['name']}")
            idx_map[local_idx + 1] = global_idx

        product_list_str = "\n".join(product_list)

        prompt = f"""RE-EXTRACTION DES ORIGINES MANQUANTES

Tu vois une section d'une circulaire d'épicerie. Ces produits FRAIS n'ont pas d'origine extraite.
Regarde TRÈS ATTENTIVEMENT le PETIT TEXTE près de chaque produit pour trouver le pays d'origine.

📋 PRODUITS À VÉRIFIER ({len(section_products)} produits frais):

{product_list_str}

🔍 OÙ CHERCHER L'ORIGINE:
- En PETIT TEXTE sous le nom du produit
- Près du prix en vente
- Parfois en TRÈS PETIT (ex: "Prod. of USA", "Mexique", "Afrique du Sud")
- Cherche les abréviations: "USA", "MEX", "CAN", "CHN"

⚠️ C'EST LA DEUXIÈME TENTATIVE - SOIS TRÈS ATTENTIF:
- Zoom mentalement sur chaque produit
- Lis TOUT le petit texte autour du produit
- L'origine peut être facile à manquer si elle est en très petit

📝 CONVERTIS en français:
- "USA" / "US" → "États-Unis"
- "Mexico" / "MEX" → "Mexique"
- "South Africa" → "Afrique du Sud"
- "China" / "CHN" → "Chine"
- "Canada" / "CAN" → "Canada"

📝 FORMAT JSON:
{{
  "origins": [
    {{"product_index": 1, "origin": "Mexique"}},
    {{"product_index": 2, "origin": "N/A"}},
    ...
  ]
}}

Si tu ne vois VRAIMENT aucune origine après avoir bien cherché → "N/A"
Retourne {len(section_products)} entrées."""

        try:
            response = vlm._call_llm(img_base64, prompt, max_tokens=1000)
            origins_data = _parse_origins_response(response)

            # Update products with newly found origins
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

    # Second pass: try Anthropic for products still missing origins
    still_missing = [(idx, p) for idx, p in enumerate(products)
                     if _is_fresh_produce(p['name']) and not p.get('origin')]

    if still_missing:
        print(f"   🔄 2ème tentative avec Anthropic pour {len(still_missing)} produit(s)")
        try:
            alt_vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-6")
            alt_sections = defaultdict(list)
            for idx, product in still_missing:
                bounds = product.get('_section_bounds', {})
                section_key = (bounds.get('top', 0), bounds.get('bottom', image.height))
                alt_sections[section_key].append((idx, product))

            for (top, bottom), section_products in alt_sections.items():
                section_img = image.crop((0, top, image.width, bottom))
                section_img = _enhance_for_small_text(section_img)
                img_base64 = _encode_image(section_img, max_size_mb=4.5)

                product_list = []
                idx_map = {}
                for local_idx, (global_idx, product) in enumerate(section_products):
                    product_list.append(f"{local_idx + 1}. {product['name']}")
                    idx_map[local_idx + 1] = global_idx

                product_list_str = "\n".join(product_list)

                prompt = f"""RE-EXTRACTION DES ORIGINES - DEUXIÈME OPINION

Tu vois une section d'une circulaire d'épicerie québécoise. Ces produits FRAIS n'ont pas d'origine.
Regarde TRÈS ATTENTIVEMENT tout le petit texte autour de chaque produit.

📋 PRODUITS ({len(section_products)}):

{product_list_str}

🔍 CHERCHE:
- Petit texte sous le nom ou le prix: "Prod. of USA", "Product of Mexico", etc.
- Drapeaux ou indicateurs visuels de pays
- Abréviations: "USA" → "États-Unis", "MEX" → "Mexique", "CAN" → "Canada"

📝 FORMAT JSON:
{{
  "origins": [
    {{"product_index": 1, "origin": "Mexique"}},
    {{"product_index": 2, "origin": "N/A"}}
  ]
}}

Si aucune origine visible → "N/A"."""

                try:
                    response = alt_vlm._call_llm(img_base64, prompt, max_tokens=1000)
                    origins_data = _parse_origins_response(response)

                    for entry in origins_data:
                        local_idx = entry.get('product_index', 0)
                        global_idx = idx_map.get(local_idx)
                        if global_idx is not None:
                            origin = entry.get('origin', 'N/A')
                            if origin and origin.strip() and origin.upper() != 'N/A':
                                products[global_idx]['origin'] = origin.strip()
                                if debug:
                                    print(f"      ✅ [Anthropic] {products[global_idx]['name'][:30]}: {origin}")
                except Exception as e:
                    if debug:
                        print(f"      ⚠️  Erreur Anthropic: {e}")

        except Exception as e:
            print(f"   ⚠️  Anthropic non disponible: {e}")

    return products


def _extract_missing_regular_prices(image: Image.Image, products: List[Dict], vlm, debug: bool = False) -> List[Dict]:
    """
    TÂCHE 3: Re-extract regular prices for products that don't have one.

    Only attempts extraction if:
    1. Some products on the page DO have regular prices (indicates the flyer has them)
    2. Other products are missing regular prices
    """
    # Check if any products have regular prices
    products_with_regular = [p for p in products if p.get('regular_price')]
    products_without_regular = [(i, p) for i, p in enumerate(products) if not p.get('regular_price')]

    if not products_with_regular:
        if debug:
            print("   Cette page n'a pas de prix réguliers (aucun produit n'en a)")
        return products

    if not products_without_regular:
        if debug:
            print("   Tous les produits ont déjà un prix régulier")
        return products

    print(f"   {len(products_with_regular)}/{len(products)} produits ont un prix régulier")
    print(f"   Tentative de re-extraction pour {len(products_without_regular)} produit(s)")

    # Group by section for efficiency
    sections = defaultdict(list)
    for idx, product in products_without_regular:
        bounds = product.get('_section_bounds', {})
        section_key = (bounds.get('top', 0), bounds.get('bottom', image.height))
        sections[section_key].append((idx, product))

    # Process each section using targeted half-width crops for better resolution
    for (top, bottom), section_products in sections.items():
        if debug:
            names = [p['name'][:25] for _, p in section_products]
            print(f"   📷 Section (y={top}-{bottom}): {names}")

        # Crop section and split into left/right halves for higher resolution
        section_img = image.crop((0, top, image.width, bottom))
        w = section_img.width
        half_crops = [
            section_img.crop((0, 0, int(w * 0.55), section_img.height)),
            section_img.crop((int(w * 0.45), 0, w, section_img.height)),
        ]

        # Build prompt
        product_list = []
        idx_map = {}
        for local_idx, (global_idx, product) in enumerate(section_products):
            sale_price = product.get('price', 0)
            quantity = product.get('quantity', '')
            product_list.append(f"{local_idx + 1}. {product['name']} | Vente: ${sale_price:.2f} | {quantity}")
            idx_map[local_idx + 1] = global_idx

        product_list_str = "\n".join(product_list)

        prompt = f"""RE-EXTRACTION DES PRIX RÉGULIERS MANQUANTS

Tu vois UNE MOITIÉ d'une section d'une circulaire d'épicerie. D'autres produits sur cette page ONT des prix réguliers,
mais ces produits n'en ont pas eu d'extraits. Regarde TRÈS ATTENTIVEMENT pour les trouver.

📋 PRODUITS SANS PRIX RÉGULIER ({len(section_products)} produits):

{product_list_str}

🔍 OÙ CHERCHER LE PRIX RÉGULIER:
- Prix BARRÉ (ligne à travers)
- Prix en PETIT texte grisé
- Marqué "rég.", "reg.", "was", "était"
- PRÈS du prix en vente (au-dessus ou à côté)
- Peut être en TRÈS PETIT TEXTE

⚠️ C'EST LA DEUXIÈME TENTATIVE - SOIS TRÈS ATTENTIF:
- Le prix régulier est souvent difficile à voir car il est:
  - Barré (avec une ligne)
  - En petit texte
  - Grisé ou moins visible
- Zoom mentalement sur la zone autour de chaque prix en vente
- Le prix régulier DOIT être PLUS ÉLEVÉ que le prix en vente
- Si le produit n'est PAS VISIBLE dans cette moitié → null

📝 PRÉCISION DES CHIFFRES - Lis LENTEMENT:
- 79¢ vs 99¢ → regarde bien le premier chiffre (7 vs 9)
- $5.99 vs $9.99 → regarde bien le premier chiffre (5 vs 9)
- $2.49 vs $2.99 → regarde bien les derniers chiffres (49 vs 99)

📝 FORMAT JSON:
{{
  "regular_prices": [
    {{"product_index": 1, "regular_price": 5.99}},
    {{"product_index": 2, "regular_price": null}},
    ...
  ]
}}

⚠️ VALIDATION: regular_price DOIT être > sale_price
Si tu ne vois VRAIMENT aucun prix régulier après avoir bien cherché → null
Retourne {len(section_products)} entrées."""

        # Process both halves with enhanced images
        for half_img in half_crops:
            enhanced = _enhance_for_small_text(half_img)
            img_base64 = _encode_image(enhanced)

            try:
                response = vlm._call_llm(img_base64, prompt, max_tokens=1000)
                prices_data = _parse_regular_prices_response(response)

                for entry in prices_data:
                    local_idx = entry.get('product_index', 0)
                    global_idx = idx_map.get(local_idx)
                    if global_idx is not None and not products[global_idx].get('regular_price'):
                        regular_price = entry.get('regular_price')
                        if regular_price is not None and regular_price > 0:
                            sale_price = products[global_idx].get('price', 0)
                            if regular_price > sale_price:
                                products[global_idx]['regular_price'] = float(regular_price)
                                if debug:
                                    print(f"      ✅ {products[global_idx]['name'][:30]}: ${regular_price:.2f}")

            except Exception as e:
                if debug:
                    print(f"      ⚠️  Erreur: {e}")

    return products


def _verify_regular_prices_ensemble(image: Image.Image, products: List[Dict], debug: bool = False) -> List[Dict]:
    """
    TÂCHE 4: Cross-verify all extracted regular prices using blind Anthropic extraction.
    Sends section images with ONLY product names and sale prices (no extracted regular prices)
    to avoid anchoring bias. Uses page-median-discount proximity for disagreement resolution.
    """
    import statistics

    # Only verify if products have regular prices
    products_with_reg = [(idx, p) for idx, p in enumerate(products) if p.get('regular_price')]
    if not products_with_reg:
        print("   Aucun prix régulier à vérifier")
        return products

    print(f"   Vérification de {len(products_with_reg)} prix régulier(s) avec Anthropic (extraction indépendante)")

    try:
        verification_vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-6")
    except Exception as e:
        print(f"   ⚠️  Anthropic non disponible: {e}")
        return products

    # Group by section
    sections = defaultdict(list)
    for idx, product in products_with_reg:
        bounds = product.get('_section_bounds', {})
        section_key = (bounds.get('top', 0), bounds.get('bottom', image.height))
        sections[section_key].append((idx, product))

    # Phase 1: Collect all Anthropic extractions (blind - no anchoring)
    all_comparisons = []  # list of (global_idx, openai_price, anthropic_price, sale_price)

    for (top, bottom), section_products in sections.items():
        section_img = image.crop((0, top, image.width, bottom))
        section_img = _enhance_for_small_text(section_img)
        # 4.5MB limit for Anthropic (5MB API limit, small margin for base64 overhead)
        img_base64 = _encode_image(section_img, max_size_mb=4.5)

        # Build BLIND prompt - only product names and sale prices, NO extracted regular prices
        product_list = []
        idx_map = {}
        for local_idx, (global_idx, product) in enumerate(section_products):
            sale_price = product.get('price', 0)
            product_list.append(
                f"{local_idx + 1}. {product['name']} — prix en vente: ${sale_price:.2f}"
            )
            idx_map[local_idx + 1] = global_idx

        product_list_str = "\n".join(product_list)

        prompt = f"""EXTRACTION INDÉPENDANTE DES PRIX RÉGULIERS

Tu vois une section d'une circulaire d'épicerie québécoise.
Pour CHAQUE produit ci-dessous, trouve le PRIX RÉGULIER (avant rabais).

Le prix régulier est souvent:
- Barré (avec une ligne à travers)
- En petit texte grisé
- Marqué "reg." ou "était"
- Situé PRÈS du prix en vente, souvent AU-DESSUS

📋 PRODUITS ({len(section_products)}):

{product_list_str}

⚠️ PRÉCISION DES CHIFFRES - Lis LENTEMENT chaque digit:
- 3 = deux demi-cercles empilés
- 4 = triangle ouvert avec ligne verticale
- 5 = plat en haut, arrondi en bas
- 7 = ligne horizontale en haut, diagonale
- 8 = deux cercles empilés (bonhomme de neige)
- 9 = cercle en haut, ligne verticale en bas

⚠️ PRODUITS MULTI-FORMATS (Dawn, Bounty, Tide, etc.):
- Si un produit montre PLUSIEURS tailles, il peut y avoir PLUSIEURS prix réguliers
- Cherche le prix régulier le PLUS ÉLEVÉ visible pour ce produit

📝 FORMAT JSON:
{{
  "verifications": [
    {{"product_index": 1, "regular_price": 5.99}},
    {{"product_index": 2, "regular_price": 7.99}},
    ...
  ]
}}

Retourne {len(section_products)} entrées. Si aucun prix régulier visible → null."""

        try:
            response = verification_vlm._call_llm(img_base64, prompt, max_tokens=1500)
            verifications = _parse_verification_response(response)

            for entry in verifications:
                local_idx = entry.get('product_index', 0)
                global_idx = idx_map.get(local_idx)
                if global_idx is None:
                    continue

                anthropic_price = entry.get('regular_price') or entry.get('corrected_regular_price')
                if anthropic_price is None or anthropic_price <= 0:
                    continue

                openai_price = products[global_idx].get('regular_price', 0)
                sale_price = products[global_idx].get('price', 0)

                # Skip if Anthropic price is not valid (below sale price)
                if anthropic_price <= sale_price:
                    continue

                all_comparisons.append((global_idx, openai_price, anthropic_price, sale_price))

        except Exception as e:
            if debug:
                print(f"      ⚠️  Erreur extraction Anthropic: {e}")

    # Phase 2: Classify agreements vs disagreements
    # Use $2.00 threshold to avoid correcting small digit confusions (8.99 vs 9.99)
    AGREEMENT_THRESHOLD = 2.00
    agreed_discounts = []
    disagreements = []

    for global_idx, openai_price, anthropic_price, sale_price in all_comparisons:
        if abs(openai_price - anthropic_price) < AGREEMENT_THRESHOLD:
            # Close enough - keep OpenAI value, record discount for median
            if openai_price > 0:
                discount = (1 - sale_price / openai_price) * 100
                agreed_discounts.append(discount)
        else:
            disagreements.append((global_idx, openai_price, anthropic_price, sale_price))
            print(f"      ⚡ Désaccord: {products[global_idx]['name'][:35]}: OpenAI=${openai_price:.2f} vs Anthropic=${anthropic_price:.2f}")

    median_discount = statistics.median(agreed_discounts) if agreed_discounts else 30.0
    print(f"      📊 Accords: {len(agreed_discounts)}, Désaccords: {len(disagreements)}, Rabais médian: {median_discount:.0f}%")

    # Phase 3: Resolve large disagreements only
    corrections = 0
    for global_idx, openai_price, anthropic_price, sale_price in disagreements:
        openai_discount = (1 - sale_price / openai_price) * 100 if openai_price > 0 else 0
        anthropic_discount = (1 - sale_price / anthropic_price) * 100 if anthropic_price > 0 else 0

        # Validity: discount must be between 5% and 70%
        openai_valid = 5 < openai_discount < 70
        anthropic_valid = 5 < anthropic_discount < 70

        if anthropic_valid and not openai_valid:
            # Only Anthropic is valid - apply correction
            products[global_idx]['regular_price'] = float(anthropic_price)
            corrections += 1
            print(f"      🔧 {products[global_idx]['name'][:35]}: ${openai_price:.2f} → ${anthropic_price:.2f} (OpenAI invalide: {openai_discount:.0f}%)")
        elif not anthropic_valid and openai_valid:
            pass  # Keep OpenAI
        elif anthropic_valid and openai_valid:
            # Both valid - use median proximity but only if Anthropic is clearly closer
            openai_dist = abs(openai_discount - median_discount)
            anthropic_dist = abs(anthropic_discount - median_discount)

            # For multi-variant products (range quantities), require stronger evidence
            # since the VLM may read different variant prices
            import re
            quantity = products[global_idx].get('quantity', '')
            is_multi_variant = bool(re.search(
                r'\d[\d.,]*\s*[-/]\s*\d[\d.,]*\s*(ml|l|g|kg|un)',
                quantity, re.IGNORECASE
            ))
            margin = 20 if is_multi_variant else 10

            # Only correct if Anthropic is significantly closer to median
            if anthropic_dist < openai_dist and (openai_dist - anthropic_dist) > margin:
                products[global_idx]['regular_price'] = float(anthropic_price)
                corrections += 1
                print(f"      🔧 {products[global_idx]['name'][:35]}: ${openai_price:.2f} → ${anthropic_price:.2f} (médian: {median_discount:.0f}%, O:{openai_discount:.0f}% A:{anthropic_discount:.0f}%)")

    print(f"   {corrections} correction(s) appliquée(s) (médian rabais: {median_discount:.0f}%)")

    return products


def _extract_badges(image: Image.Image, products: List[Dict], vlm, debug: bool = False) -> List[Dict]:
    """
    TÂCHE 6a: Extract badge/discount text for each product.

    Reads the discount badge near each product (e.g., "45% DE RABAIS", "ÉCONOMISEZ 3,00$").
    This enables badge math validation in Task 6b to fill/correct regular prices.

    One lightweight API call per section (4 sections = 4 calls).
    """
    # Group by section
    sections = defaultdict(list)
    for idx, product in enumerate(products):
        bounds = product.get('_section_bounds', {})
        section_key = (bounds.get('top', 0), bounds.get('bottom', image.height))
        sections[section_key].append((idx, product))

    total_badges = 0

    for (top, bottom), section_products in sections.items():
        section_img = image.crop((0, top, image.width, bottom))
        img_base64 = _encode_image(section_img)

        product_list = []
        idx_map = {}
        for local_idx, (global_idx, product) in enumerate(section_products):
            sale_price = product.get('price', 0)
            product_list.append(f"{local_idx + 1}. {product['name']} (vente: ${sale_price:.2f})")
            idx_map[local_idx + 1] = global_idx

        product_list_str = "\n".join(product_list)

        prompt = f"""EXTRACTION DES BADGES RABAIS - SECTION D'UNE CIRCULAIRE

Tu vois une section d'une circulaire d'épicerie québécoise.

🎯 MISSION: Pour CHAQUE produit, lis le texte EXACT du badge/bandeau de rabais.

📋 PRODUITS ({len(section_products)} produits):

{product_list_str}

🔍 TYPES DE BADGES À CHERCHER:
- Pourcentage: "45% DE RABAIS", "20% de rabais", "ÉCONOMISEZ 33%"
- Dollar: "ÉCONOMISEZ 3,00$", "2.00$ DE RABAIS"
- Maximum: "JUSQU'À 37% DE RABAIS", "JUSQU'À 6,50$ DE RABAIS"
- Achat multiple: "2 POUR 5$", "3 POUR 10$"
- Produit local: "produit D'ICI", "produit d'ici"

⚠️ IMPORTANT:
- Copie le texte EXACT tel qu'il apparaît sur le badge
- Si aucun badge visible → null
- Ne confonds pas le badge avec le prix

📝 FORMAT JSON:
{{
  "badges": [
    {{"product_index": 1, "badge_text": "45% DE RABAIS"}},
    {{"product_index": 2, "badge_text": null}},
    ...
  ]
}}

Retourne {len(section_products)} entrées."""

        try:
            response = vlm._call_llm(img_base64, prompt, max_tokens=1000)

            # Parse response
            if isinstance(response, dict):
                data = response
            elif isinstance(response, str):
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                data = json.loads(json_match.group()) if json_match else {}
            else:
                data = {}

            for entry in data.get('badges', []):
                local_idx = entry.get('product_index', 0)
                global_idx = idx_map.get(local_idx)
                if global_idx is not None:
                    badge = entry.get('badge_text')
                    if badge and badge != 'null' and str(badge).strip():
                        badge_str = str(badge).strip()
                        badge_up = badge_str.upper()
                        # Only keep actual discount badges (%, RABAIS, ÉCONOMISEZ)
                        # Skip non-discount badges (produit D'ICI, UN., LB, SANS PÉPINS, etc.)
                        is_discount = any(kw in badge_up for kw in ['%', 'RABAIS', 'ÉCONOMISEZ', 'ECONOMISEZ', 'POUR'])
                        if is_discount:
                            products[global_idx]['badge_text'] = badge_str
                            total_badges += 1
                            if debug:
                                print(f"   ✅ {products[global_idx]['name'][:35]}: [{badge_str}]")

        except Exception as e:
            if debug:
                print(f"   ⚠️  Erreur extraction badges: {e}")

    print(f"   {total_badges} badge(s) extraits")
    return products


def _validate_badge_math(products: List[Dict], debug: bool = False) -> List[Dict]:
    """
    TÂCHE 6: Cross-check badge text with sale_price and regular_price.

    For each product with a badge_text:
    - Parse badge type (percentage, dollar amount, "JUSQU'À")
    - Compute expected regular_price from badge + sale_price
    - Fill missing regular_price when badge math gives a clear answer
    - Correct digit confusion when badge math disagrees by >$0.50
    """
    filled = 0
    corrected = 0

    for product in products:
        badge = product.get('badge_text')
        sale_price = product.get('price')
        if not badge or not sale_price or sale_price <= 0:
            continue

        badge_upper = badge.upper().replace(',', '.').replace('\u00a0', ' ')
        expected_regular = None

        # Parse percentage badge: "45% DE RABAIS" or "ÉCONOMISEZ 45%"
        pct_match = re.search(r'(\d+(?:\.\d+)?)\s*%', badge_upper)
        if pct_match and 'JUSQU' not in badge_upper:
            pct = float(pct_match.group(1))
            if 5 <= pct <= 70:
                expected_regular = round(sale_price / (1 - pct / 100), 2)

        # Parse dollar badge: "ÉCONOMISEZ 3,00$" or "3.00$ DE RABAIS"
        if expected_regular is None:
            dollar_match = re.search(r'(?:ECONOMISEZ|ÉCONOMISEZ|RABAIS\s+DE)\s*(\d+(?:\.\d+)?)\s*\$', badge_upper)
            if not dollar_match:
                dollar_match = re.search(r'(\d+(?:\.\d+)?)\s*\$\s*DE\s*RABAIS', badge_upper)
            if dollar_match and 'JUSQU' not in badge_upper:
                discount_amt = float(dollar_match.group(1))
                if discount_amt > 0:
                    expected_regular = round(sale_price + discount_amt, 2)

        # "JUSQU'À" badges give the MAXIMUM discount — too imprecise for filling/correcting
        is_jusqua = 'JUSQU' in badge_upper

        if expected_regular is None or expected_regular <= sale_price:
            continue

        current_regular = product.get('regular_price')

        if current_regular is None and not is_jusqua:
            # Fill missing regular_price from badge math (only exact badges)
            product['regular_price'] = expected_regular
            filled += 1
            if debug:
                print(f"   ✅ Rempli: {product['name'][:35]}: badge={badge} → rég. ${expected_regular:.2f}")
        elif current_regular is not None and not is_jusqua and abs(current_regular - expected_regular) > 0.50:
            # Significant disagreement — could be digit confusion OR wrong sale price
            # Only correct if:
            # 1. Badge math gives a reasonable discount (10-65%)
            # 2. The expected and current regular prices are within 30% of each other
            #    (if they differ by >30%, the sale price might be wrong, not the regular price)
            badge_discount = (1 - sale_price / expected_regular) * 100
            pct_diff = abs(expected_regular - current_regular) / current_regular * 100
            if 10 <= badge_discount <= 65 and pct_diff <= 30:
                product['regular_price'] = expected_regular
                corrected += 1
                if debug:
                    print(f"   🔧 Corrigé: {product['name'][:35]}: ${current_regular:.2f} → ${expected_regular:.2f} (badge={badge})")
            elif debug:
                print(f"   ⚠️  Ignoré: {product['name'][:35]}: badge=${expected_regular:.2f} vs extracted=${current_regular:.2f} (diff {pct_diff:.0f}%, possible erreur de prix en vente)")

    print(f"   {filled} prix réguliers remplis, {corrected} corrigés via badge math")
    return products


def _filter_origin_false_positives(products: List[Dict], debug: bool = False) -> List[Dict]:
    """
    TÂCHE 7: Remove origins from products that are NOT fresh fruits or vegetables.

    GPT-5.2 tends to hallucinate origins for non-produce items (dairy, beverages,
    packaged goods, frozen, condiments, etc.). This deterministic filter strips
    origins from any product that doesn't match FRESH_FRUIT_VEG_KEYWORDS.
    """
    stripped = 0
    for product in products:
        if product.get('origin') and not _is_fresh_fruit_or_vegetable(product['name']):
            if debug:
                print(f"   ❌ Supprimé: {product['name'][:35]}: {product['origin']} (pas un fruit/légume frais)")
            product['origin'] = None
            stripped += 1

    print(f"   {stripped} origine(s) faux positif(s) supprimée(s)")
    return products


def _verify_quantities(image: Image.Image, products: List[Dict], vlm, debug: bool = False) -> List[Dict]:
    """
    TÂCHE 8: Re-extract quantities for products with 'unité' that are likely weight-sold.

    Fresh produce and meat sold in bulk typically have a weight (lb, kg),
    not 'unité'. This task re-checks these products with a focused prompt.
    """
    # Find products with 'unité' that are likely weight-sold
    WEIGHT_SOLD_KEYWORDS = [
        # Fresh produce typically sold by weight (NOT per bunch/unit)
        'pomme', 'orange', 'banane', 'raisin', 'poire', 'pêche', 'nectarine',
        'mangue', 'kiwi', 'citron', 'lime', 'limette', 'pamplemousse',
        'clémentine', 'mandarine', 'tomate', 'concombre',
        'poivron', 'oignon', 'carotte', 'céleri',
        'courgette', 'aubergine', 'brocoli', 'pomme de terre', 'patate',
        # Meats typically sold by weight
        'poulet', 'boeuf', 'porc', 'agneau', 'veau', 'dinde',
        'steak', 'filet', 'côtelette', 'haché', 'cuisse', 'poitrine',
        'saumon', 'truite', 'tilapia', 'crevette',
    ]
    # Products that are sold per unit/bunch despite being produce
    UNIT_SOLD_EXCEPTIONS = [
        'radis', 'chou frisé', 'avocat', 'cantaloup',
        'ananas', 'laitue', 'persil', 'menthe', 'coriandre', 'basilic',
    ]

    candidates = []
    for idx, product in enumerate(products):
        qty = (product.get('quantity') or '').lower().strip()
        if qty == 'unité' or qty == 'unite':
            name_lower = product['name'].lower()
            # Skip products that are typically sold per unit despite being produce
            is_exception = any(exc in name_lower for exc in UNIT_SOLD_EXCEPTIONS)
            if is_exception:
                continue
            for kw in WEIGHT_SOLD_KEYWORDS:
                if kw in name_lower:
                    candidates.append((idx, product))
                    break

    if not candidates:
        print("   Aucun produit à vérifier")
        return products

    print(f"   {len(candidates)} produit(s) avec 'unité' à vérifier")

    # Group by section
    sections = defaultdict(list)
    for idx, product in candidates:
        bounds = product.get('_section_bounds', {})
        section_key = (bounds.get('top', 0), bounds.get('bottom', image.height))
        sections[section_key].append((idx, product))

    for (top, bottom), section_products in sections.items():
        section_img = image.crop((0, top, image.width, bottom))
        section_img = _enhance_for_small_text(section_img)
        img_base64 = _encode_image(section_img)

        product_list = []
        idx_map = {}
        for local_idx, (global_idx, product) in enumerate(section_products):
            product_list.append(f"{local_idx + 1}. {product['name']} (prix: ${product.get('price', 0):.2f})")
            idx_map[local_idx + 1] = global_idx

        product_list_str = "\n".join(product_list)

        prompt = f"""VÉRIFICATION DES QUANTITÉS - PRODUITS VENDUS AU POIDS?

Tu vois une section d'une circulaire d'épicerie. Ces produits sont actuellement marqués comme vendus "à l'unité",
mais ils sont POTENTIELLEMENT vendus AU POIDS (par livre/kg).

📋 PRODUITS À VÉRIFIER ({len(section_products)} produits):

{product_list_str}

🔍 CHERCHE ATTENTIVEMENT:
- "/lb" ou "/kg" près du prix → vendu au poids
- "ch." ou "each" ou "unité" → vendu à l'unité
- Un poids comme "2lb", "3lb", "454g", "1kg" → c'est la quantité
- "sac de 3lb" → quantité = "3lb"
- Si le prix semble élevé pour 1 unité (ex: pomme à $4.99) → peut-être au poids

📝 FORMAT JSON:
{{
  "quantities": [
    {{"product_index": 1, "quantity": "1lb"}},
    {{"product_index": 2, "quantity": "unité"}},
    ...
  ]
}}

Retourne {len(section_products)} entrées."""

        try:
            response = vlm._call_llm(img_base64, prompt, max_tokens=1000)

            # Parse response
            if isinstance(response, dict):
                data = response
            elif isinstance(response, str):
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                data = json.loads(json_match.group()) if json_match else {}
            else:
                data = {}

            for entry in data.get('quantities', []):
                local_idx = entry.get('product_index', 0)
                global_idx = idx_map.get(local_idx)
                if global_idx is not None:
                    new_qty = entry.get('quantity', '')
                    if new_qty and new_qty.strip() and new_qty.strip().lower() != 'unité':
                        old_qty = products[global_idx].get('quantity', 'unité')
                        products[global_idx]['quantity'] = new_qty.strip()
                        if debug:
                            print(f"      🔧 {products[global_idx]['name'][:30]}: {old_qty} → {new_qty}")

        except Exception as e:
            if debug:
                print(f"      ⚠️  Erreur: {e}")

    return products


def _sanity_check_discounts(products: List[Dict], debug: bool = False) -> List[Dict]:
    """
    TÂCHE 5: Universal discount sanity check.

    Applied to ALL products with regular_price. Two phases:
    A) lb/kg unit mismatch detection — quantity says "lb" but regular price is /kg (ratio ~2.2x)
    B) 10x digit-shift detection — regular price has an extra digit (e.g., $19.99 instead of $1.99)
    """
    MAX_DISCOUNT_PCT = 75
    MAX_PRICE_RATIO = 5.0
    KG_PER_LB = 2.20462
    LBKG_RATIO_LOW = 1.8
    LBKG_RATIO_HIGH = 3.5

    lbkg_corrections = 0
    digit_corrections = 0
    removals = 0

    for product in products:
        regular_price = product.get('regular_price')
        sale_price = product.get('price', 0)

        if regular_price is None or regular_price <= 0 or sale_price <= 0:
            continue

        discount = (1 - sale_price / regular_price) * 100
        ratio = regular_price / sale_price
        quantity = (product.get('quantity') or '').lower()

        # Phase A: lb/kg unit mismatch detection
        # If quantity mentions "lb", sale price is >= $5, and ratio is ~2.2x,
        # the regular price is likely /kg. Small prices (< $5) are excluded
        # because high ratios are natural for cheap items (e.g., cabbage, garlic).
        if 'lb' in quantity and sale_price >= 5.0 and LBKG_RATIO_LOW < ratio < LBKG_RATIO_HIGH:
            corrected = round(regular_price / KG_PER_LB, 2)
            if corrected > sale_price:
                corrected_discount = (1 - sale_price / corrected) * 100
                if 5 < corrected_discount <= 60:
                    product['regular_price'] = corrected
                    lbkg_corrections += 1
                    if debug:
                        print(f"      🔧 lb/kg corrigé: {product['name'][:35]}: ${regular_price:.2f}/kg → ${corrected:.2f}/lb ({discount:.0f}% → {corrected_discount:.0f}%)")
                    continue  # Fixed — skip to next product

        # Phase B: 10x digit-shift detection (existing logic)
        if discount > MAX_DISCOUNT_PCT or ratio > MAX_PRICE_RATIO:
            corrected = round(regular_price / 10, 2)
            if corrected > sale_price:
                corrected_discount = (1 - sale_price / corrected) * 100
                if 5 < corrected_discount <= MAX_DISCOUNT_PCT:
                    product['regular_price'] = corrected
                    digit_corrections += 1
                    if debug:
                        print(f"      🔧 10x corrigé: {product['name'][:35]}: ${regular_price:.2f} → ${corrected:.2f} ({discount:.0f}% → {corrected_discount:.0f}%)")
                else:
                    product['regular_price'] = None
                    removals += 1
                    if debug:
                        print(f"      ❌ Supprimé: {product['name'][:35]}: ${regular_price:.2f} (rabais {discount:.0f}%, non corrigeable)")
            else:
                product['regular_price'] = None
                removals += 1
                if debug:
                    print(f"      ❌ Supprimé: {product['name'][:35]}: ${regular_price:.2f} (rabais {discount:.0f}%, non corrigeable)")

    print(f"   {lbkg_corrections} correction(s) lb/kg, {digit_corrections} correction(s) 10x, {removals} prix supprimé(s)")
    return products


def _parse_verification_response(response) -> List[Dict]:
    """Parse VLM response for verification data."""
    import re as _re
    try:
        if isinstance(response, dict):
            data = response
        elif isinstance(response, str):
            json_match = _re.search(r'\{.*\}', response, _re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
            else:
                return []
        else:
            return []

        return data.get('verifications', [])
    except Exception:
        return []


def _encode_image(image: Image.Image, max_size_mb: float = 19.0) -> str:
    """
    Encode image to base64, preserving full resolution when possible.

    Strategy:
      1. Try full-resolution JPEG q=92 — keeps 500 DPI when image already fits
      2. Progressive quality reduction (q=85, 80, 75) at full resolution
      3. Progressive scale + quality reduction
      4. Guaranteed fit: shrink in a loop until under max_bytes
    """
    max_bytes = int(max_size_mb * 1024 * 1024)

    # Pass 1: try full resolution at decreasing quality
    for quality in (92, 85, 80, 75):
        buffered = BytesIO()
        image.save(buffered, format="JPEG", quality=quality)
        if buffered.tell() <= max_bytes:
            return base64.b64encode(buffered.getvalue()).decode('utf-8')

    # Pass 2: scale down progressively, retry quality
    for img_scale in (0.85, 0.75, 0.65, 0.55, 0.45):
        new_size = (max(1, int(image.width * img_scale)), max(1, int(image.height * img_scale)))
        scaled = image.resize(new_size, Image.Resampling.LANCZOS)
        for quality in (85, 75, 65):
            buffered = BytesIO()
            scaled.save(buffered, format="JPEG", quality=quality)
            if buffered.tell() <= max_bytes:
                return base64.b64encode(buffered.getvalue()).decode('utf-8')

    # Pass 3: guaranteed-fit fallback — keep shrinking until it fits
    img_scale = 0.40
    while img_scale >= 0.10:
        new_size = (max(1, int(image.width * img_scale)), max(1, int(image.height * img_scale)))
        scaled = image.resize(new_size, Image.Resampling.LANCZOS)
        buffered = BytesIO()
        scaled.save(buffered, format="JPEG", quality=55)
        if buffered.tell() <= max_bytes:
            return base64.b64encode(buffered.getvalue()).decode('utf-8')
        img_scale -= 0.05

    # Absolute last resort (image will be tiny but request will succeed)
    buffered = BytesIO()
    tiny = image.resize((max(1, image.width // 12), max(1, image.height // 12)), Image.Resampling.LANCZOS)
    tiny.save(buffered, format="JPEG", quality=50)
    return base64.b64encode(buffered.getvalue()).decode('utf-8')


def _parse_origins_response(response) -> List[Dict]:
    """Parse VLM response to extract origins."""
    try:
        if isinstance(response, dict):
            data = response
        elif isinstance(response, str):
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
            else:
                return []
        else:
            return []

        if 'origins' in data and isinstance(data['origins'], list):
            origins = []
            for entry in data['origins']:
                if isinstance(entry, dict) and 'product_index' in entry and 'origin' in entry:
                    origins.append({
                        'product_index': int(entry['product_index']),
                        'origin': entry['origin']
                    })
            return origins

    except Exception:
        pass

    return []


def _parse_regular_prices_response(response) -> List[Dict]:
    """Parse VLM response to extract regular prices."""
    try:
        if isinstance(response, dict):
            data = response
        elif isinstance(response, str):
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
            else:
                return []
        else:
            return []

        if 'regular_prices' in data and isinstance(data['regular_prices'], list):
            prices = []
            for entry in data['regular_prices']:
                if isinstance(entry, dict) and 'product_index' in entry:
                    regular_price = entry.get('regular_price')
                    if regular_price is None or regular_price == 'null':
                        regular_price = None
                    else:
                        regular_price = float(regular_price)

                    prices.append({
                        'product_index': int(entry['product_index']),
                        'regular_price': regular_price
                    })
            return prices

    except Exception:
        pass

    return []


if __name__ == "__main__":
    # Test standalone
    from pdf2image import convert_from_path
    from dotenv import load_dotenv

    load_dotenv()
    Image.MAX_IMAGE_PIXELS = None

    pdf_path = Path("data/flyers/adonis_20260205.pdf")
    images = convert_from_path(pdf_path, dpi=300, fmt='jpeg')
    page3 = images[2]  # Page 3 (0-indexed)

    # Load existing JSON
    json_path = Path("data/output/adonis_20260205_page3.json")
    data = json.loads(json_path.read_text())

    result = validate_extraction(page3, data, debug=True)

    # Save
    output_path = Path("data/output/adonis_20260205_page3_validated.json")
    output_path.write_text(json.dumps({"products": result['products']}, indent=2, ensure_ascii=False))
    print(f"✅ Sauvegardé: {output_path}")
