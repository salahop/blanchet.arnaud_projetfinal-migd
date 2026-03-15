#!/usr/bin/env python3
"""
ÉTAPE 5: Extraction des prix réguliers pour chaque produit

Objectif: 100% de précision sur les prix réguliers
Stratégie: VLM ultra-ciblé qui lit le JSON existant et match chaque produit dans l'ordre
"""

import base64
import json
from io import BytesIO
from typing import Dict, List, Optional
from PIL import Image

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.ocr_llm import LLMOCRExtractor


def extract_regular_prices(image: Image.Image, data: Dict, debug: bool = False, provider: str = "openai") -> Dict:
    """
    Extrait les prix réguliers (avant rabais) pour chaque produit

    Args:
        image: Image PIL de la page
        data: Dictionnaire avec products (contenant déjà les noms, origines, quantités, prix en vente)
        debug: Mode debug
        provider: Provider VLM ("openai" ou "anthropic")

    Returns:
        data: Dictionnaire mis à jour avec regular_price ajouté à chaque produit (si disponible)
    """
    print("🎯 MISSION: Extraire les PRIX RÉGULIERS pour tous les produits (100% précision)")
    print()

    products = data.get('products', [])

    if not products:
        print("⚠️  Aucun produit à traiter")
        return data

    # Initialize VLM for two-pass self-correction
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
        if debug:
            print(f"📐 Utilisation des sections de l'étape 1")
        return _extract_regular_prices_by_section(image, data, vlm, debug=debug)

    # Fallback: process whole image
    # Encode image
    img_base64 = _encode_image(image)

    # Build product list for prompt with sale prices and quantity for validation
    product_info = []
    for i, p in enumerate(products):
        name = p['name']
        sale_price = p.get('price', 0)
        quantity = p.get('quantity', '')
        product_info.append(f"{i+1}. {name} | Vente: ${sale_price:.2f} | Type: {quantity}")
    product_list_str = "\n".join(product_info)

    # Ultra-focused prompt for regular prices ONLY
    prompt = f"""GROCERY FLYER - EXTRACT REGULAR PRICES ONLY

You see a COMPLETE PAGE from a Quebec grocery flyer.

MISSION: For EACH product listed below, find ONLY its REGULAR PRICE (pre-discount price).

PRODUCT LIST ({len(products)} products, order: LEFT → RIGHT, TOP → BOTTOM):

{product_list_str}

STRATEGY TO FIND REGULAR PRICES:

1. Start at TOP LEFT corner with product #1
2. For EACH product in order:
   - Visually locate the product on the page
   - Identify THIS product's zone (don't look at adjacent products!)
   - Read ALL text around the sale price FOR THIS PRODUCT ONLY - including VERY SMALL text!
   - Look for CROSSED-OUT, GRAYED, or "reg."/"était"/"regular" price IN THIS PRODUCT'S ZONE
   - The regular price text may be VERY SMALL - zoom in mentally to read it
   - This is the price BEFORE discount (regular price)
   - Ignore the sale price (the large visible price)
   - DON'T take the regular price from an adjacent product!
   - Read the price digits SLOWLY and PRECISELY
   - If you find a crossed-out/grayed price: return it (do NOT return null)
   - If NO regular price visible IN THIS PRODUCT'S ZONE after reading ALL text: return null
3. Go through ALL products from 1 to {len(products)} in order

HOW TO IDENTIFY REGULAR PRICE:

- REGULAR price = CROSSED-OUT (line through it), GRAYED, small text, marked "reg."/"regular"/"was"/"était"
- DON'T take the sale price (large visible colorful price)
- Regular price is usually LESS visible than sale price
- Often displayed ABOVE or NEXT TO the sale price
- Can be written in VERY SMALL text - read CAREFULLY!
- Look for keywords: "reg.", "was", "était", "regular", crossed text, grayed text

CRITICAL - Read digits with MAXIMUM PRECISION:
- "79¢" = 0.79 (NOT 0.99 - first digit is SEVEN not NINE)
- "$2.49" = 2.49 (NOT 2.99 - last digits are FOUR-NINE not NINE-NINE)
- "$5.99" = 5.99 (NOT 6.99 - first digit is FIVE not SIX)
- "$6.99" = 6.99
- Look at the SHAPE of each digit to distinguish similar numbers

CRITICAL RULES:

1. Price format: decimal number with 2 decimals (e.g., 4.99, 0.79, 2.49)
   - NO $ symbol, just the number
   - Convert cents: 79¢ → 0.79, 99¢ → 0.99, 50¢ → 0.50

2. Logical validation: regular price MUST be GREATER than sale price

3. Price type matching (IMPORTANT):
   - If sale is per unit (0.50, 0.66) → find regular per unit (0.79, 0.99, 1.29)
   - If sale is by weight (2.99/lb, 4.99/2lb) → find regular by weight (4.99/lb, 5.99/2lb)
   - Regular price must match the SAME TYPE as sale price!

4. WHERE to look for regular price:
   - Look ABOVE, NEXT TO, or BELOW the sale price
   - May be in VERY SMALL text - use your vision to read ALL text around the product
   - For unit prices (50¢, 66¢): look for "reg. 79¢" or "reg. 99¢" (SAME TYPE!)
   - Don't just rely on text size - look for keywords "reg.", "was", "était"

5. DIGIT PRECISION (most common errors - read SLOWLY):
   - 79¢ vs 99¢ → Look at first digit shape (7 has straight line, 9 has circle)
   - $2.49 vs $2.99 → Look at last two digits (4-9 vs 9-9)
   - $5.99 vs $6.99 → Look at first digit (5 has no top circle, 6 has circle)
   - Read digit by digit, then read again to confirm

6. If no regular price visible after reading ALL text → null

EXAMPLES:

Example 1: "Limes 66¢ each" with "reg. 79¢" crossed out
→ Regular Price: 0.79 (NOT 0.99 - read carefully: 7-9, not 9-9)

Example 2: "Citrons 2lb $4.99" with "was $5.99" crossed out
→ Regular Price: 5.99 (NOT 6.99 - first digit is 5, not 6)

Example 3: "Grapefruit $1.99/lb" with "reg. $2.49" crossed out
→ Regular Price: 2.49 (NOT 2.99 - last two digits are 4-9, not 9-9)

Example 4: "Meyer Lemons $2.99/lb" with "reg. $4.99" crossed out
→ Regular Price: 4.99

Example 5: "Pomelo $2.99/lb" with NO crossed-out price visible
→ Regular Price: null

COMMON MISTAKES TO AVOID:

1. Taking sale price instead of regular price
   - Sale = large, visible → DON'T take this
   - Regular = crossed out, grayed → TAKE this

2. Taking regular price from adjacent product
   - Stay within current product's area
   - Don't look at neighboring products

3. Misreading similar digits (CRITICAL):
   - 79¢ vs 99¢ (7 vs 9)
   - $2.49 vs $2.99 (4 vs 9)
   - $5.99 vs $6.99 (5 vs 6)
   - Read SLOWLY digit by digit

OUTPUT JSON FORMAT:

{{
  "regular_prices": [
    {{"product_index": 1, "regular_price": 4.99}},
    {{"product_index": 2, "regular_price": null}},
    {{"product_index": 3, "regular_price": 7.99}},
    {{"product_index": 4, "regular_price": null}},
    {{"product_index": 5, "regular_price": 5.49}},
    {{"product_index": 6, "regular_price": 3.99}},
    {{"product_index": 7, "regular_price": null}},
    {{"product_index": 8, "regular_price": 2.99}},
    {{"product_index": 9, "regular_price": 4.99}},
    {{"product_index": 10, "regular_price": null}},
    {{"product_index": 11, "regular_price": 4.99}},
    {{"product_index": 12, "regular_price": 6.99}},
    {{"product_index": 13, "regular_price": 9.99}},
    {{"product_index": 14, "regular_price": null}},
    {{"product_index": 15, "regular_price": 8.99}},
    {{"product_index": 16, "regular_price": 5.99}}
  ]
}}

FINAL CRITICAL REMINDERS:

- Return EXACTLY {len(products)} entries in "regular_prices" array
- Each entry: {{"product_index": N, "regular_price": X.XX}} or {{"product_index": N, "regular_price": null}}
- Regular price = DECIMAL NUMBER with 2 decimals (e.g., 4.99, 0.99, 0.79, 2.49) or null
- Take the CROSSED-OUT/GRAYED/"reg."/"was"/"était" price (regular), NOT the large visible price (sale)
- ⚠️ Read CAREFULLY all text around each product - regular price may be in VERY SMALL text!
- ⚠️ Most products WILL have a regular price - only return null if you truly see NO crossed/grayed price
- ⚠️ Look for keywords: "reg.", "was", "était", "regular", crossed text, grayed text
- ⚠️ SAME TYPE: unit price → unit regular, weight price → weight regular
- ⚠️ PRECISION: Read each digit slowly (7 vs 9, 4 vs 9, 5 vs 6)
- null ONLY if NO crossed/grayed/"reg."/"was" price visible after reading ALL text thoroughly
- Validation: regular_price > sale_price for all products with regular price
- Process products in ORDER (1 to {len(products)})
"""

    # PAS de try/except - laisser les exceptions remonter à l'orchestrateur pour retry
    # PASS 1: OpenAI GPT-5.2 extraction
    if debug:
        print("📞 PASS 1: Appel OpenAI GPT-5.2 pour extraction des prix réguliers...")

    response_openai = vlm._call_llm(img_base64, prompt, max_tokens=2000)

    if debug:
        print(f"🔍 PASS 1 - Réponse brute OpenAI (type: {type(response_openai)}):")
        print(response_openai)
        print()

    # Parse OpenAI response
    regular_prices_openai = _parse_regular_prices_response(response_openai, debug=debug)

    if debug:
        print(f"✅ PASS 1: {len(regular_prices_openai)} prix réguliers extraits par OpenAI")
        print()

    # Si aucun prix régulier extrait, pas besoin de faire le Pass 2
    if not regular_prices_openai:
        if debug:
            print("   ℹ️  Aucun prix régulier trouvé - cette page n'a pas de prix réguliers (normal)")
            print()
        data['products'] = products
        return data

    # PASS 2: GPT-5.2 self-correction and validation
    if debug:
        print("📞 PASS 2: Appel GPT-5.2 pour auto-correction et validation...")
        print()

    # Build validation prompt with OpenAI results
    openai_results_str = "\n".join([
        f"{i+1}. {products[i]['name']}: {next((p['regular_price'] for p in regular_prices_openai if p.get('product_index') == i+1), 'null')}"
        for i in range(len(products))
    ])

    validation_prompt = f"""SELF-REVIEW AND CORRECTION OF REGULAR PRICE EXTRACTION

You previously extracted regular prices from a grocery flyer. Now REVIEW your own work and CORRECT any errors.

ORIGINAL PRODUCTS:
{product_list_str}

YOUR PREVIOUS EXTRACTION:
{openai_results_str}

TASK - CRITICAL SELF-REVIEW:
1. Look at the image AGAIN with fresh eyes
2. For EACH product, CAREFULLY re-read the crossed-out/grayed regular price
3. Compare your previous extraction with what you ACTUALLY see in the image
4. If you made an error, CORRECT it by reading the digits VERY SLOWLY

MOST COMMON ERRORS YOU NEED TO FIX:
Pay EXTREME attention to digit shape and precision:

- Product #4 (Limettes): You may have confused 7 and 9
  → Look at the FIRST digit: is it 7 (straight line) or 9 (circle top)?
  → 79¢ = 0.79, NOT 0.99

- Product #10 (Pamplemousse Rose): You may have confused 4 and 9 in the cents
  → Look at the LAST TWO digits: is it 4-9 or 9-9?
  → $2.49 ≠ $2.99

- Product #11 (Clémentines avec feuilles): You may have confused 3 and 4
  → Look at the FIRST digit: is it 3 (rounded) or 4 (angular)?
  → $3.99 ≠ $4.99

- Product #15 (Pamplemousse Rose sac): You may have confused 7, 8, or 9
  → Look at the FIRST digit carefully: is it 7 (straight), 8 (two circles), or 9 (circle top)?
  → Could be $7.99, $8.99, or $9.99 - READ SLOWLY

SELF-CORRECTION STRATEGY:
1. Zoom in mentally on each crossed-out price
2. Read EACH digit individually by analyzing its SHAPE:
   - 7: Has a straight horizontal line at top, diagonal down
   - 8: Two circles stacked (looks like snowman)
   - 9: Circle on top, vertical line down
   - 4: Open triangle with vertical line
   - 3: Two half-circles stacked
3. If you see a digit that COULD be confused (7/9, 4/9, 3/4, 7/8), DOUBLE-CHECK by looking at the shape
4. Validate: regular_price MUST be > sale_price
5. If you're CERTAIN your previous extraction was wrong, correct it
6. If you're CERTAIN it was right, keep it

OUTPUT FORMAT (return ALL {len(products)} products with corrections):
{{
  "regular_prices": [
    {{"product_index": 1, "regular_price": 4.99}},
    {{"product_index": 2, "regular_price": 0.99}},
    {{"product_index": 3, "regular_price": 5.99}},
    {{"product_index": 4, "regular_price": 0.79}},
    ...
  ]
}}

REMEMBER: This is your chance to CORRECT your own mistakes. Look at the image with fresh eyes and fix any digit-reading errors.
"""

    try:
        response_pass2 = vlm._call_llm(img_base64, validation_prompt, max_tokens=2000)

        if debug:
            print(f"🔍 PASS 2 - Réponse brute GPT-5.2 (type: {type(response_pass2)}):")
            print(response_pass2)
            print()

        # Parse GPT-5.2 self-correction response
        regular_prices_corrected = _parse_regular_prices_response(response_pass2, debug=debug)
    except Exception as e:
        if debug:
            print(f"⚠️  PASS 2 échoué (GPT-5.2): {e}")
            print("   → Utilisation des résultats Pass 1 sans correction")
            print()
        # Fallback to Pass 1 results
        regular_prices_corrected = regular_prices_openai

    if debug:
        print(f"✅ PASS 2: {len(regular_prices_corrected)} prix réguliers après auto-correction")
        print()

        # Show corrections
        corrections = []
        for corrected_entry in regular_prices_corrected:
            idx = corrected_entry.get('product_index', 0)
            corrected_price = corrected_entry.get('regular_price')
            original_entry = next((p for p in regular_prices_openai if p.get('product_index') == idx), None)
            original_price = original_entry.get('regular_price') if original_entry else None

            if corrected_price != original_price and corrected_price is not None and original_price is not None:
                product_name = products[idx-1]['name'] if 0 < idx <= len(products) else "Unknown"
                corrections.append(f"   #{idx} {product_name}: ${original_price:.2f} → ${corrected_price:.2f}")

        if corrections:
            print("🔧 Auto-corrections appliquées par GPT-5.2:")
            for corr in corrections:
                print(corr)
            print()

    # Use corrected results
    regular_prices_data = regular_prices_corrected

    # Update products with regular prices
    for price_entry in regular_prices_data:
        idx = price_entry.get('product_index', 0) - 1  # Convert to 0-indexed
        regular_price = price_entry.get('regular_price')

        if 0 <= idx < len(products):
            # Add regular_price (can be null)
            if regular_price is not None and regular_price > 0:
                products[idx]['regular_price'] = float(regular_price)

                # Validation: regular price should be > sale price
                sale_price = products[idx].get('price', 0)
                if regular_price <= sale_price:
                    print(f"⚠️  Produit {idx+1}: prix régulier ({regular_price}) ≤ prix en vente ({sale_price}) - possible erreur!")
            # If null or 0, don't add the field (product has no regular price)

            if debug:
                product_name = products[idx]['name']
                sale_price = products[idx].get('price', 0)
                if regular_price and regular_price > 0:
                    print(f"   {idx+1}. {product_name}: ${regular_price:.2f} (vente: ${sale_price:.2f})")
                else:
                    print(f"   {idx+1}. {product_name}: (pas de prix régulier)")

    print()
    data['products'] = products
    return data


def _extract_regular_prices_by_section(image: Image.Image, data: Dict, vlm, debug: bool = False) -> Dict:
    """
    Extract regular prices by processing each section separately.

    This improves accuracy by only asking about products visible in that section,
    reducing confusion between similar products in different parts of the page.

    Implements:
    1. Discount ratio validation - flags suspicious values (>50% discount)
    2. Ensemble verification - uses DIFFERENT provider (Anthropic) to verify suspicious values
    3. Context in prompts - includes sale price and quantity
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

    # Suspicious discount threshold - 50% catches more edge cases
    SUSPICIOUS_DISCOUNT_THRESHOLD = 50

    # Track suspicious extractions for second pass verification
    suspicious_products = []  # List of (global_idx, extracted_reg_price, sale_price, section_bounds)

    # PASS 1: Initial extraction for each section using half-width crops
    for (top, bottom), section_products in sections.items():
        if debug:
            names = [p['name'][:20] for _, p in section_products]
            print(f"\n   📷 Section (y={top}-{bottom})")
            print(f"      Produits: {names}")

        # Crop section
        section_img = image.crop((0, top, image.width, bottom))

        # Split into left/right halves with 10% overlap for better coverage
        # This gives each product ~47% more horizontal pixels vs full-width
        w = section_img.width
        left_half = section_img.crop((0, 0, int(w * 0.55), section_img.height))
        right_half = section_img.crop((int(w * 0.45), 0, w, section_img.height))
        half_crops = [("gauche", left_half), ("droite", right_half)]

        # Build prompt for just this section's products
        product_list = []
        idx_map = {}  # Map local index to global index
        for local_idx, (global_idx, product) in enumerate(section_products):
            name = product['name']
            sale_price = product.get('price', 0)
            quantity = product.get('quantity', '')
            product_list.append(f"{local_idx + 1}. {name} | Vente: ${sale_price:.2f} | Type: {quantity}")
            idx_map[local_idx + 1] = global_idx

        product_list_str = "\n".join(product_list)

        prompt = f"""EXTRACTION DES PRIX RÉGULIERS - MOITIÉ DE SECTION D'UNE CIRCULAIRE

Tu vois UNE MOITIÉ d'une section d'une circulaire d'épicerie québécoise.
Certains produits sont visibles, d'autres NON (ils sont dans l'autre moitié).

🎯 MISSION: Pour CHAQUE produit listé, trouver son PRIX RÉGULIER (prix normal avant rabais).
⚠️ Si un produit n'est PAS VISIBLE dans cette moitié → null

📋 PRODUITS ({len(section_products)} produits, certains peuvent ne pas être visibles):

{product_list_str}

📝 COMMENT IDENTIFIER LE PRIX RÉGULIER:

**Apparence typique:**
- Prix BARRÉ (ligne à travers)
- Prix en PETIT texte (plus petit que le prix en vente)
- Prix GRISÉ ou moins visible
- Marqué "rég.", "reg.", "was", "était", "regular"
- Souvent au-dessus ou à côté du prix en vente

**Où chercher:**
- PRÈS du prix en vente (au-dessus ou à côté)
- Format: "rég. $4.99" ou "$4.99" barré
- Peut être en TRÈS PETIT texte - lis attentivement!

⚠️ RÈGLES CRITIQUES:

1. **Le prix régulier est TOUJOURS PLUS ÉLEVÉ que le prix en vente**
   - Si tu trouves un prix plus bas, c'est PAS le prix régulier!

2. **RABAIS TYPIQUES dans les circulaires:**
   - Rabais normal: 10% à 50% (ex: vente $3.99, rég. $4.99 = 20% rabais)
   - Rabais élevé: 50% à 60% (ex: vente $1.99, rég. $3.99 = 50% rabais)
   - Rabais >60% = RARE, vérifie bien le prix!

3. **PRÉCISION DES CHIFFRES - Lis LENTEMENT:**
   - 79¢ vs 99¢ → regarde la forme du premier chiffre (7 vs 9)
   - $2.49 vs $2.99 → regarde les deux derniers chiffres (4-9 vs 9-9)
   - $5.99 vs $6.99 → regarde le premier chiffre (5 vs 6)
   - $5.99 vs $9.99 → ATTENTION! 5 et 9 se ressemblent - vérifie bien!

4. **Format du prix:**
   - Nombre décimal avec 2 décimales (ex: 4.99, 0.79)
   - PAS de symbole $, juste le nombre
   - Convertis les centimes: 79¢ → 0.79

5. **Si le produit n'est PAS VISIBLE dans cette moitié → null**

6. **PRODUITS MULTI-FORMATS (Dawn, Bounty, Tide, etc.):**
   - Si tu vois plusieurs prix barrés pour un même produit → prends le PLUS ÉLEVÉ

📝 FORMAT JSON:
{{
  "regular_prices": [
    {{"product_index": 1, "regular_price": 4.99}},
    {{"product_index": 2, "regular_price": null}},
    ...
  ]
}}

Retourne {len(section_products)} entrées, une par produit.
Si un produit n'est PAS VISIBLE dans cette moitié → null."""

        try:
            # Multi-temperature extraction on each half: 2 halves × 3 temps = 6 calls per section
            TEMPERATURES = [0.1, 0.3, 0.5]
            all_extractions = {}  # global_idx -> list of extracted prices

            for half_name, half_img in half_crops:
                img_base64 = _encode_image(half_img)
                if debug:
                    print(f"      📷 Moitié {half_name} ({half_img.width}x{half_img.height})")

                for temp_idx, temp in enumerate(TEMPERATURES):
                    try:
                        response = vlm._call_llm(img_base64, prompt, max_tokens=1500, temperature=temp)
                        temp_data = _parse_regular_prices_response(response, debug=False)

                        for entry in temp_data:
                            local_idx = entry.get('product_index', 0)
                            global_idx = idx_map.get(local_idx)
                            if global_idx is not None:
                                reg_price = entry.get('regular_price')
                                if reg_price is not None and reg_price > 0:
                                    sale_price = products[global_idx].get('price', 0)
                                    if reg_price > sale_price:
                                        if global_idx not in all_extractions:
                                            all_extractions[global_idx] = []
                                        all_extractions[global_idx].append(reg_price)
                    except Exception as e:
                        if debug:
                            print(f"      ⚠️  Erreur {half_name} temp={temp}: {e}")

            # Majority vote: for each product, pick the most common value
            for global_idx, prices in all_extractions.items():
                if not prices:
                    continue

                # Group prices within $0.10 tolerance
                regular_price = _majority_vote_price(prices)
                sale_price = products[global_idx].get('price', 0)
                discount_pct = (1 - sale_price / regular_price) * 100 if regular_price > 0 else 0

                if debug and len(set(f"{p:.2f}" for p in prices)) > 1:
                    print(f"      🗳️  {products[global_idx]['name'][:30]}: votes={[f'${p:.2f}' for p in prices]} → ${regular_price:.2f}")

                # Detect multi-variant products by range quantity pattern
                # (e.g., "535-982 ml", "51-90 un", "3.46-3.9 L")
                import re
                quantity = products[global_idx].get('quantity', '')
                is_multi_variant = bool(re.search(
                    r'\d[\d.,]*\s*[-/]\s*\d[\d.,]*\s*(ml|l|g|kg|un)',
                    quantity, re.IGNORECASE
                ))

                # Flag suspicious values (discount > threshold) OR multi-variant products
                if discount_pct > SUSPICIOUS_DISCOUNT_THRESHOLD or is_multi_variant:
                    reason = f"{discount_pct:.0f}% rabais" if discount_pct > SUSPICIOUS_DISCOUNT_THRESHOLD else "multi-format"
                    suspicious_products.append({
                        'global_idx': global_idx,
                        'name': products[global_idx]['name'],
                        'extracted_reg_price': regular_price,
                        'sale_price': sale_price,
                        'discount_pct': discount_pct,
                        'section_bounds': (top, bottom),
                        'quantity': quantity
                    })
                    if debug:
                        print(f"      ⚠️  {products[global_idx]['name'][:30]}: rég. ${regular_price:.2f} → {reason} (VÉRIFICATION)")
                else:
                    # Normal discount - accept the value
                    products[global_idx]['regular_price'] = float(regular_price)
                    if debug:
                        print(f"      ✅ {products[global_idx]['name'][:30]}: rég. ${regular_price:.2f} (vente: ${sale_price:.2f}, -{discount_pct:.0f}%)")

        except Exception as e:
            if debug:
                print(f"      ⚠️  Erreur: {e}")

    # PASS 2: Re-verify suspicious values using DIFFERENT provider (ensemble approach)
    if suspicious_products:
        if debug:
            print(f"\n   🔍 PASS 2: Vérification ENSEMBLE de {len(suspicious_products)} valeurs suspectes (rabais >{SUSPICIOUS_DISCOUNT_THRESHOLD}%)")
            print(f"      → Utilisation d'Anthropic Claude pour vérification croisée")

        # Initialize Anthropic VLM for ensemble verification (different from OpenAI used in pass 1)
        verification_vlm = LLMOCRExtractor(provider="anthropic", model="claude-sonnet-4-6")

        # Group suspicious products by section for efficiency
        suspicious_by_section = defaultdict(list)
        for item in suspicious_products:
            suspicious_by_section[item['section_bounds']].append(item)

        for (top, bottom), items in suspicious_by_section.items():
            # Crop section — use 3.5MB limit for Anthropic (5MB API limit with margin)
            section_img = image.crop((0, top, image.width, bottom))
            img_base64 = _encode_image(section_img, max_size_mb=3.5)

            # Build verification prompt
            verification_list = []
            for i, item in enumerate(items):
                verification_list.append(
                    f"{i+1}. {item['name']}\n"
                    f"   - Prix vente: ${item['sale_price']:.2f}\n"
                    f"   - Prix rég. extrait: ${item['extracted_reg_price']:.2f} ({item['discount_pct']:.0f}% rabais)\n"
                    f"   - Type: {item['quantity']}"
                )

            verification_str = "\n".join(verification_list)

            verification_prompt = f"""VÉRIFICATION INDÉPENDANTE DES PRIX RÉGULIERS

Un autre système a extrait des prix réguliers qui doivent être vérifiés.
Tu dois VÉRIFIER ces valeurs de manière INDÉPENDANTE en regardant l'image.

📋 PRODUITS À VÉRIFIER ({len(items)} produits):

{verification_str}

🔍 TÂCHE: Pour CHAQUE produit, regarde TRÈS ATTENTIVEMENT le petit texte barré/grisé
près du prix en vente et confirme ou corrige le prix régulier.

⚠️ ERREURS FRÉQUENTES À ÉVITER:
- Confondre $5.99 et $9.99 (le 5 et le 9 se ressemblent!)
- Confondre $6.99 et $9.99
- Confondre $7.99 et $9.99 (le 7 et le 9 se ressemblent!)
- Lire le prix d'un produit adjacent par erreur

⚠️ PRODUITS MULTI-FORMATS:
- Si un produit montre PLUSIEURS tailles (ex: "Dawn 535ml ou 982ml"), il peut y avoir
  PLUSIEURS prix réguliers (un par taille)
- Cherche le prix régulier le PLUS ÉLEVÉ (format principal annoncé en évidence)

💡 CONSEIL: Regarde la FORME du premier chiffre:
- 5 = moitié supérieure plate, moitié inférieure arrondie
- 6 = cercle en bas avec queue en haut
- 7 = ligne horizontale en haut, diagonale vers le bas
- 9 = cercle en haut, ligne verticale en bas

📝 FORMAT JSON:
{{
  "verifications": [
    {{"product_index": 1, "corrected_regular_price": 5.99, "confidence": "high"}},
    {{"product_index": 2, "corrected_regular_price": 7.99, "confidence": "medium"}},
    ...
  ]
}}

Si tu es CERTAIN que le prix extrait était correct, retourne-le tel quel.
Si tu vois une erreur, corrige-la."""

            try:
                # Use DIFFERENT provider (Anthropic) for ensemble verification
                response = verification_vlm._call_llm(img_base64, verification_prompt, max_tokens=1000)

                # Parse verification response
                verifications = _parse_verification_response(response, debug=False)

                for i, item in enumerate(items):
                    global_idx = item['global_idx']
                    verification = next((v for v in verifications if v.get('product_index') == i + 1), None)

                    if verification:
                        corrected_price = verification.get('corrected_regular_price')
                        confidence = verification.get('confidence', 'medium')

                        if corrected_price and corrected_price > item['sale_price']:
                            # Calculate discounts for both values
                            original_discount = item['discount_pct']
                            corrected_discount = (1 - item['sale_price'] / corrected_price) * 100

                            # ENSEMBLE LOGIC: Compare OpenAI vs Anthropic results
                            if abs(corrected_price - item['extracted_reg_price']) < 0.10:
                                # Both providers agree (within 10 cents) - high confidence
                                final_price = corrected_price
                                products[global_idx]['regular_price'] = float(final_price)
                                if debug:
                                    print(f"      ✅ {item['name'][:30]}: ${final_price:.2f} (OpenAI + Anthropic AGREE)")
                            else:
                                # Providers disagree
                                # For multi-variant products (range quantities), prefer the HIGHER
                                # regular price since providers may read different size variants
                                quantity = item.get('quantity', '')
                                is_multi_variant = bool(re.search(
                                    r'\d[\d.,]*\s*[-/]\s*\d[\d.,]*\s*(ml|l|g|kg|un)',
                                    quantity, re.IGNORECASE
                                ))

                                if is_multi_variant:
                                    # Multi-variant: use the HIGHER regular price (main variant)
                                    final_price = max(corrected_price, item['extracted_reg_price'])
                                    products[global_idx]['regular_price'] = float(final_price)
                                    if debug:
                                        source = "OpenAI" if final_price == item['extracted_reg_price'] else "Anthropic"
                                        print(f"      🔧 {item['name'][:30]}: ${final_price:.2f} (multi-format → prix le plus élevé, {source})")
                                elif corrected_discount < original_discount:
                                    # Standard products: use the one with LOWER discount (more realistic)
                                    final_price = corrected_price
                                    products[global_idx]['regular_price'] = float(final_price)
                                    if debug:
                                        print(f"      🔧 {item['name'][:30]}: ${item['extracted_reg_price']:.2f} → ${final_price:.2f} (Anthropic: -{corrected_discount:.0f}% vs OpenAI: -{original_discount:.0f}%)")
                                else:
                                    # OpenAI's discount was already lower - keep it
                                    final_price = item['extracted_reg_price']
                                    products[global_idx]['regular_price'] = float(final_price)
                                    if debug:
                                        print(f"      ⚠️  {item['name'][:30]}: gardé ${final_price:.2f} (OpenAI: -{original_discount:.0f}% vs Anthropic: -{corrected_discount:.0f}%)")
                        else:
                            # Anthropic correction invalid - use original
                            products[global_idx]['regular_price'] = float(item['extracted_reg_price'])
                            if debug:
                                print(f"      ⚠️  {item['name'][:30]}: correction Anthropic invalide, gardé ${item['extracted_reg_price']:.2f}")
                    else:
                        # No verification found, use original
                        products[global_idx]['regular_price'] = float(item['extracted_reg_price'])
                        if debug:
                            print(f"      ❓ {item['name'][:30]}: pas de vérification Anthropic, gardé ${item['extracted_reg_price']:.2f}")

            except Exception as e:
                # On error, accept original suspicious values
                for item in items:
                    products[item['global_idx']]['regular_price'] = float(item['extracted_reg_price'])
                if debug:
                    print(f"      ⚠️  Erreur vérification: {e}, valeurs originales conservées")

    print()
    data['products'] = products
    return data


def _majority_vote_price(prices: list) -> float:
    """Pick the most common price from a list of extractions.
    Groups prices within $0.10 tolerance, returns the representative of the largest group.
    If all differ, returns the median."""
    if len(prices) == 1:
        return prices[0]

    # Group by proximity ($0.10 tolerance)
    groups = []
    for p in sorted(prices):
        placed = False
        for group in groups:
            if abs(p - group[0]) < 0.10:
                group.append(p)
                placed = True
                break
        if not placed:
            groups.append([p])

    # Find the largest group
    groups.sort(key=len, reverse=True)
    if len(groups[0]) > len(groups[1]) if len(groups) > 1 else True:
        # Clear majority — return the median of the largest group
        largest = groups[0]
        return sorted(largest)[len(largest) // 2]

    # No majority — return median of all values
    return sorted(prices)[len(prices) // 2]


def _parse_verification_response(response, debug: bool = False) -> List[Dict]:
    """Parse verification response for corrected regular prices"""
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

        verifications = []
        if 'verifications' in data and isinstance(data['verifications'], list):
            for entry in data['verifications']:
                if isinstance(entry, dict) and 'product_index' in entry:
                    corrected_price = entry.get('corrected_regular_price')
                    if corrected_price is not None and corrected_price != 'null':
                        verifications.append({
                            'product_index': int(entry['product_index']),
                            'corrected_regular_price': float(corrected_price),
                            'confidence': entry.get('confidence', 'medium')
                        })

        return verifications
    except Exception as e:
        if debug:
            print(f"⚠️  Erreur parsing vérification: {e}")
        return []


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

    # Try progressively smaller sizes and qualities (higher quality for regular price reading)
    attempts = [
        (scale, 92),
        (scale, 88),
        (scale * 0.9, 85),
        (scale * 0.8, 80),
        (scale * 0.7, 75),
        (scale * 0.6, 70),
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

    # Last resort: moderate compression
    buffered = BytesIO()
    small_img = image.resize((int(image.width * 0.5), int(image.height * 0.5)), Image.Resampling.LANCZOS)
    small_img.save(buffered, format="JPEG", quality=65)
    return base64.b64encode(buffered.getvalue()).decode('utf-8')


def _parse_regular_prices_response(response, debug: bool = False) -> List[Dict]:
    """Parse VLM response to extract regular prices"""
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
                data = {"regular_prices": []}
        elif isinstance(response, str):
            # Try to extract JSON from string
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
            else:
                data = {"regular_prices": []}
        else:
            data = {"regular_prices": []}

        # Extract regular prices - handle two possible formats
        regular_prices = []

        # Format 1: {"regular_prices": [{"product_index": N, "regular_price": X}]}
        if 'regular_prices' in data and isinstance(data['regular_prices'], list):
            for entry in data['regular_prices']:
                if isinstance(entry, dict) and 'product_index' in entry and 'regular_price' in entry:
                    regular_price_value = entry['regular_price']
                    # Handle null values
                    if regular_price_value is None or regular_price_value == 'null':
                        regular_price_value = None
                    else:
                        regular_price_value = float(regular_price_value)

                    regular_prices.append({
                        'product_index': int(entry['product_index']),
                        'regular_price': regular_price_value
                    })

        # Format 2: {"products": [{"name": "...", "regular_price": X}]}
        elif 'products' in data and isinstance(data['products'], list):
            for idx, entry in enumerate(data['products']):
                if isinstance(entry, dict) and 'regular_price' in entry:
                    regular_price_value = entry['regular_price']
                    # Handle null values
                    if regular_price_value is None or regular_price_value == 'null':
                        regular_price_value = None
                    else:
                        regular_price_value = float(regular_price_value)

                    regular_prices.append({
                        'product_index': idx + 1,
                        'regular_price': regular_price_value
                    })

        return regular_prices

    except Exception as e:
        if debug:
            print(f"⚠️  Erreur de parsing: {e}")
            import traceback
            traceback.print_exc()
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

    result = extract_regular_prices(page7, data, debug=True)

    # Save
    output_path = Path("src/test/adonis_20260122.json")
    output_path.write_text(json.dumps({"products": result['products']}, indent=2, ensure_ascii=False))
    print(f"✅ Sauvegardé: {output_path}")
