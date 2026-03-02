#!/usr/bin/env python3
"""
Tests for the database loader (src/load_db.py).

Covers:
- Non-product filtering (_is_non_product)
- File hashing (_file_hash)
- Dimension upsert idempotency (_ensure_retailer, _ensure_date, _ensure_product)

Usage:
    python3 -m pytest test_load_db.py -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.load_db import _is_non_product, _file_hash


class TestIsNonProduct(unittest.TestCase):
    """Test non-product filtering patterns."""

    # --- Non-product entries (loyalty points, contests, coupons) ---

    def test_loyalty_points_valeur(self):
        self.assertTrue(_is_non_product("500000 points valeur de 4000$", 4000))

    def test_loyalty_points_prime(self):
        self.assertTrue(_is_non_product("Jusqu'à 5000 points Moi en prime", 5000))

    def test_contest(self):
        self.assertTrue(_is_non_product("Concours jusqu'au 11 mars", None))

    def test_contest_english(self):
        self.assertTrue(_is_non_product("Contest rules apply", None))

    def test_coupons_appli(self):
        self.assertTrue(_is_non_product("Coupons dans l'appli jusqu'à 750 points", 6.0))

    # --- Generic category descriptions (VLM hallucinations) ---

    def test_produits_de_nettoyage(self):
        self.assertTrue(_is_non_product("Produits de nettoyage", 2.99))

    def test_produits_hygiene(self):
        self.assertTrue(_is_non_product("Produits d'hygiène personnelle", 1.99))

    def test_produits_pour_bebe(self):
        self.assertTrue(_is_non_product("Produits pour bébé", 4.99))

    def test_produits_surgeles_generic(self):
        self.assertTrue(_is_non_product("Produits surgelés", 2.49))

    def test_produits_boulangerie_surgeles(self):
        self.assertTrue(_is_non_product("Produits de boulangerie surgelés", 3.49))

    def test_nourriture_animaux(self):
        self.assertTrue(_is_non_product("Nourriture pour animaux", 5.99))

    def test_legumes_de_saison(self):
        self.assertTrue(_is_non_product("Légumes de saison frais", 1.99))

    def test_fruits_de_saison(self):
        self.assertTrue(_is_non_product("Fruits de saison frais", 0.99))

    def test_viandes_surgelees(self):
        self.assertTrue(_is_non_product("Viandes surgelées", 5.99))

    def test_plats_prepares_surgeles(self):
        self.assertTrue(_is_non_product("Plats préparés surgelés", 3.99))

    # --- Additional Metro page 5 hallucination patterns ---

    def test_conserves_de_legumes(self):
        self.assertTrue(_is_non_product("Conserves de légumes", 1.99))

    def test_jus_de_fruits(self):
        self.assertTrue(_is_non_product("Jus de fruits", 2.49))

    def test_boissons_gazeuses(self):
        self.assertTrue(_is_non_product("Boissons gazeuses", 1.49))

    def test_eau_en_bouteille(self):
        self.assertTrue(_is_non_product("Eau en bouteille", 0.99))

    def test_chips_ou_croustilles(self):
        self.assertTrue(_is_non_product("Chips ou croustilles", 3.49))

    def test_chocolats_ou_bonbons(self):
        self.assertTrue(_is_non_product("Chocolats ou bonbons", 2.99))

    def test_glaces_ou_sorbets(self):
        self.assertTrue(_is_non_product("Glaces ou sorbets", 4.99))

    def test_biscuits_sucres_ou_sales(self):
        self.assertTrue(_is_non_product("Biscuits sucrés ou salés", 3.49))

    def test_epices_et_assaisonnements(self):
        self.assertTrue(_is_non_product("Épices et assaisonnements", 2.99))

    def test_cereales_froides(self):
        self.assertTrue(_is_non_product("Céréales froides", 3.99))

    def test_huile_vegetale(self):
        self.assertTrue(_is_non_product("Huile végétale", 4.99))

    def test_vinaigre(self):
        self.assertTrue(_is_non_product("Vinaigre", 2.49))

    def test_condiments(self):
        self.assertTrue(_is_non_product("Condiments", 1.99))

    def test_sauce_tomate(self):
        self.assertTrue(_is_non_product("Sauce tomate", 1.49))

    def test_soupe_en_conserve(self):
        self.assertTrue(_is_non_product("Soupe en conserve", 1.99))

    def test_fromage_fin(self):
        self.assertTrue(_is_non_product("Fromage fin", 5.99))

    # --- Real products that should NOT match new patterns ---

    def test_real_jus_del_monte(self):
        self.assertFalse(_is_non_product("Jus de fruits Del Monte", 2.99))

    def test_real_sauce_tomate_heinz(self):
        self.assertFalse(_is_non_product("Sauce tomate Heinz", 3.49))

    def test_real_cereales_kelloggs(self):
        self.assertFalse(_is_non_product("Céréales Kellogg's", 4.99))

    def test_real_vinaigre_balsamique(self):
        self.assertFalse(_is_non_product("Vinaigre balsamique de Modène", 5.99))

    def test_real_huile_olive(self):
        self.assertFalse(_is_non_product("Huile d'olive extra vierge Bertolli", 8.99))

    # --- Price ceiling ---

    def test_price_above_ceiling(self):
        self.assertTrue(_is_non_product("Widget", 600))

    def test_price_at_ceiling(self):
        self.assertFalse(_is_non_product("Widget", 500))

    def test_price_below_ceiling(self):
        self.assertFalse(_is_non_product("Boeuf Wagyu", 149.99))

    # --- Real products (should NOT be filtered) ---

    def test_real_product_chicken(self):
        self.assertFalse(_is_non_product("Poulet entier frais", 8.99))

    def test_real_product_cheese(self):
        self.assertFalse(_is_non_product("Produit de fromage à la crème Philadelphia", 4.99))

    def test_real_product_frozen_brand(self):
        self.assertFalse(_is_non_product("Produits surgelés Irrésistible", 3.99))

    def test_real_product_seafood(self):
        self.assertFalse(_is_non_product("Produits de la pêche à saveur de crabe Compliments", 10.99))

    def test_real_product_oral_care(self):
        self.assertFalse(_is_non_product("Produits de soins buccaux Colgate", 3.00))

    def test_real_product_charcuterie(self):
        self.assertFalse(_is_non_product("Produits de charcuterie Mère Michel", 2.71))

    def test_real_product_no_price(self):
        self.assertFalse(_is_non_product("Avocat", None))

    def test_real_product_zero_price(self):
        self.assertFalse(_is_non_product("Banane", 0))


class TestFileHash(unittest.TestCase):
    """Test file hash computation."""

    def test_hash_deterministic(self):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            f.write(b'{"test": true}')
            path = Path(f.name)
        try:
            h1 = _file_hash(path)
            h2 = _file_hash(path)
            self.assertEqual(h1, h2)
        finally:
            path.unlink()

    def test_hash_length(self):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            f.write(b'{"test": true}')
            path = Path(f.name)
        try:
            h = _file_hash(path)
            self.assertEqual(len(h), 64)  # SHA-256 hex digest
        finally:
            path.unlink()

    def test_hash_changes_with_content(self):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            f.write(b'{"version": 1}')
            path = Path(f.name)
        try:
            h1 = _file_hash(path)
            path.write_bytes(b'{"version": 2}')
            h2 = _file_hash(path)
            self.assertNotEqual(h1, h2)
        finally:
            path.unlink()


class TestDatabaseFunctions(unittest.TestCase):
    """Test DB dimension upserts (requires running PostgreSQL)."""

    @classmethod
    def setUpClass(cls):
        try:
            from src.load_db import get_connection, create_schema
            cls.conn = get_connection()
            create_schema(cls.conn)
            cls._db_available = True
        except Exception:
            cls._db_available = False

    def setUp(self):
        if not self._db_available:
            self.skipTest("PostgreSQL not available")

    @classmethod
    def tearDownClass(cls):
        if cls._db_available and cls.conn:
            cls.conn.close()

    def test_ensure_retailer_idempotent(self):
        from src.load_db import _ensure_retailer
        cache = {}
        id1 = _ensure_retailer(self.conn.cursor(), "test_retailer_xyz", cache)
        id2 = _ensure_retailer(self.conn.cursor(), "test_retailer_xyz", cache)
        self.assertEqual(id1, id2)
        self.assertIsInstance(id1, int)
        self.conn.rollback()

    def test_ensure_date_idempotent(self):
        from src.load_db import _ensure_date
        cache = {}
        id1 = _ensure_date(self.conn.cursor(), "20260101", cache)
        id2 = _ensure_date(self.conn.cursor(), "20260101", cache)
        self.assertEqual(id1, id2)
        self.assertIsInstance(id1, int)
        self.conn.rollback()

    def test_ensure_product_idempotent(self):
        from src.load_db import _ensure_product
        cache = {}
        id1 = _ensure_product(self.conn.cursor(), "test_product_xyz", "Autre", cache)
        id2 = _ensure_product(self.conn.cursor(), "test_product_xyz", "Autre", cache)
        self.assertEqual(id1, id2)
        self.assertIsInstance(id1, int)
        self.conn.rollback()


if __name__ == "__main__":
    unittest.main()
