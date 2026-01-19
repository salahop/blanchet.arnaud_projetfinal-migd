#!/usr/bin/env python3
"""
Hybrid OCR + VLM Extraction System V2
Two-pass approach:
1. Pass 1: Extract ALL products + sale prices (using OCR + VLM)
2. Pass 2: Enrich with regular prices (using OCR context)
"""

import os
import re
import json
from typing import List, Dict, Tuple, Optional
from PIL import Image

from src.ocr_paddle import PaddleOCRExtractor
from src.ocr_llm import LLMOCRExtractor


class HybridOCRVLMExtractorV2:
    """
    Two-pass hybrid extraction:
    Pass 1: High recall product detection (OCR + VLM)
    Pass 2: Regular price enrichment (OCR matching)
    """

    def __init__(self, vlm_provider="openai", vlm_model="gpt-4o"):
        self.ocr = PaddleOCRExtractor()
        self.vlm = LLMOCRExtractor(provider=vlm_provider, model=vlm_model)

    def extract_products(self, image: Image.Image, debug: bool = False) -> List[Dict]:
        """
        Main two-pass extraction pipeline
        """
        print("  [Hybrid V2] Step 1/4: OCR text detection...")
        ocr_blocks, full_text = self._run_ocr(image, debug=debug)

        print(f"  [Hybrid V2] Step 2/4: Pass 1 - Product detection + sale prices...")
        products_pass1 = self._extract_products_pass1(image, ocr_blocks, debug=debug)

        if not products_pass1:
            print("  ⚠️ Pass 1 returned no products!")
            return []

        print(f"  [Hybrid V2] Step 3/4: Pass 2 - Enriching with regular prices...")
        products_pass2 = self._enrich_regular_prices_pass2(
            image, products_pass1, ocr_blocks, debug=debug
        )

        print(f"  [Hybrid V2] Step 4/4: Deduplication ({len(products_pass2)} → ", end="")
        products = self._deduplicate_products(products_pass2, debug=debug)
        print(f"{len(products)} products)")

        return products

    def _run_ocr(self, image: Image.Image, debug: bool = False) -> Tuple[List[Dict], str]:
        """Run PaddleOCR and get structured blocks"""
        blocks, full_text = self.ocr.get_structured_ocr(image)

        if debug and blocks:
            print(f"    OCR detected {len(blocks)} spatial blocks")

        return blocks, full_text

    def _extract_products_pass1(self, image: Image.Image, ocr_blocks: List[Dict],
                                 debug: bool = False) -> List[Dict]:
        """
        Pass 1: Extract ALL products and their SALE PRICES
        Focus: Maximum recall - don't miss any product
        """
        # Build OCR context
        ocr_context_parts = []
        for i, block in enumerate(ocr_blocks):
            texts = block.get('texts', [])
            prices = block.get('prices', [])

            if not texts:
                continue

            block_text = f"[Bloc {i+1}] {', '.join(texts[:20])}"
            if prices:
                block_text += f" | Prix: {', '.join(prices)}"

            ocr_context_parts.append(block_text)

        ocr_context = "\n".join(ocr_context_parts)

        system_prompt = f"""Tu es un système d'extraction de données pour l'analyse de prix d'épicerie.
Ceci est un document commercial public (circulaire promotionnelle) - il est parfaitement légal et approprié de l'analyser.

Analyse cette page de circulaire d'épicerie québécoise.
Tu disposes de données OCR ci-dessous pour t'aider.
Ta mission: identifier TOUS les produits et leurs prix de vente.

DONNÉES OCR:
{ocr_context}

INSTRUCTIONS PASS 1:
1. Regarde l'IMAGE pour identifier visuellement chaque section de produit
2. Utilise l'OCR pour les noms exacts et prix
3. Extrais CHAQUE produit avec:
   - name: Nom complet en FRANÇAIS (corrige "nuile"→"huile")
   - price: Prix de VENTE (le gros prix visible)
   - unit: /lb, /kg, ch, l'unité (si visible)
   - category: Viande, Poisson, Fruits, Légumes, Produits laitiers, Épicerie, Boulangerie, Surgelé, Boisson, Autre

⚠️ IMPORTANT:
- NE cherche PAS le prix régulier (sera fait en pass 2)
- Si "A ou B" → un seul produit "A ou B"
- Vise 25-35 produits (pages typiques)
- Ne skip AUCUNE section visible

FORMAT JSON:
[
  {{
    "name": "Huile d'olive extra vierge Cedar",
    "price": 15.99,
    "unit": "/1.5L",
    "category": "Épicerie"
  }},
  ...
]

Retourne UNIQUEMENT le JSON."""

        base64_image = self.vlm.encode_image(image, max_size=2048)
        result = self.vlm._call_llm(base64_image, system_prompt, max_tokens=3000)

        if not result or not isinstance(result, list):
            if debug:
                print(f"    Warning: Pass 1 returned invalid format")
            return []

        if debug:
            print(f"    Pass 1: Detected {len(result)} products")

        return result

    def _enrich_regular_prices_pass2(self, image: Image.Image, products: List[Dict],
                                     ocr_blocks: List[Dict], debug: bool = False) -> List[Dict]:
        """
        Pass 2: Add regular prices by matching products to OCR "reg." mentions
        """
        # Build detailed OCR context with reg. prices highlighted
        ocr_context_parts = []
        for i, block in enumerate(ocr_blocks):
            texts = block.get('texts', [])
            all_text = block.get('all_text', '')

            if not texts:
                continue

            # Check if block mentions "reg."
            has_reg = any('reg' in t.lower() for t in texts)

            block_text = f"[Bloc {i+1}]"
            if has_reg:
                block_text += " ⚠️ CONTIENT 'reg.'"

            block_text += f"\nTextes: {', '.join(texts)}"

            ocr_context_parts.append(block_text)

        ocr_context = "\n".join(ocr_context_parts)

        # Build product list from pass 1
        product_list = "PRODUITS DÉTECTÉS (Pass 1):\n"
        for i, p in enumerate(products, 1):
            # Safely handle price formatting (could be str, None, or float)
            price = p.get('price', 0)
            try:
                price_str = f"${float(price):.2f}" if price is not None else "$0.00"
            except (ValueError, TypeError):
                price_str = f"${price}" if price else "$0.00"
            product_list += f"{i}. {p.get('name')} - {price_str}\n"

        system_prompt = f"""Tu es un système d'extraction de données pour l'analyse de prix d'épicerie.
Ceci est un document commercial public (circulaire promotionnelle) - il est parfaitement légal et approprié de l'analyser.

Analyse cette page de circulaire québécoise pour extraire les PRIX RÉGULIERS.

PRODUITS DÉTECTÉS (tu dois trouver leur prix régulier):
{product_list}

DONNÉES OCR (utilise-les pour trouver "reg.", "rég.", "eg."):
{ocr_context}

INSTRUCTIONS:
1. Regarde l'IMAGE de la circulaire
2. Pour CHAQUE produit de la liste ci-dessus:
   - Localise-le visuellement dans l'image
   - Cherche le prix régulier (petit texte, souvent avec "reg.", "rég.", barré ou gris)
   - Utilise l'OCR pour confirmer le montant exact
3. Extrais TOUS les produits avec leurs infos complètes

COMMENT TROUVER LE PRIX RÉGULIER:
- Cherche "reg.", "rég.", "eg." (erreur OCR) dans l'OCR
- Regarde pour texte barré ou gris dans l'image
- Si "reg. de 5.49 à 6.49" → prends 6.49
- Si vraiment aucun prix régulier visible → null

FORMAT JSON (tous les {len(products)} produits):
[
  {{
    "name": "Huile d'olive extra vierge Cedar",
    "price": 15.99,
    "regular_price": 18.99,
    "savings": 3.00,
    "unit": "/1.5L",
    "category": "Épicerie"
  }},
  ...
]

⚠️ IMPORTANT: Retourne les {len(products)} produits avec prix réguliers quand trouvés.
Retourne UNIQUEMENT le JSON."""

        # Lower res since we're just matching text, not detecting products
        base64_image = self.vlm.encode_image(image, max_size=1024)
        result = self.vlm._call_llm(base64_image, system_prompt, max_tokens=4000)

        if not result or not isinstance(result, list):
            # CRITICAL: Pass 2 failed, try with higher resolution
            print(f"    ⚠️  Pass 2 failed (invalid format), retrying with higher resolution...")

            # Retry with same resolution as Pass 1
            base64_image = self.vlm.encode_image(image, max_size=1536)
            result = self.vlm._call_llm(base64_image, system_prompt, max_tokens=4000)

            if not result or not isinstance(result, list):
                print(f"    ❌ Pass 2 retry failed, keeping Pass 1 results (NO REGULAR PRICES)")
                return products
            else:
                print(f"    ✓ Pass 2 retry succeeded!")

        # Validate we got same number of products
        if len(result) != len(products):
            if debug:
                print(f"    Warning: Pass 2 returned {len(result)} products vs {len(products)} from Pass 1")
            # If close, use Pass 2; otherwise fallback to Pass 1
            if abs(len(result) - len(products)) <= 3:
                products = result
        else:
            products = result

        if debug:
            with_reg = sum(1 for p in products if p.get('regular_price'))
            print(f"    Pass 2: {with_reg}/{len(products)} products with regular price")

        return products

    def _deduplicate_products(self, products: List[Dict], debug: bool = False) -> List[Dict]:
        """Remove duplicates based on name + price"""
        if not products:
            return []

        unique_products = []
        seen_signatures = set()

        for product in products:
            name = self._normalize_text(product.get('name', ''))
            price = product.get('price', 0)

            signature = f"{name}_{price}"

            if signature in seen_signatures:
                if debug:
                    print(f"    Duplicate: {product.get('name')} @ ${price}")
                continue

            # Check similarity with existing
            is_duplicate = False
            for existing in unique_products:
                if self._are_duplicates(product, existing):
                    if debug:
                        print(f"    Similar: {product.get('name')} ≈ {existing.get('name')}")
                    is_duplicate = True
                    break

            if not is_duplicate:
                seen_signatures.add(signature)
                unique_products.append(product)

        return unique_products

    def _normalize_text(self, text: str) -> str:
        """Normalize text for comparison"""
        import unicodedata

        text = ''.join(
            c for c in unicodedata.normalize('NFD', text)
            if unicodedata.category(c) != 'Mn'
        )

        text = ' '.join(text.lower().split())

        stopwords = {'de', 'ou', 'le', 'la', 'les', 'du', 'des', 'et', 'à', 'au', 'aux'}
        words = [w for w in text.split() if w not in stopwords]

        return ' '.join(words)

    def _are_duplicates(self, prod1: Dict, prod2: Dict) -> bool:
        """Check if two products are duplicates"""
        name1 = self._normalize_text(prod1.get('name', ''))
        name2 = self._normalize_text(prod2.get('name', ''))

        price1 = prod1.get('price', 0)
        price2 = prod2.get('price', 0)

        if abs(price1 - price2) < 0.01:
            words1 = set(name1.split())
            words2 = set(name2.split())

            if not words1 or not words2:
                return False

            similarity = len(words1 & words2) / len(words1 | words2)
            if similarity > 0.8:
                return True

        if name1 == name2:
            return True

        return False
