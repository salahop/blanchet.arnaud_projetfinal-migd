#!/usr/bin/env python3
"""
Hybrid OCR Extractor - Optimized for local execution
Combines PaddleOCR (local, fast) with optional VLM for context understanding
Designed to capture both sale prices AND regular prices accurately
"""

import os
import re
import json
import gc
import warnings
from typing import List, Dict, Optional, Tuple
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageEnhance
from paddleocr import PaddleOCR
import numpy as np

warnings.filterwarnings('ignore')

# Configure for local execution
os.environ['OMP_NUM_THREADS'] = '1'


class HybridOCRExtractor:
    """
    Optimized hybrid extractor that combines:
    - PaddleOCR for text detection (local, fast, accurate)
    - Smart heuristics for price association
    - Optional VLM for complex cases
    """

    def __init__(self, use_gpu=False, debug=False):
        """
        Args:
            use_gpu: Use GPU for PaddleOCR (faster if available)
            debug: Enable debug output
        """
        self.ocr = None
        self.use_gpu = use_gpu
        self.debug = debug
        self._init_ocr()

    def _init_ocr(self):
        """Initialize PaddleOCR with optimal settings"""
        print("🔧 Initializing PaddleOCR...")
        self.ocr = PaddleOCR(
            lang='french',
            use_angle_cls=False,  # Faster, circulars are usually straight
            use_gpu=self.use_gpu,
            show_log=False
        )
        print("✓ PaddleOCR ready!")

    def close(self):
        """Release resources"""
        if self.ocr:
            del self.ocr
            self.ocr = None
            gc.collect()

    def extract_from_page(self, image: Image.Image, page_num: int,
                         retailer: str = "", date: str = "") -> List[Dict]:
        """
        Extract products from a single page with both sale and regular prices.

        Args:
            image: PIL Image of the page
            page_num: Page number
            retailer: Retailer name for context
            date: Date string for context

        Returns:
            List of product dictionaries with sale_price and regular_price
        """
        if self.debug:
            print(f"\n📄 Processing page {page_num}...")

        # Step 1: Preprocess image for optimal OCR
        preprocessed = self._preprocess_image(image)

        # Step 2: Run OCR to get all text elements with coordinates
        elements = self._run_ocr_extraction(preprocessed, image.size)

        if self.debug:
            print(f"  → Found {len(elements)} text elements")

        # Step 3: Classify elements (products, prices, regular prices)
        classified = self._classify_elements(elements)

        if self.debug:
            print(f"  → Classified: {len(classified['products'])} products, "
                  f"{len(classified['sale_prices'])} sale prices, "
                  f"{len(classified['regular_prices'])} regular prices")

        # Step 4: Match products with their prices using spatial heuristics
        products = self._match_products_with_prices(
            classified, page_num, retailer, date
        )

        if self.debug:
            print(f"  → Extracted {len(products)} complete products")

        return products

    def _preprocess_image(self, image: Image.Image) -> Image.Image:
        """
        Optimize image for OCR: resize, enhance contrast.
        Goal: Make text clearer while keeping reasonable size.
        """
        # Convert to RGB
        img = image.convert('RGB')

        # Resize if too large (PaddleOCR works well at 2000-3000px)
        max_dim = max(img.size)
        target_size = 2800

        if max_dim > target_size:
            ratio = target_size / max_dim
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
        elif max_dim < 1800:
            # Upscale small images
            ratio = 2200 / max_dim
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)

        # Enhance contrast to make text pop
        img = ImageEnhance.Contrast(img).enhance(1.4)

        return img

    def _run_ocr_extraction(self, image: Image.Image,
                           original_size: Tuple[int, int]) -> List[Dict]:
        """
        Run PaddleOCR and extract all text elements with their positions.

        Returns list of dicts with:
        - text: The detected text
        - confidence: OCR confidence
        - bbox: Bounding box [x1, y1, x2, y2] in original image coordinates
        - center: (x, y) center point
        - size: (width, height)
        """
        # Save to temp file for PaddleOCR
        temp_path = '/tmp/ocr_temp.png'
        image.save(temp_path)

        # Run OCR
        result = self.ocr.predict(temp_path)

        if not result or not result[0]:
            return []

        # Parse results
        elements = []
        ocr_data = result[0]

        # Scale factors (image might have been resized)
        scale_x = original_size[0] / image.width
        scale_y = original_size[1] / image.height

        # Handle both old and new PaddleOCR API formats
        if hasattr(ocr_data, 'rec_texts'):
            # New API
            texts = ocr_data.rec_texts
            scores = ocr_data.rec_scores if hasattr(ocr_data, 'rec_scores') else [0.9] * len(texts)
            boxes = ocr_data.rec_boxes if hasattr(ocr_data, 'rec_boxes') else []

            for i, text in enumerate(texts):
                if not text or not str(text).strip():
                    continue

                confidence = scores[i] if i < len(scores) else 0.9

                if i < len(boxes):
                    box = boxes[i]
                    x1, y1, x2, y2 = box[0], box[1], box[2], box[3]
                else:
                    # Fallback if no box
                    x1, y1, x2, y2 = 0, i*20, 100, (i+1)*20

                # Scale back to original coordinates
                x1, x2 = x1 * scale_x, x2 * scale_x
                y1, y2 = y1 * scale_y, y2 * scale_y

                center_x = (x1 + x2) / 2
                center_y = (y1 + y2) / 2
                width = x2 - x1
                height = y2 - y1

                elements.append({
                    'text': str(text).strip(),
                    'confidence': float(confidence),
                    'bbox': [x1, y1, x2, y2],
                    'center': (center_x, center_y),
                    'size': (width, height)
                })
        else:
            # Old API format: list of [bbox, (text, confidence)]
            for line in ocr_data:
                if not line or len(line) < 2:
                    continue

                bbox_points = line[0]  # [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
                text = line[1][0]
                confidence = line[1][1]

                # Get bounding box
                x_coords = [p[0] for p in bbox_points]
                y_coords = [p[1] for p in bbox_points]
                x1, x2 = min(x_coords), max(x_coords)
                y1, y2 = min(y_coords), max(y_coords)

                # Scale to original
                x1, x2 = x1 * scale_x, x2 * scale_x
                y1, y2 = y1 * scale_y, y2 * scale_y

                center_x = (x1 + x2) / 2
                center_y = (y1 + y2) / 2
                width = x2 - x1
                height = y2 - y1

                elements.append({
                    'text': str(text).strip(),
                    'confidence': float(confidence),
                    'bbox': [x1, y1, x2, y2],
                    'center': (center_x, center_y),
                    'size': (width, height)
                })

        return elements

    def _classify_elements(self, elements: List[Dict]) -> Dict[str, List[Dict]]:
        """
        Classify OCR elements into:
        - products: Product names/descriptions (French keywords)
        - sale_prices: Main promotional prices
        - regular_prices: Regular/reference prices (prix rég., cour., ref., etc.)
        - other: Everything else
        """
        products = []
        sale_prices = []
        regular_prices = []
        other = []

        # French product keywords (from your existing dictionary)
        product_keywords = self._get_product_keywords()

        for elem in elements:
            text = elem['text']
            text_lower = text.lower()

            # Skip very short or low confidence
            if len(text) < 2 or elem['confidence'] < 0.5:
                continue

            # Check if it's a price
            price_match = self._extract_price(text)

            if price_match:
                price_value, unit = price_match
                elem['price_value'] = price_value
                elem['price_unit'] = unit

                # Determine if it's a regular price based on context
                # Look for "reg", "rég", "cour", "ref", "avant", small font, strikethrough, etc.
                is_regular = self._is_regular_price(elem, text_lower)

                if is_regular:
                    regular_prices.append(elem)
                else:
                    sale_prices.append(elem)

            # Check if it's a product name
            elif any(keyword in text_lower for keyword in product_keywords):
                # Found product keyword
                category = self._get_category(text_lower, product_keywords)
                elem['category'] = category
                elem['product_name'] = self._clean_product_name(text)
                products.append(elem)
            else:
                other.append(elem)

        return {
            'products': products,
            'sale_prices': sale_prices,
            'regular_prices': regular_prices,
            'other': other
        }

    def _extract_price(self, text: str) -> Optional[Tuple[float, Optional[str]]]:
        """
        Extract price from text. Returns (price_value, unit) or None.
        Handles formats like: 4.99, 4,99, 4.99/lb, $4.99, 4 99, etc.
        """
        # Remove $ and whitespace
        text = text.replace('$', '').strip()

        patterns = [
            # Standard: 4.99 or 4,99
            (r'^(\d+)[.,](\d{2})$', None),
            # With unit: 4.99/lb, 4,99/kg
            (r'^(\d+)[.,](\d{2})\s*/\s*(\w+)$', 'unit'),
            # With unit no slash: 4.99 lb
            (r'^(\d+)[.,](\d{2})\s+(\w+)$', 'unit'),
            # Separated digits: 4 99 (common in flyers)
            (r'^(\d{1,2})\s+(\d{2})$', None),
            # Separated with unit: 4 99/lb
            (r'^(\d{1,2})\s+(\d{2})\s*/\s*(\w+)$', 'unit'),
        ]

        for pattern, has_unit in patterns:
            match = re.match(pattern, text, re.IGNORECASE)
            if match:
                dollars = match.group(1)
                cents = match.group(2)
                price = float(f"{dollars}.{cents}")

                # Extract unit if present
                unit = None
                if has_unit and match.lastindex >= 3:
                    unit = match.group(3).lower()

                # Validate reasonable price range
                if 0.25 <= price <= 150:
                    return (price, unit)

        return None

    def _is_regular_price(self, elem: Dict, text_lower: str) -> bool:
        """
        Determine if a price element is a regular/reference price.
        Heuristics:
        - Contains keywords: reg, rég, cour, ref, avant, was, before
        - Smaller font size (height < 15-20px typically)
        - Nearby text contains those keywords
        """
        # Check text content
        regular_keywords = ['reg', 'rég', 'cour', 'ref', 'avant', 'was', 'prix régulier', 'prix courant']
        if any(kw in text_lower for kw in regular_keywords):
            return True

        # Check font size (regular prices are typically smaller)
        height = elem['size'][1]
        if height < 18:  # Small text
            return True

        return False

    def _get_product_keywords(self) -> set:
        """Get French product keywords for detection"""
        # Subset of most common keywords for performance
        return {
            # Meats
            'poulet', 'boeuf', 'porc', 'veau', 'agneau', 'dinde', 'steak', 'bifteck',
            'côtelette', 'bacon', 'jambon', 'saucisse', 'viande',
            # Seafood
            'poisson', 'saumon', 'truite', 'crevette', 'homard', 'pétoncle',
            # Fruits
            'pomme', 'banane', 'orange', 'raisin', 'fraise', 'framboise', 'bleuet',
            'avocat', 'mangue', 'ananas', 'melon', 'citron', 'lime', 'poire',
            # Vegetables
            'tomate', 'laitue', 'carotte', 'oignon', 'brocoli', 'chou', 'concombre',
            'poivron', 'épinard', 'champignon', 'patate', 'pomme de terre',
            # Dairy
            'lait', 'fromage', 'yogourt', 'beurre', 'crème', 'oeuf',
            # Packaged
            'pain', 'riz', 'pâtes', 'huile', 'sauce', 'céréales', 'café', 'thé',
            # Brands/stores (Mediterranean focus for Adonis)
            'cedar', 'phoenicia', 'halloumi', 'labneh', 'houmous', 'olive', 'pita',
            'falafel', 'zaatar', 'tahini', 'sumac', 'feta', 'lupini', 'vine leaves'
        }

    def _get_category(self, text_lower: str, keywords: set) -> str:
        """Determine product category from text"""
        # Simple category mapping
        if any(k in text_lower for k in ['poulet', 'boeuf', 'porc', 'veau', 'viande', 'bacon', 'jambon']):
            return 'Viande'
        elif any(k in text_lower for k in ['poisson', 'saumon', 'crevette', 'homard']):
            return 'Poisson'
        elif any(k in text_lower for k in ['pomme', 'banane', 'orange', 'fraise', 'avocat', 'fruit']):
            return 'Fruits'
        elif any(k in text_lower for k in ['tomate', 'laitue', 'carotte', 'oignon', 'légume']):
            return 'Légumes'
        elif any(k in text_lower for k in ['lait', 'fromage', 'yogourt', 'beurre', 'oeuf']):
            return 'Produits laitiers'
        elif any(k in text_lower for k in ['pain', 'pâtes', 'riz', 'huile', 'sauce']):
            return 'Épicerie'
        else:
            return 'Autre'

    def _clean_product_name(self, text: str) -> str:
        """Clean and format product name"""
        # Remove special characters except French accents and apostrophes
        clean = re.sub(r'[^\w\sàâäéèêëïîôùûüçœæ\'-]', ' ', text)
        clean = re.sub(r'\s+', ' ', clean).strip()

        # Capitalize properly
        clean = clean.title()

        # Limit length
        if len(clean) > 80:
            clean = clean[:77] + '...'

        return clean

    def _match_products_with_prices(self, classified: Dict, page_num: int,
                                   retailer: str, date: str) -> List[Dict]:
        """
        Match products with their sale prices and regular prices using spatial proximity.

        Strategy:
        1. For each product, find nearest sale price (below or to the right)
        2. For each product, find nearest regular price (usually near sale price)
        3. Validate matches using distance heuristics
        """
        products = []
        used_sale_prices = set()
        used_regular_prices = set()

        for prod_elem in classified['products']:
            # Find best matching sale price
            best_sale = self._find_nearest_price(
                prod_elem,
                classified['sale_prices'],
                used_sale_prices
            )

            if not best_sale:
                # Skip products without prices
                continue

            sale_idx, sale_price_elem = best_sale
            used_sale_prices.add(sale_idx)

            # Find regular price near this sale price
            # Regular price is usually close to sale price (above, crossed out, or small text nearby)
            regular_price_elem = self._find_nearby_regular_price(
                sale_price_elem,
                classified['regular_prices'],
                used_regular_prices
            )

            # Build product dict
            product = {
                'name': prod_elem['product_name'],
                'category': prod_elem.get('category', 'Autre'),
                'price': sale_price_elem['price_value'],
                'regular_price': regular_price_elem['price_value'] if regular_price_elem else None,
                'unit': sale_price_elem.get('price_unit'),
                'page': page_num,
                'retailer': retailer,
                'date': date,
                'confidence': min(prod_elem['confidence'], sale_price_elem['confidence'])
            }

            products.append(product)

            if self.debug and regular_price_elem:
                print(f"  ✓ {product['name']}: ${product['price']} (rég. ${product['regular_price']})")
            elif self.debug:
                print(f"  ✓ {product['name']}: ${product['price']}")

        return products

    def _find_nearest_price(self, product_elem: Dict, price_list: List[Dict],
                           used_indices: set) -> Optional[Tuple[int, Dict]]:
        """
        Find the nearest unused price to a product element.
        Prioritizes prices below and to the right (typical layout).
        """
        best_idx = None
        best_score = float('inf')

        prod_x, prod_y = product_elem['center']
        prod_height = product_elem['size'][1]

        for i, price_elem in enumerate(price_list):
            if i in used_indices:
                continue

            price_x, price_y = price_elem['center']
            price_height = price_elem['size'][1]

            # Calculate distance
            dx = abs(prod_x - price_x)
            dy = price_y - prod_y  # Positive if price is below product

            # Skip if price is too far above product (unlikely layout)
            if dy < -prod_height * 0.5:
                continue

            # Skip if too far horizontally
            if dx > 400:
                continue

            # Skip if too far vertically
            if abs(dy) > 300:
                continue

            # Scoring: prefer below and nearby
            # Bonus for bigger prices (main price is usually larger)
            size_bonus = -price_height * 0.3  # Negative because we want lower score

            score = abs(dy) * 0.7 + dx * 0.3 + size_bonus

            if score < best_score:
                best_score = score
                best_idx = i

        if best_idx is not None:
            return (best_idx, price_list[best_idx])

        return None

    def _find_nearby_regular_price(self, sale_price_elem: Dict,
                                   regular_price_list: List[Dict],
                                   used_indices: set) -> Optional[Dict]:
        """
        Find regular price near a sale price.
        Regular prices are typically:
        - Above or beside the sale price
        - Smaller font
        - Within ~100px
        """
        if not regular_price_list:
            return None

        sale_x, sale_y = sale_price_elem['center']
        best_elem = None
        best_dist = float('inf')

        for i, reg_elem in enumerate(regular_price_list):
            if i in used_indices:
                continue

            reg_x, reg_y = reg_elem['center']

            # Calculate distance
            dist = ((sale_x - reg_x)**2 + (sale_y - reg_y)**2)**0.5

            # Must be reasonably close
            if dist > 150:
                continue

            # Regular price should be higher than sale price
            if reg_elem['price_value'] <= sale_price_elem['price_value']:
                continue

            if dist < best_dist:
                best_dist = dist
                best_elem = reg_elem

        if best_elem:
            used_indices.add(regular_price_list.index(best_elem))
            return best_elem

        return None
