#!/usr/bin/env python3
"""
Hybrid OCR + VLM Extraction System
Uses PaddleOCR's structured blocks + GPT-4o VLM for structured extraction
This reduces hallucinations and duplicates while maintaining high recall
"""

import os
import re
import json
from typing import List, Dict, Tuple, Optional
from PIL import Image
import numpy as np

from src.ocr_paddle import PaddleOCRExtractor
from src.ocr_llm import LLMOCRExtractor


class HybridOCRVLMExtractor:
    """
    Hybrid extraction combining:
    1. PaddleOCR for precise text detection (already grouped in blocks)
    2. VLM for structured extraction from text context
    3. Smart deduplication
    """

    def __init__(self, vlm_provider="openai", vlm_model="gpt-4o"):
        self.ocr = PaddleOCRExtractor()
        self.vlm = LLMOCRExtractor(provider=vlm_provider, model=vlm_model)

    def extract_products(self, image: Image.Image, debug: bool = False) -> List[Dict]:
        """
        Main extraction pipeline:
        1. OCR structured blocks detection
        2. VLM extraction with OCR context
        3. Deduplication
        """
        print("  [Hybrid] Step 1/3: OCR text detection (structured blocks)...")
        ocr_blocks, full_text = self._run_ocr(image, debug=debug)

        print(f"  [Hybrid] Step 2/3: VLM extraction on {len(ocr_blocks)} blocks with OCR context...")
        products = self._extract_with_context(image, ocr_blocks, full_text, debug=debug)

        print(f"  [Hybrid] Step 3/3: Deduplication ({len(products)} → ", end="")
        products = self._deduplicate_products(products, debug=debug)
        print(f"{len(products)} products)")

        return products

    def _run_ocr(self, image: Image.Image, debug: bool = False) -> Tuple[List[Dict], str]:
        """Run PaddleOCR and get structured blocks"""
        blocks, full_text = self.ocr.get_structured_ocr(image)

        if debug and blocks:
            print(f"    OCR detected {len(blocks)} spatial blocks")
            print(f"    Block structure: row/col grid with texts and prices")

        return blocks, full_text

    def _extract_with_context(self, image: Image.Image, ocr_blocks: List[Dict],
                             full_text: str, debug: bool = False) -> List[Dict]:
        """
        Use VLM to structure the OCR text into product list

        Strategy: Instead of visual detection, give VLM the exact OCR text
        and ask it to structure it into products with prices
        """
        if not ocr_blocks:
            return []

        # Build structured OCR context from blocks
        ocr_context_parts = []
        for i, block in enumerate(ocr_blocks):
            row = block.get('row', 0)
            col = block.get('col', 0)
            texts = block.get('texts', [])
            prices = block.get('prices', [])
            main_price = block.get('main_price', '')

            block_text = f"[Bloc {i+1} - Position Grille: Ligne {row}, Colonne {col}]\n"
            block_text += f"Textes: {', '.join(texts[:15])}\n"  # Limit to first 15
            if prices:
                block_text += f"Prix détectés: {', '.join(prices)}\n"
            if main_price:
                block_text += f"Prix principal: {main_price}\n"

            ocr_context_parts.append(block_text)

        ocr_context = "\n".join(ocr_context_parts)

        # Call VLM with OCR context for structured extraction
        system_prompt = f"""Analyse EXHAUSTIVEMENT cette page de circulaire d'épicerie québécoise.

⚠️ MISSION CRITIQUE: Extraire 100% des produits - NE MANQUE AUCUN PRODUIT!
Les pages de circulaire contiennent généralement 25-35 produits en grille serrée.

DONNÉES OCR PRÉ-EXTRAITES (utilise-les pour les noms exacts et prix):
{ocr_context}

STRATÉGIE D'EXTRACTION:
1. Scanne TOUTE l'image visuellement pour identifier chaque produit distinct
2. Pour chaque produit identifié visuellement, utilise les données OCR pour extraire le texte exact
3. Un PRODUIT = une boîte/section avec: image + nom + prix de vente
4. Compte tes produits - tu devrais en trouver 25-35 pour une page typique

POUR CHAQUE PRODUIT, EXTRAIS:
- name: Nom complet en FRANÇAIS (corrige erreurs OCR: "nuile"→"huile", "eg."→"reg.")
- price: Prix de VENTE/PROMOTION (le gros prix en évidence)
- regular_price: Prix RÉGULIER avant rabais
  * Cherche "reg.", "rég.", "reg :", "reg. de X à Y"
  * Souvent en plus petit, parfois barré ou gris
  * Si "reg. de 5.49 à 6.49", prends le plus haut: 6.49
  * ⚠️ CRUCIAL: Ne mets JAMAIS null si tu vois "reg." dans l'OCR!
- savings: Économie = regular_price - price
- unit: /lb, /kg, /100g, ch, l'unité, paquet, etc.
- category: Viande, Poisson, Fruits, Légumes, Produits laitiers, Épicerie, Boulangerie, Surgelé, Boisson, Autre
- raw_text: Texte OCR brut associé au produit

RÈGLES STRICTES:
✓ Cherche le prix régulier PARTOUT (au-dessus, en-dessous, à côté du prix promo)
✓ Utilise les données OCR pour trouver "reg." même si tu ne le vois pas bien visuellement
✓ Corrige intelligemment les erreurs OCR (ex: "eg. 18,99" → regular_price: 18.99)
✓ N'invente RIEN - base-toi sur l'image + OCR
✓ Un produit avec "ou" (ex: "Guinness ou Sapporo") = UN SEUL produit
✗ Ne skip AUCUN produit visible dans l'image

FORMAT JSON (liste de 25-35 produits):
[
  {{
    "name": "Huile d'olive extra vierge Cedar ou huile de grignon Mama Rosa",
    "price": 15.99,
    "regular_price": 18.99,
    "savings": 3.00,
    "unit": "/1.5L",
    "category": "Épicerie",
    "raw_text": "Huile d'olive extra vierge Cedar ou huile de grignon Mama Rosa 15.99 reg. 18.99",
    "confidence": 0.95
  }},
  ...
]

🎯 OBJECTIF: Retourner 25-35 produits avec 100% des prix réguliers capturés.
Retourne UNIQUEMENT le JSON, rien d'autre.
"""

        # Use full image with OCR context - let VLM structure the data
        base64_image = self.vlm.encode_image(image, max_size=1536)  # Higher res to see products

        result = self.vlm._call_llm(base64_image, system_prompt, max_tokens=3000)

        if not result or not isinstance(result, list):
            if debug:
                print(f"    Warning: VLM returned invalid format: {type(result)}")
            return []

        if debug:
            print(f"    VLM extracted {len(result)} products from OCR context")

        return result

    def _deduplicate_products(self, products: List[Dict], debug: bool = False) -> List[Dict]:
        """
        Remove duplicate products based on:
        1. Exact name match
        2. High text similarity (>80%)
        3. Same price + similar name
        """
        if not products:
            return []

        unique_products = []
        seen_signatures = set()

        for product in products:
            # Create signature
            name = product.get('name', '').lower().strip()
            price = product.get('price', 0)

            # Normalize name (remove accents, extra spaces)
            normalized_name = self._normalize_text(name)

            # Signature: normalized name + price
            signature = f"{normalized_name}_{price}"

            # Check if already seen
            if signature in seen_signatures:
                if debug:
                    print(f"    Duplicate: {product.get('name')} @ ${price}")
                continue

            # Check similarity with existing products
            is_duplicate = False
            for existing in unique_products:
                if self._are_duplicates(product, existing):
                    if debug:
                        print(f"    Similar duplicate: {product.get('name')} ≈ {existing.get('name')}")
                    is_duplicate = True
                    break

            if not is_duplicate:
                seen_signatures.add(signature)
                unique_products.append(product)

        return unique_products

    def _normalize_text(self, text: str) -> str:
        """Normalize text for comparison"""
        import unicodedata

        # Remove accents
        text = ''.join(
            c for c in unicodedata.normalize('NFD', text)
            if unicodedata.category(c) != 'Mn'
        )

        # Lowercase, remove extra spaces
        text = ' '.join(text.lower().split())

        # Remove common words that don't add meaning
        stopwords = {'de', 'ou', 'le', 'la', 'les', 'du', 'des', 'et', 'à', 'au', 'aux'}
        words = [w for w in text.split() if w not in stopwords]

        return ' '.join(words)

    def _are_duplicates(self, prod1: Dict, prod2: Dict) -> bool:
        """Check if two products are duplicates"""
        name1 = self._normalize_text(prod1.get('name', ''))
        name2 = self._normalize_text(prod2.get('name', ''))

        price1 = prod1.get('price', 0)
        price2 = prod2.get('price', 0)

        # Same price and very similar name
        if abs(price1 - price2) < 0.01:
            similarity = self._text_similarity(name1, name2)
            if similarity > 0.8:
                return True

        # Exact name match
        if name1 == name2:
            return True

        return False

    def _text_similarity(self, text1: str, text2: str) -> float:
        """Calculate text similarity using word overlap"""
        words1 = set(text1.split())
        words2 = set(text2.split())

        if not words1 or not words2:
            return 0.0

        intersection = words1 & words2
        union = words1 | words2

        return len(intersection) / len(union) if union else 0.0
