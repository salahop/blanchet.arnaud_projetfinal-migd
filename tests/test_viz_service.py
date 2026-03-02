#!/usr/bin/env python3
"""
Integration tests for the visualization service API (src/viz_service.py).

Tests all API endpoints against the running PostgreSQL database.
Skips gracefully if the database is unavailable.

Usage:
    python3 -m pytest test_viz_service.py -v
    python3 -m unittest test_viz_service -v
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.viz_service import app


class _DBTestCase(unittest.TestCase):
    """Base class that skips tests if DB is unavailable."""

    @classmethod
    def setUpClass(cls):
        try:
            app.config["TESTING"] = True
            cls.client = app.test_client()
            # Probe health to check DB availability
            resp = cls.client.get("/api/health")
            data = resp.get_json()
            cls._db_available = resp.status_code == 200 and data.get("database") == "connected"
        except Exception:
            cls._db_available = False
            cls.client = None

    def setUp(self):
        if not self._db_available:
            self.skipTest("PostgreSQL not available")


class TestHealthEndpoint(_DBTestCase):
    """Test /api/health."""

    def test_health_returns_200(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["database"], "connected")


class TestDealsEndpoint(_DBTestCase):
    """Test /api/deals — pagination, filters, field presence."""

    def test_deals_returns_200(self):
        resp = self.client.get("/api/deals?page=1&limit=5")
        self.assertEqual(resp.status_code, 200)

    def test_deals_pagination_structure(self):
        resp = self.client.get("/api/deals?page=1&limit=5")
        data = resp.get_json()
        self.assertIn("deals", data)
        self.assertIn("total", data)
        self.assertIn("page", data)
        self.assertIn("pages", data)
        self.assertEqual(data["page"], 1)
        self.assertLessEqual(len(data["deals"]), 5)

    def test_deals_field_presence(self):
        resp = self.client.get("/api/deals?page=1&limit=1")
        data = resp.get_json()
        if data["deals"]:
            deal = data["deals"][0]
            for field in ("name", "category", "price", "retailer", "discount_pct"):
                self.assertIn(field, deal, f"Missing field: {field}")

    def test_deals_category_filter(self):
        resp = self.client.get("/api/deals?page=1&limit=5&category=Fruits%20et%20l%C3%A9gumes")
        data = resp.get_json()
        for deal in data.get("deals", []):
            self.assertEqual(deal["category"], "Fruits et légumes")

    def test_deals_retailer_filter(self):
        resp = self.client.get("/api/deals?page=1&limit=5&retailer=metro")
        data = resp.get_json()
        for deal in data.get("deals", []):
            self.assertEqual(deal["retailer"], "metro")

    def test_deals_sort_market(self):
        resp = self.client.get("/api/deals?page=1&limit=10&sort=market")
        self.assertEqual(resp.status_code, 200)

    def test_deals_sort_worst(self):
        resp = self.client.get("/api/deals?page=1&limit=10&sort=worst")
        self.assertEqual(resp.status_code, 200)

    def test_deals_unit_price_populated(self):
        """Verify unit_price enrichment is working for at least some deals."""
        resp = self.client.get("/api/deals?page=1&limit=40")
        data = resp.get_json()
        has_unit_price = any(d.get("unit_price") for d in data.get("deals", []))
        self.assertTrue(has_unit_price, "No deals have unit_price — enrichment may be broken")


class TestDealsSearchEndpoint(_DBTestCase):
    """Test /api/deals search parameter."""

    def test_search_filters_results(self):
        resp = self.client.get("/api/deals?page=1&limit=5&search=poulet")
        data = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        for deal in data.get("deals", []):
            name_lower = (deal.get("name") or "").lower()
            comparable = (deal.get("comparable_name") or "").lower()
            self.assertTrue(
                "poulet" in name_lower or "poulet" in comparable,
                f"Search 'poulet' returned unrelated deal: {deal.get('name')}"
            )

    def test_empty_search_returns_all(self):
        resp_all = self.client.get("/api/deals?page=1&limit=5")
        resp_empty = self.client.get("/api/deals?page=1&limit=5&search=")
        self.assertEqual(resp_all.get_json()["total"], resp_empty.get_json()["total"])


class TestDealsStatsEndpoint(_DBTestCase):
    """Test /api/deals/stats."""

    def test_stats_structure(self):
        resp = self.client.get("/api/deals/stats")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("total_deals", data)
        self.assertIn("avg_discount", data)
        self.assertIn("categories", data)
        self.assertIn("retailers", data)


class TestSuggestionsEndpoint(_DBTestCase):
    """Test /api/suggestions autocomplete."""

    def test_suggestions_returns_list(self):
        resp = self.client.get("/api/suggestions?q=pou")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("suggestions", data)
        self.assertIsInstance(data["suggestions"], list)

    def test_suggestions_min_length(self):
        resp = self.client.get("/api/suggestions?q=p")
        data = resp.get_json()
        # Should return empty or very few results for single char
        self.assertIn("suggestions", data)


class TestCompareEndpoint(_DBTestCase):
    """Test /api/compare/<product_name>."""

    def test_compare_known_product(self):
        resp = self.client.get("/api/compare/avocat")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("prices", data)
        self.assertIsInstance(data["prices"], list)

    def test_compare_has_history(self):
        resp = self.client.get("/api/compare/avocat")
        data = resp.get_json()
        self.assertIn("history", data)

    def test_compare_has_related(self):
        resp = self.client.get("/api/compare/avocat")
        data = resp.get_json()
        self.assertIn("related", data)


class TestBasketEndpoint(_DBTestCase):
    """Test /api/basket/compare."""

    def test_basket_compare(self):
        resp = self.client.post(
            "/api/basket/compare",
            data=json.dumps({"items": ["avocat", "banane", "lait"]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("retailers", data)
        self.assertIsInstance(data["retailers"], list)


class TestTrendsEndpoints(_DBTestCase):
    """Test /api/trends/* endpoints."""

    def test_heatmap(self):
        resp = self.client.get("/api/trends/heatmap")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIsInstance(data, list)

    def test_ranking(self):
        resp = self.client.get("/api/trends/ranking")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIsInstance(data, list)

    def test_ranking_with_category(self):
        resp = self.client.get("/api/trends/ranking?category=Boissons")
        self.assertEqual(resp.status_code, 200)

    def test_insights(self):
        resp = self.client.get("/api/trends/insights")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("insights", data)
        self.assertIsInstance(data["insights"], list)


class TestAdminEndpoint(_DBTestCase):
    """Test /api/admin/products."""

    def test_admin_products(self):
        resp = self.client.get("/api/admin/products?page=1&limit=5")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("products", data)
        self.assertIn("total", data)

    def test_admin_search(self):
        resp = self.client.get("/api/admin/products?page=1&limit=5&search=poulet")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertGreaterEqual(data["total"], 0)

    def test_admin_categories(self):
        resp = self.client.get("/api/admin/categories")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIsInstance(data, list)
        self.assertGreater(len(data), 0)


if __name__ == "__main__":
    unittest.main()
