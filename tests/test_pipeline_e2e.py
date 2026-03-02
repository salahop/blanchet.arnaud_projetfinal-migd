#!/usr/bin/env python3
"""
End-to-end pipeline tests — verify extraction, normalization, and DB loading.

Uses pre-extracted cached data (no API calls). Tests the full data path from
extracted JSON through normalization to the database and web API.

Usage:
    python3 -m pytest test_pipeline_e2e.py -v
    python3 -m unittest test_pipeline_e2e -v
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "data" / "output"
NORMALIZED_DIR = BASE_DIR / "data" / "normalized_output"

# Use adonis_20260212 as the reference flyer (ground truth exists)
REFERENCE_RETAILER = "adonis"
REFERENCE_DATE = "20260212"
REFERENCE_FILE = OUTPUT_DIR / f"{REFERENCE_RETAILER}_{REFERENCE_DATE}.json"
REFERENCE_NORM = NORMALIZED_DIR / f"{REFERENCE_RETAILER}_{REFERENCE_DATE}_normalized.json"


class TestExtractionOutput(unittest.TestCase):
    """Verify extraction output format and completeness."""

    @classmethod
    def setUpClass(cls):
        if not REFERENCE_FILE.exists():
            cls._data = None
            return
        cls._data = json.loads(REFERENCE_FILE.read_text(encoding="utf-8"))

    def setUp(self):
        if self._data is None:
            self.skipTest(f"Reference file not found: {REFERENCE_FILE}")

    def test_top_level_fields(self):
        for field in ("retailer", "date", "total_pages", "products"):
            self.assertIn(field, self._data, f"Missing top-level field: {field}")

    def test_retailer_matches(self):
        self.assertEqual(self._data["retailer"], REFERENCE_RETAILER)

    def test_date_matches(self):
        self.assertEqual(self._data["date"], REFERENCE_DATE)

    def test_has_products(self):
        self.assertGreater(len(self._data["products"]), 0)

    def test_product_has_name(self):
        for p in self._data["products"]:
            self.assertIn("name", p)
            self.assertTrue(p["name"], f"Empty product name on page {p.get('page')}")

    def test_product_has_price(self):
        """Most products should have a price."""
        with_price = sum(1 for p in self._data["products"] if p.get("price") is not None)
        total = len(self._data["products"])
        self.assertGreater(with_price / total, 0.8, f"Only {with_price}/{total} products have prices")


class TestNormalizationOutput(unittest.TestCase):
    """Verify normalization output format."""

    @classmethod
    def setUpClass(cls):
        if not REFERENCE_NORM.exists():
            cls._data = None
            return
        cls._data = json.loads(REFERENCE_NORM.read_text(encoding="utf-8"))

    def setUp(self):
        if self._data is None:
            self.skipTest(f"Normalized file not found: {REFERENCE_NORM}")

    def test_has_normalization_marker(self):
        self.assertTrue(self._data.get("_normalization_completed"))

    def test_normalized_fields_present(self):
        required = ("name", "normalized_name", "comparable_name", "category", "price")
        for p in self._data["products"][:20]:  # Spot check first 20
            for field in required:
                self.assertIn(field, p, f"Missing normalized field '{field}' in: {p.get('name')}")

    def test_comparable_name_is_lowercase(self):
        for p in self._data["products"]:
            cn = p.get("comparable_name", "")
            self.assertEqual(cn, cn.lower(), f"comparable_name not lowercase: {cn}")

    def test_categories_are_valid(self):
        valid_categories = {
            "Fruits et légumes", "Viandes et volailles", "Poissons et fruits de mer",
            "Produits laitiers et oeufs", "Boulangerie et pâtisserie",
            "Charcuterie et fromages", "Fromages et charcuterie",
            "Surgelés", "Conserves et prêt-à-manger",
            "Pâtes, riz et céréales", "Condiments et sauces",
            "Collations et confiseries", "Boissons", "Produits ménagers",
            "Soins personnels et santé", "Animaux", "Autre",
        }
        for p in self._data["products"]:
            self.assertIn(
                p.get("category"), valid_categories,
                f"Invalid category '{p.get('category')}' for: {p.get('name')}"
            )

    def test_no_empty_normalized_names(self):
        for p in self._data["products"]:
            self.assertTrue(
                p.get("normalized_name"),
                f"Empty normalized_name for: {p.get('name')}"
            )

    def test_unit_prices_populated(self):
        """Most products with quantity should have unit prices."""
        with_qty = [p for p in self._data["products"] if p.get("quantity")]
        if not with_qty:
            self.skipTest("No products with quantity")
        with_unit = sum(1 for p in with_qty if p.get("unit_price") is not None)
        ratio = with_unit / len(with_qty)
        self.assertGreater(ratio, 0.7, f"Only {with_unit}/{len(with_qty)} products with quantity have unit_price")


class TestNormalizationCoverage(unittest.TestCase):
    """Verify all flyers have been normalized."""

    def test_all_outputs_have_normalized(self):
        output_files = sorted(OUTPUT_DIR.glob("*_*.json"))
        if not output_files:
            self.skipTest("No extraction output files found")

        missing = []
        for of in output_files:
            norm = NORMALIZED_DIR / of.name.replace(".json", "_normalized.json")
            if not norm.exists():
                missing.append(of.name)

        self.assertEqual(
            len(missing), 0,
            f"{len(missing)} flyers missing normalization: {missing[:5]}"
        )


class TestDatabaseIntegration(unittest.TestCase):
    """Verify data appears in the database via the web API."""

    @classmethod
    def setUpClass(cls):
        try:
            from src.viz_service import app
            app.config["TESTING"] = True
            cls.client = app.test_client()
            resp = cls.client.get("/api/health")
            cls._db_available = resp.status_code == 200
        except Exception:
            cls._db_available = False
            cls.client = None

    def setUp(self):
        if not self._db_available:
            self.skipTest("PostgreSQL not available")

    def test_reference_retailer_in_deals(self):
        resp = self.client.get(f"/api/deals?page=1&limit=5&retailer={REFERENCE_RETAILER}")
        data = resp.get_json()
        self.assertGreater(data["total"], 0, f"No deals found for {REFERENCE_RETAILER}")

    def test_admin_has_products(self):
        resp = self.client.get(f"/api/admin/products?page=1&limit=5&retailer={REFERENCE_RETAILER}")
        data = resp.get_json()
        self.assertGreater(data["total"], 0, f"No products in DB for {REFERENCE_RETAILER}")

    def test_compare_known_product(self):
        """Avocat should exist across multiple retailers."""
        resp = self.client.get("/api/compare/avocat")
        data = resp.get_json()
        self.assertGreater(len(data.get("prices", [])), 0, "No prices found for avocat")

    def test_search_returns_results(self):
        resp = self.client.get("/api/deals?page=1&limit=5&search=avocat")
        data = resp.get_json()
        self.assertEqual(resp.status_code, 200)


class TestCrossRetailerConsistency(unittest.TestCase):
    """Verify cross-retailer product matching works."""

    @classmethod
    def setUpClass(cls):
        cls._norm_files = sorted(NORMALIZED_DIR.glob("*_normalized.json"))
        if not cls._norm_files:
            cls._comparable_counts = {}
            return

        # Count comparable_names across retailers
        retailer_names = {}
        for f in cls._norm_files:
            data = json.loads(f.read_text(encoding="utf-8"))
            retailer = data.get("retailer", "")
            for p in data.get("products", []):
                cn = p.get("comparable_name", "")
                if cn:
                    if cn not in retailer_names:
                        retailer_names[cn] = set()
                    retailer_names[cn].add(retailer)

        cls._comparable_counts = {k: len(v) for k, v in retailer_names.items()}

    def test_has_cross_retailer_matches(self):
        if not self._comparable_counts:
            self.skipTest("No normalized files found")
        multi_retailer = sum(1 for c in self._comparable_counts.values() if c >= 3)
        self.assertGreater(multi_retailer, 100, f"Only {multi_retailer} products at 3+ retailers")

    def test_has_all_retailer_matches(self):
        if not self._comparable_counts:
            self.skipTest("No normalized files found")
        all_six = sum(1 for c in self._comparable_counts.values() if c >= 6)
        self.assertGreater(all_six, 50, f"Only {all_six} products at all 6 retailers")


if __name__ == "__main__":
    unittest.main()
