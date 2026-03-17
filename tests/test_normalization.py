#!/usr/bin/env python3
"""
Unit tests for the normalization pipeline's critical functions.

Tests cover: French singularization, weight/volume parsing, unit price computation,
comparable name generation, brand stripping, and fuzzy grouping blacklist.

Usage:
    python3 -m pytest test_normalization.py -v
    python3 test_normalization.py  # standalone
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
from normalize_outputs import (
    make_comparable, strip_accents, CONFUSABLE_BLACKLIST,
    singularize_french, singularize_product_name,
    parse_weight_kg, parse_volume_litre, compute_unit_price,
    strip_brands_from_name, degeneralize_name, classify_unit,
    flag_unit_price_anomalies, flag_cross_retailer_anomalies,
    fix_quantity_mismatches,
    compute_quantity_stats, compute_regular_price_stats,
)


class TestSingularizeFrench(unittest.TestCase):
    """Test French singularization rules."""

    def test_regular_s_removal(self):
        self.assertEqual(singularize_french("avocats"), "avocat")
        self.assertEqual(singularize_french("citrons"), "citron")
        self.assertEqual(singularize_french("produits"), "produit")

    def test_eaux_to_eau(self):
        self.assertEqual(singularize_french("gâteaux"), "gâteau")
        self.assertEqual(singularize_french("morceaux"), "morceau")
        self.assertEqual(singularize_french("couteaux"), "couteau")

    def test_aux_to_al(self):
        self.assertEqual(singularize_french("journaux"), "journal")
        self.assertEqual(singularize_french("animaux"), "animal")

    def test_aux_exceptions(self):
        self.assertEqual(singularize_french("noyaux"), "noyaux")
        self.assertEqual(singularize_french("taux"), "taux")

    def test_es_to_e(self):
        self.assertEqual(singularize_french("oranges"), "orange")
        self.assertEqual(singularize_french("tomates"), "tomate")
        self.assertEqual(singularize_french("pommes"), "pomme")

    def test_invariable_words(self):
        self.assertEqual(singularize_french("ananas"), "ananas")
        self.assertEqual(singularize_french("mais"), "mais")
        self.assertEqual(singularize_french("radis"), "radis")
        self.assertEqual(singularize_french("noix"), "noix")
        self.assertEqual(singularize_french("riz"), "riz")
        self.assertEqual(singularize_french("brebis"), "brebis")

    def test_inherently_plural(self):
        self.assertEqual(singularize_french("pâtes"), "pâtes")
        self.assertEqual(singularize_french("lentilles"), "lentilles")
        self.assertEqual(singularize_french("épinards"), "épinards")
        self.assertEqual(singularize_french("frites"), "frites")
        self.assertEqual(singularize_french("céréales"), "céréales")

    def test_double_s_preserved(self):
        # Words ending in -ss should NOT have s removed
        self.assertEqual(singularize_french("express"), "express")

    def test_short_words_unchanged(self):
        self.assertEqual(singularize_french("os"), "os")
        self.assertEqual(singularize_french(""), "")
        self.assertEqual(singularize_french("a"), "a")

    def test_product_name_singularization(self):
        """Singularize only the last word of compound names."""
        # "Gala" doesn't match any plural pattern → unchanged
        self.assertEqual(singularize_product_name("Pommes Gala"), "Pommes Gala")
        self.assertEqual(singularize_product_name("Jus d'oranges"), "Jus d'orange")
        self.assertEqual(singularize_product_name(""), "")


class TestParseWeightKg(unittest.TestCase):
    """Test weight parsing and conversion to kg."""

    def test_kilograms(self):
        self.assertAlmostEqual(parse_weight_kg("1kg"), 1.0)
        self.assertAlmostEqual(parse_weight_kg("2.5 kg"), 2.5)
        self.assertAlmostEqual(parse_weight_kg("0.5kg"), 0.5)

    def test_grams(self):
        self.assertAlmostEqual(parse_weight_kg("500g"), 0.5)
        self.assertAlmostEqual(parse_weight_kg("227 g"), 0.227)
        self.assertAlmostEqual(parse_weight_kg("100g"), 0.1)

    def test_pounds(self):
        self.assertAlmostEqual(parse_weight_kg("1lb"), 0.453592, places=4)
        self.assertAlmostEqual(parse_weight_kg("2 lbs"), 0.453592 * 2, places=4)

    def test_ounces(self):
        self.assertAlmostEqual(parse_weight_kg("16oz"), 0.0283495 * 16, places=4)

    def test_multipliers(self):
        self.assertAlmostEqual(parse_weight_kg("2x700g"), 1.4)
        self.assertAlmostEqual(parse_weight_kg("3 x 500 g"), 1.5)

    def test_commas_as_decimal(self):
        self.assertAlmostEqual(parse_weight_kg("1,5kg"), 1.5)

    def test_non_weight(self):
        self.assertIsNone(parse_weight_kg("6 unités"))
        self.assertIsNone(parse_weight_kg(""))
        self.assertIsNone(parse_weight_kg(None))
        self.assertIsNone(parse_weight_kg("500ml"))

    def test_uppercase(self):
        # Current implementation lowercases, so "500G" → "500g" → 0.5
        self.assertAlmostEqual(parse_weight_kg("500G"), 0.5)


class TestParseVolumeLitre(unittest.TestCase):
    """Test volume parsing and conversion to litres."""

    def test_litres(self):
        self.assertAlmostEqual(parse_volume_litre("1l"), 1.0)
        self.assertAlmostEqual(parse_volume_litre("2 L"), 2.0)
        self.assertAlmostEqual(parse_volume_litre("1.5 litre"), 1.5)

    def test_millilitres(self):
        self.assertAlmostEqual(parse_volume_litre("500ml"), 0.5)
        self.assertAlmostEqual(parse_volume_litre("355 ml"), 0.355)

    def test_multipliers(self):
        self.assertAlmostEqual(parse_volume_litre("12x355ml"), 12 * 0.355)
        self.assertAlmostEqual(parse_volume_litre("6 x 500 ml"), 3.0)

    def test_non_volume(self):
        self.assertIsNone(parse_volume_litre("500g"))
        self.assertIsNone(parse_volume_litre(""))
        self.assertIsNone(parse_volume_litre(None))
        self.assertIsNone(parse_volume_litre("6 unités"))


class TestComputeUnitPrice(unittest.TestCase):
    """Test unit price computation."""

    def test_weight_based(self):
        product = {'price': 5.99, 'quantity': '500g'}
        up, ut = compute_unit_price(product)
        self.assertEqual(ut, '$/kg')
        self.assertAlmostEqual(up, 5.99 / 0.5, places=2)

    def test_volume_based(self):
        product = {'price': 3.99, 'quantity': '1l'}
        up, ut = compute_unit_price(product)
        self.assertEqual(ut, '$/L')
        self.assertAlmostEqual(up, 3.99, places=2)

    def test_count_based(self):
        product = {'price': 2.99, 'quantity': 'unité'}
        up, ut = compute_unit_price(product)
        self.assertEqual(ut, '$/unit')
        self.assertAlmostEqual(up, 2.99, places=2)

    def test_multi_unit_count(self):
        """5 unité at $2.99 should give $0.60/unit."""
        product = {'price': 2.99, 'quantity': '5 unité'}
        up, ut = compute_unit_price(product)
        self.assertEqual(ut, '$/unit')
        self.assertAlmostEqual(up, 0.60, places=2)

    def test_no_price(self):
        product = {'price': None, 'quantity': '500g'}
        up, ut = compute_unit_price(product)
        self.assertIsNone(up)
        self.assertIsNone(ut)

    def test_zero_price(self):
        product = {'price': 0, 'quantity': '500g'}
        up, ut = compute_unit_price(product)
        self.assertIsNone(up)


class TestMakeComparable(unittest.TestCase):
    """Test comparable name generation."""

    def test_accent_stripping(self):
        result = make_comparable("Crème glacée")
        self.assertEqual(result, "creme glacee")

    def test_lowercase(self):
        result = make_comparable("POULET HACHÉ")
        self.assertEqual(result, result.lower())

    def test_ligature_normalization(self):
        result = make_comparable("Bœuf")
        self.assertEqual(result, "boeuf")

    def test_fancy_quote_normalization(self):
        # Lay's is a brand — gets stripped, leaving empty → falls back to original
        result = make_comparable("Lay\u2019s")
        self.assertTrue(len(result) > 0)

    def test_empty_fallback(self):
        """If stripping removes everything, original should be kept."""
        result = make_comparable("Bio")
        self.assertTrue(len(result) > 0)

    def test_root_extraction_single(self):
        """Products reduce to their root word (taxonomy level)."""
        self.assertEqual(make_comparable("Poulet désossé biologique"), "poulet")
        self.assertEqual(make_comparable("Yogourt grec 2%"), "yogourt")
        self.assertEqual(make_comparable("Fromage cheddar vieilli"), "fromage")

    def test_root_extraction_compound(self):
        """Compound products keep their multi-word identity."""
        self.assertEqual(make_comparable("Beurre d'arachide crémeux"), "beurre d'arachide")
        self.assertEqual(make_comparable("Pomme de terre rouge"), "pomme de terre")
        self.assertEqual(make_comparable("Crème glacée vanille"), "creme glacee")

    def test_compound_beats_single(self):
        """Compound match takes priority over single root word."""
        # "boeuf hache" is a compound, not just "boeuf"
        self.assertEqual(make_comparable("Boeuf haché mi-maigre"), "boeuf hache")


class TestStripBrands(unittest.TestCase):
    """Test brand stripping from normalized names."""

    def test_strip_manufacturer_brand(self):
        # Liberté is now a kept brand (yogurt brand), test with a pure manufacturer brand
        result = strip_brands_from_name("Détergent Tide")
        self.assertNotIn("Tide", result)
        self.assertIn("Détergent", result)

    def test_keep_product_brands(self):
        """Brands that ARE the product should not be stripped."""
        self.assertIn("Pepsi", strip_brands_from_name("Pepsi"))
        self.assertIn("Nutella", strip_brands_from_name("Nutella"))
        self.assertIn("Oreo", strip_brands_from_name("Biscuit Oreo"))
        self.assertIn("Cheerios", strip_brands_from_name("Céréale Cheerios"))

    def test_empty_input(self):
        self.assertEqual(strip_brands_from_name(""), "")
        self.assertIsNone(strip_brands_from_name(None))

    def test_full_brand_kept(self):
        """If stripping would remove everything, original kept."""
        result = strip_brands_from_name("Kraft")
        # "Kraft" is a brand to strip, but stripping it leaves empty → keep original
        self.assertTrue(len(result) > 0)

    def test_multiple_brands(self):
        result = strip_brands_from_name("Soupe Campbell's Habitant")
        self.assertIn("Soupe", result)
        self.assertNotIn("Campbell", result)


class TestClassifyUnit(unittest.TestCase):
    """Test quantity unit classification."""

    def test_weight(self):
        self.assertEqual(classify_unit("500g"), "weight")
        self.assertEqual(classify_unit("1 kg"), "weight")
        self.assertEqual(classify_unit("1lb"), "weight")
        self.assertEqual(classify_unit("16 oz"), "weight")

    def test_volume(self):
        self.assertEqual(classify_unit("500ml"), "volume")
        self.assertEqual(classify_unit("1 l"), "volume")
        self.assertEqual(classify_unit("2 litres"), "volume")

    def test_count(self):
        self.assertEqual(classify_unit("6 unités"), "count")
        self.assertEqual(classify_unit("unité"), "count")
        self.assertEqual(classify_unit("12 sachets"), "count")

    def test_unknown(self):
        self.assertEqual(classify_unit(""), "unknown")
        self.assertEqual(classify_unit(None), "unknown")


class TestDegeneralize(unittest.TestCase):
    """Test de-generalization of over-generic names."""

    def test_soupe_tomate(self):
        result = degeneralize_name("Soupe", "Soupe tomate Campbell's", "soupe")
        self.assertIn("tomate", result.lower())

    def test_lait_2pct(self):
        result = degeneralize_name("Lait", "Lait Natrel 2%", "lait")
        self.assertIn("2%", result)

    def test_croustille_brand(self):
        result = degeneralize_name("Croustille", "Croustille Doritos", "croustille")
        self.assertIn("Doritos", result)

    def test_no_match_unchanged(self):
        result = degeneralize_name("Poulet", "Poulet entier", "poulet")
        self.assertEqual(result, "Poulet")  # No rule for "poulet"

    def test_already_specific(self):
        """If subtype is already in the name, don't duplicate."""
        result = degeneralize_name("Soupe tomate", "Soupe tomate Campbell's", "soupe")
        # Should not add "tomate" again
        self.assertEqual(result.lower().count("tomate"), 1)


class TestConfusableBlacklist(unittest.TestCase):
    """Test that confusable pairs are correctly blocked."""

    def test_cat_dog_blacklisted(self):
        self.assertIn(
            frozenset(("nourriture pour chien", "nourriture pour chat")),
            CONFUSABLE_BLACKLIST
        )

    def test_chicken_parts_blacklisted(self):
        self.assertIn(
            frozenset(("filet de poulet", "aile de poulet")),
            CONFUSABLE_BLACKLIST
        )
        self.assertIn(
            frozenset(("cuisse de poulet", "saucisse de poulet")),
            CONFUSABLE_BLACKLIST
        )

    def test_potato_varieties_blacklisted(self):
        self.assertIn(
            frozenset(("pomme de terre rouge", "pomme de terre russet")),
            CONFUSABLE_BLACKLIST
        )

    def test_radis_raisin_blacklisted(self):
        self.assertIn(
            frozenset(("radis rouge", "raisin rouge")),
            CONFUSABLE_BLACKLIST
        )


class TestStripAccents(unittest.TestCase):
    """Test accent stripping utility."""

    def test_french_accents(self):
        self.assertEqual(strip_accents("crème"), "creme")
        self.assertEqual(strip_accents("éducation"), "education")
        self.assertEqual(strip_accents("français"), "francais")
        self.assertEqual(strip_accents("Noël"), "Noel")

    def test_no_accents(self):
        self.assertEqual(strip_accents("hello"), "hello")
        self.assertEqual(strip_accents(""), "")


class TestSlashQuantityParsing(unittest.TestCase):
    """Test that slash-separated variant sizes are handled correctly."""

    def test_slash_weight_takes_max(self):
        self.assertAlmostEqual(parse_weight_kg("637/850 g"), 0.85, places=3)

    def test_slash_weight_compact(self):
        self.assertAlmostEqual(parse_weight_kg("690/700g"), 0.70, places=3)

    def test_slash_volume_takes_max(self):
        self.assertAlmostEqual(parse_volume_litre("750/890 mL"), 0.89, places=3)

    def test_multiplier_still_works(self):
        self.assertAlmostEqual(parse_weight_kg("2x700g"), 1.4, places=3)

    def test_dash_range_still_works(self):
        self.assertAlmostEqual(parse_weight_kg("637-907 g"), 0.907, places=3)

    def test_slash_unit_price_realistic(self):
        p = {'price': 6.99, 'quantity': '637/850 g'}
        up, ut = compute_unit_price(p)
        self.assertEqual(ut, '$/kg')
        self.assertGreater(up, 5.0)
        self.assertLess(up, 15.0)

    def test_slash_pack_volume(self):
        """48/355 ml = 48 packs × 355ml = 17.04 L (not variant 355ml)."""
        self.assertAlmostEqual(parse_volume_litre("48/355 ml"), 17.04, places=2)
        self.assertAlmostEqual(parse_volume_litre("48/355ml"), 17.04, places=2)

    def test_slash_pack_weight(self):
        """6/54 g = 6 packs × 54g = 324g = 0.324 kg (not variant 54g)."""
        self.assertAlmostEqual(parse_weight_kg("6/54 g"), 0.324, places=3)
        self.assertAlmostEqual(parse_weight_kg("6/54g"), 0.324, places=3)

    def test_slash_pack_unit_price(self):
        """Molson Export 48/355 ml at $70.49 should be ~$4.14/L, not $198/L."""
        p = {'price': 70.49, 'quantity': '48/355 ml'}
        up, ut = compute_unit_price(p)
        self.assertEqual(ut, '$/L')
        self.assertAlmostEqual(up, 4.14, places=1)


class TestUnitPricePlausibility(unittest.TestCase):
    """Test per-category unit price plausibility checking."""

    def test_normal_fruit_not_flagged(self):
        products = [{'category': 'Fruits et légumes', 'unit_price': 5.0, 'unit_type': '$/kg'}]
        n = flag_unit_price_anomalies(products)
        self.assertEqual(n, 0)
        self.assertNotIn('_anomaly_flags', products[0])

    def test_absurd_low_fruit_flagged(self):
        products = [{'category': 'Fruits et légumes', 'unit_price': 0.01, 'unit_type': '$/kg'}]
        n = flag_unit_price_anomalies(products)
        self.assertEqual(n, 1)
        self.assertIn('implausible_unit_price_low', products[0]['_anomaly_flags'])

    def test_absurd_high_fruit_flagged(self):
        products = [{'category': 'Fruits et légumes', 'unit_price': 500.0, 'unit_type': '$/kg'}]
        n = flag_unit_price_anomalies(products)
        self.assertEqual(n, 1)
        self.assertIn('implausible_unit_price_high', products[0]['_anomaly_flags'])

    def test_no_unit_price_skipped(self):
        products = [{'category': 'Fruits et légumes', 'unit_price': None, 'unit_type': None}]
        n = flag_unit_price_anomalies(products)
        self.assertEqual(n, 0)


class TestCrossRetailerAnomalies(unittest.TestCase):
    """Test cross-retailer outlier detection."""

    def test_normal_spread_not_flagged(self):
        products = [
            {'comparable_name': 'avocat', 'date': '20260101', 'unit_type': '$/unit', 'unit_price': 5.0},
            {'comparable_name': 'avocat', 'date': '20260101', 'unit_type': '$/unit', 'unit_price': 6.0},
        ]
        n = flag_cross_retailer_anomalies(products)
        self.assertEqual(n, 0)

    def test_outlier_flagged(self):
        products = [
            {'comparable_name': 'avocat', 'date': '20260101', 'unit_type': '$/unit', 'unit_price': 5.0},
            {'comparable_name': 'avocat', 'date': '20260101', 'unit_type': '$/unit', 'unit_price': 6.0},
            {'comparable_name': 'avocat', 'date': '20260101', 'unit_type': '$/unit', 'unit_price': 100.0},
        ]
        n = flag_cross_retailer_anomalies(products)
        self.assertGreater(n, 0)
        flagged = [p for p in products if p.get('_anomaly_flags')]
        self.assertEqual(flagged[0]['unit_price'], 100.0)

    def test_single_item_not_flagged(self):
        products = [
            {'comparable_name': 'avocat', 'date': '20260101', 'unit_type': '$/unit', 'unit_price': 100.0},
        ]
        n = flag_cross_retailer_anomalies(products)
        self.assertEqual(n, 0)


class TestQuantityMismatches(unittest.TestCase):
    """Test quantity correction and flagging for likely multi-packs."""

    def test_avocado_pattern_corrected(self):
        """Adonis and Super C avocats with reg_price should be CORRECTED to 5 unité."""
        products = [
            {'comparable_name': 'avocat', 'date': '20260226', 'unit_type': '$/unit',
             'price': 2.99, 'regular_price': 5.99, 'quantity': 'unité', 'retailer': 'adonis'},
            {'comparable_name': 'avocat', 'date': '20260226', 'unit_type': '$/unit',
             'price': 2.88, 'regular_price': 3.89, 'quantity': '5 unité', 'retailer': 'maxi'},
            {'comparable_name': 'avocat', 'date': '20260226', 'unit_type': '$/unit',
             'price': 4.99, 'regular_price': 6.99, 'quantity': 'unité', 'retailer': 'superc'},
        ]
        n_corrected, n_flagged = fix_quantity_mismatches(products)
        self.assertGreater(n_corrected, 0)
        # Adonis should be corrected (has reg_price)
        self.assertEqual(products[0]['quantity'], '5 unité')
        self.assertIn('_quantity_corrected', products[0])
        self.assertAlmostEqual(products[0]['unit_price'], 2.99 / 5, places=2)
        # Super C should be corrected (has reg_price)
        self.assertEqual(products[2]['quantity'], '5 unité')
        self.assertIn('_quantity_corrected', products[2])
        # Maxi (already multi-pack) should be unchanged
        self.assertEqual(products[1]['quantity'], '5 unité')
        self.assertNotIn('_quantity_corrected', products[1])

    def test_flagged_without_reg_price(self):
        """Without reg_price, suspicious products are flagged, not corrected."""
        products = [
            {'comparable_name': 'avocat', 'date': '20260226', 'unit_type': '$/unit',
             'price': 2.99, 'quantity': 'unité', 'retailer': 'adonis'},
            {'comparable_name': 'avocat', 'date': '20260226', 'unit_type': '$/unit',
             'price': 2.88, 'quantity': '5 unité', 'retailer': 'maxi'},
        ]
        n_corrected, n_flagged = fix_quantity_mismatches(products)
        self.assertEqual(n_corrected, 0)
        self.assertGreater(n_flagged, 0)
        self.assertNotIn('_quantity_corrected', products[0])
        adonis_flags = products[0].get('_anomaly_flags', [])
        self.assertTrue(any('likely_multipack' in f for f in adonis_flags))

    def test_all_single_unit_not_touched(self):
        products = [
            {'comparable_name': 'pomme', 'date': '20260226', 'unit_type': '$/unit',
             'price': 1.50, 'quantity': 'unité', 'retailer': 'a'},
            {'comparable_name': 'pomme', 'date': '20260226', 'unit_type': '$/unit',
             'price': 1.80, 'quantity': 'unité', 'retailer': 'b'},
        ]
        n_corrected, n_flagged = fix_quantity_mismatches(products)
        self.assertEqual(n_corrected, 0)
        self.assertEqual(n_flagged, 0)

    def test_multipack_itself_not_touched(self):
        products = [
            {'comparable_name': 'avocat', 'date': '20260226', 'unit_type': '$/unit',
             'price': 2.88, 'quantity': '5 unité', 'retailer': 'maxi'},
            {'comparable_name': 'avocat', 'date': '20260226', 'unit_type': '$/unit',
             'price': 4.50, 'quantity': '5 unité', 'retailer': 'provigo'},
        ]
        n_corrected, n_flagged = fix_quantity_mismatches(products)
        self.assertEqual(n_corrected, 0)
        self.assertEqual(n_flagged, 0)


class TestComparableWithBrands(unittest.TestCase):
    """Test that make_comparable extracts root product types, stripping brands."""

    def test_detergent_tide(self):
        # Brand stripped, compound match: "detergent a lessive"
        result = make_comparable("Détergent à lessive liquide Tide")
        self.assertEqual(result, "detergent a lessive")

    def test_fromage_saputo(self):
        # Brand stripped, root match: "fromage"
        result = make_comparable("Fromage mozzarella râpé Saputo")
        self.assertEqual(result, "fromage")

    def test_cafe_maxwell(self):
        # Brand stripped, root match: "cafe"
        result = make_comparable("Café moulu Maxwell House")
        self.assertEqual(result, "cafe")

    def test_soupe_campbells(self):
        # Brand stripped, root match: "soupe"
        result = make_comparable("Soupe poulet et nouille Campbell's")
        self.assertEqual(result, "soupe")

    def test_yogourt_liberte(self):
        # Kept brand also stripped from comparable, root match: "yogourt"
        result = make_comparable("Yogourt grec Liberté")
        self.assertEqual(result, "yogourt")

    def test_cereale_cheerios(self):
        # Kept brand stripped, root match: "cereale"
        result = make_comparable("Céréale Cheerios")
        self.assertEqual(result, "cereale")

    def test_pepsi_alone(self):
        # Pepsi is a root product (kept as product name)
        result = make_comparable("Pepsi")
        self.assertEqual(result, "pepsi")

    def test_lait_natrel(self):
        # Brand stripped, root match: "lait"
        result = make_comparable("Lait 2% Natrel")
        self.assertEqual(result, "lait")

    def test_papier_hygienique(self):
        # Compound match: "papier hygienique"
        result = make_comparable("Papier hygiénique Charmin Ultra Doux")
        self.assertEqual(result, "papier hygienique")


class TestQuantityStats(unittest.TestCase):
    """Test compute_quantity_stats function."""

    def test_basic_weight_stats(self):
        products = [
            {'comparable_name': 'poulet', 'quantity': '500g'},
            {'comparable_name': 'poulet', 'quantity': '1 kg'},
            {'comparable_name': 'poulet', 'quantity': '750g'},
        ]
        n = compute_quantity_stats(products)
        self.assertEqual(n, 3)
        self.assertEqual(products[0]['qty_unit'], 'kg')
        self.assertAlmostEqual(products[0]['qty_min'], 0.5, places=3)
        self.assertAlmostEqual(products[0]['qty_max'], 1.0, places=3)

    def test_volume_stats(self):
        products = [
            {'comparable_name': 'jus', 'quantity': '1L'},
            {'comparable_name': 'jus', 'quantity': '2L'},
        ]
        n = compute_quantity_stats(products)
        self.assertEqual(n, 2)
        self.assertEqual(products[0]['qty_unit'], 'L')
        self.assertAlmostEqual(products[0]['qty_min'], 1.0, places=3)
        self.assertAlmostEqual(products[0]['qty_max'], 2.0, places=3)

    def test_no_quantity_skipped(self):
        products = [
            {'comparable_name': 'poulet', 'quantity': ''},
            {'comparable_name': 'poulet'},
        ]
        n = compute_quantity_stats(products)
        self.assertEqual(n, 0)

    def test_unit_count_stats(self):
        products = [
            {'comparable_name': 'avocat', 'quantity': '6 unité'},
            {'comparable_name': 'avocat', 'quantity': '4 unité'},
        ]
        n = compute_quantity_stats(products)
        self.assertEqual(n, 2)
        self.assertEqual(products[0]['qty_unit'], 'unit')
        self.assertAlmostEqual(products[0]['qty_min'], 4.0, places=3)
        self.assertAlmostEqual(products[0]['qty_max'], 6.0, places=3)


class TestRegularPriceStats(unittest.TestCase):
    """Test compute_regular_price_stats function."""

    def test_basic_stats(self):
        products = [
            {'comparable_name': 'lait', 'regular_price': 5.99},
            {'comparable_name': 'lait', 'regular_price': 6.49},
            {'comparable_name': 'lait', 'regular_price': 5.49},
        ]
        n = compute_regular_price_stats(products)
        self.assertEqual(n, 3)
        self.assertEqual(products[0]['reg_price_min'], 5.49)
        self.assertEqual(products[0]['reg_price_max'], 6.49)
        self.assertAlmostEqual(products[0]['reg_price_avg'], 5.99, places=2)

    def test_missing_regular_price_skipped(self):
        products = [
            {'comparable_name': 'pain', 'regular_price': None},
            {'comparable_name': 'pain'},
        ]
        n = compute_regular_price_stats(products)
        self.assertEqual(n, 0)

    def test_zero_regular_price_skipped(self):
        products = [
            {'comparable_name': 'eau', 'regular_price': 0},
            {'comparable_name': 'eau', 'regular_price': 2.99},
        ]
        n = compute_regular_price_stats(products)
        self.assertEqual(n, 2)
        self.assertEqual(products[1]['reg_price_min'], 2.99)
        self.assertEqual(products[1]['reg_price_max'], 2.99)

    def test_different_products_separate_stats(self):
        products = [
            {'comparable_name': 'lait', 'regular_price': 5.99},
            {'comparable_name': 'pain', 'regular_price': 3.99},
            {'comparable_name': 'lait', 'regular_price': 6.49},
        ]
        n = compute_regular_price_stats(products)
        self.assertEqual(n, 3)
        # lait stats
        self.assertEqual(products[0]['reg_price_min'], 5.99)
        self.assertEqual(products[0]['reg_price_max'], 6.49)
        # pain stats
        self.assertEqual(products[1]['reg_price_min'], 3.99)
        self.assertEqual(products[1]['reg_price_max'], 3.99)


if __name__ == "__main__":
    unittest.main(verbosity=2)
