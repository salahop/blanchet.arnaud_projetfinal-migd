#!/usr/bin/env python3
"""
Validation and Post-Processing Service
Validates extracted product data and attempts to fill missing regular prices
"""

import re
from typing import List, Dict, Optional


class ProductValidator:
    """Validates and enhances extracted product data"""

    def __init__(self):
        self.min_price = 0.25
        self.max_price = 200.0
        self.min_savings_percent = 0.05  # 5% minimum savings
        self.max_savings_percent = 0.70  # 70% max savings (very rare)

    def validate_product(self, product: Dict) -> Dict:
        """
        Validate and fix a single product.
        Returns product with validation_status and issues.
        """
        issues = []
        status = "valid"

        # Check required fields
        if not product.get('name'):
            issues.append("missing_name")
            status = "invalid"

        if not product.get('price'):
            issues.append("missing_price")
            status = "invalid"
        elif not self._is_valid_price(product['price']):
            issues.append("invalid_price_range")
            status = "warning"

        # Check regular price if present
        if product.get('regular_price'):
            reg_price = product['regular_price']

            # Regular price must be >= sale price
            if reg_price < product.get('price', 0):
                issues.append("regular_price_lower_than_sale")
                # Fix: swap them (probably a mistake)
                product['price'], product['regular_price'] = reg_price, product['price']
                product['savings'] = product['regular_price'] - product['price']

            # Check if savings make sense
            if product.get('savings'):
                expected_savings = reg_price - product.get('price', 0)
                if abs(expected_savings - product['savings']) > 0.02:
                    issues.append("savings_mismatch")
                    product['savings'] = round(expected_savings, 2)

            # Check savings percentage
            savings_pct = (reg_price - product.get('price', 0)) / reg_price
            if savings_pct < self.min_savings_percent:
                issues.append("suspiciously_low_savings")
                status = "warning"
            elif savings_pct > self.max_savings_percent:
                issues.append("suspiciously_high_savings")
                status = "warning"

        else:
            # Missing regular price
            issues.append("missing_regular_price")
            # This is not always invalid (some promotions don't show regular price)
            # but mark as "incomplete"
            if status == "valid":
                status = "incomplete"

        # Add validation metadata
        product['validation_status'] = status
        product['validation_issues'] = issues

        return product

    def _is_valid_price(self, price: float) -> bool:
        """Check if price is in reasonable range"""
        try:
            price_f = float(price)
            return self.min_price <= price_f <= self.max_price
        except:
            return False

    def infer_missing_regular_price(self, product: Dict, context: Dict = None) -> Dict:
        """
        Attempt to infer missing regular price from raw_text or context.

        Strategies:
        1. Look for "save $X" or "économisez X$" in raw_text
        2. Look for patterns like "was $X" or "reg. X"
        3. Use category averages if available
        """
        if product.get('regular_price'):
            return product  # Already has regular price

        raw_text = product.get('raw_text', '').lower()

        # Strategy 1: Find "save $X" or "économisez X$"
        save_patterns = [
            r'save\s*\$?\s*(\d+\.?\d*)',
            r'économisez\s*\$?\s*(\d+\.?\d*)',
            r'save\s+(\d+\.?\d*)\s*\$',
            r'rabais\s*\$?\s*(\d+\.?\d*)',
        ]

        for pattern in save_patterns:
            match = re.search(pattern, raw_text)
            if match:
                try:
                    savings = float(match.group(1))
                    if 0.10 <= savings <= 50:  # Reasonable savings range
                        regular_price = product.get('price', 0) + savings
                        if regular_price <= self.max_price:
                            product['regular_price'] = round(regular_price, 2)
                            product['savings'] = round(savings, 2)
                            product['inferred_regular_price'] = True
                            product['inference_method'] = 'savings_text'
                            return product
                except:
                    pass

        # Strategy 2: Find "was $X", "reg. X", "cour. X", etc.
        reg_patterns = [
            r'was\s*\$?\s*(\d+\.?\d*)',
            r'reg\.?\s*\$?\s*(\d+\.?\d*)',
            r'rég\.?\s*\$?\s*(\d+\.?\d*)',
            r'réf\.?\s*\$?\s*(\d+\.?\d*)',
            r'cour\.?\s*\$?\s*(\d+\.?\d*)',
            r'avant\s*\$?\s*(\d+\.?\d*)',
            r'prix\s+régulier\s*:?\s*\$?\s*(\d+\.?\d*)',
        ]

        for pattern in reg_patterns:
            match = re.search(pattern, raw_text)
            if match:
                try:
                    regular_price = float(match.group(1))
                    if regular_price > product.get('price', 0) and regular_price <= self.max_price:
                        product['regular_price'] = round(regular_price, 2)
                        product['savings'] = round(regular_price - product.get('price', 0), 2)
                        product['inferred_regular_price'] = True
                        product['inference_method'] = 'regex_match'
                        return product
                except:
                    pass

        # Strategy 3: Look for percentage discount like "40% off"
        percent_patterns = [
            r'(\d+)%\s*off',
            r'rabais\s*(\d+)%',
            r'économie\s*(\d+)%',
        ]

        for pattern in percent_patterns:
            match = re.search(pattern, raw_text)
            if match:
                try:
                    discount_pct = int(match.group(1)) / 100
                    if 0.05 <= discount_pct <= 0.70:
                        # price = regular * (1 - discount)
                        # => regular = price / (1 - discount)
                        regular_price = product.get('price', 0) / (1 - discount_pct)
                        if regular_price <= self.max_price:
                            product['regular_price'] = round(regular_price, 2)
                            product['savings'] = round(regular_price - product.get('price', 0), 2)
                            product['inferred_regular_price'] = True
                            product['inference_method'] = 'percentage_discount'
                            return product
                except:
                    pass

        return product

    def validate_batch(self, products: List[Dict], context: Dict = None) -> List[Dict]:
        """
        Validate and enhance a batch of products.
        Returns validated products with added metadata.
        """
        validated = []

        for product in products:
            # Step 1: Try to infer missing regular price
            product = self.infer_missing_regular_price(product, context)

            # Step 2: Validate
            product = self.validate_product(product)

            validated.append(product)

        return validated

    def get_validation_report(self, products: List[Dict]) -> Dict:
        """
        Generate a validation report for a batch of products.
        """
        total = len(products)
        valid = sum(1 for p in products if p.get('validation_status') == 'valid')
        incomplete = sum(1 for p in products if p.get('validation_status') == 'incomplete')
        warnings = sum(1 for p in products if p.get('validation_status') == 'warning')
        invalid = sum(1 for p in products if p.get('validation_status') == 'invalid')

        with_regular = sum(1 for p in products if p.get('regular_price'))
        inferred_regular = sum(1 for p in products if p.get('inferred_regular_price'))

        # Collect all issues
        all_issues = {}
        for p in products:
            for issue in p.get('validation_issues', []):
                all_issues[issue] = all_issues.get(issue, 0) + 1

        report = {
            'total_products': total,
            'valid': valid,
            'incomplete': incomplete,
            'warnings': warnings,
            'invalid': invalid,
            'with_regular_price': with_regular,
            'inferred_regular_price': inferred_regular,
            'regular_price_capture_rate': round(with_regular / total * 100, 1) if total > 0 else 0,
            'issues_summary': all_issues
        }

        return report
