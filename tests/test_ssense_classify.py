#!/usr/bin/env python3
"""SSENSE classifier maps official seoKeywords onto Briq leaves."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ssense_taxonomy import all_subcategory_ids, classify, group_map  # noqa: E402


class SsenseClassifyTest(unittest.TestCase):
    def test_women_jacket(self):
        got = classify(
            "https://www.ssense.com/en-gb/women/product/isabel-marant/brown-zoena-jacket/226264792",
            "jackets",
            "Isabel Marant Brown Zoena Jacket",
        )
        self.assertEqual(got["subcategory"], "ss-women-jackets-coats")
        self.assertIn("ss-women-clothing", got["collections"])
        self.assertIn("ssense", got["collections"])

    def test_women_sneaker(self):
        got = classify(
            "https://www.ssense.com/en-gb/women/product/rick-owens/off-white-stone-jumbolace-sneakers/517373647",
            "high-top-sneakers",
            "Rick Owens Off-White Jumbolace Sneakers",
        )
        self.assertEqual(got["subcategory"], "ss-women-sneakers")

    def test_men_shirt_not_tops(self):
        got = classify(
            "https://www.ssense.com/en-gb/men/product/example/blue-shirt/1",
            "shirts",
            "Example Blue Shirt",
        )
        self.assertEqual(got["subcategory"], "ss-men-shirts")

    def test_everything_else_home(self):
        got = classify(
            "https://www.ssense.com/en-gb/everything-else/product/hay/chair/9",
            "furniture",
            "HAY Chair",
        )
        self.assertEqual(got["subcategory"], "ss-ee-furniture")
        self.assertIn("ss-ee-home", got["collections"])

    def test_groups_cover_every_id(self):
        groups = group_map()
        for sub_id in all_subcategory_ids():
            self.assertIn(sub_id, groups)
            self.assertTrue(groups[sub_id])


if __name__ == "__main__":
    unittest.main()
