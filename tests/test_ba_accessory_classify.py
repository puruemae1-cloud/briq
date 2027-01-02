#!/usr/bin/env python3
"""Barbour accessory classification must not dump fragrance or waxed hats into hats/wax care."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


intl = load("import_ba_international", "scripts/import-ba-international.py")
uk = load("import_ba_uk", "scripts/import-ba-uk.py")


class BarbourAccessoryClassifyTest(unittest.TestCase):
    def test_fragrance_is_not_hats(self):
        self.assertEqual(
            intl.accessory_leaf("Barbour Coastal For Him Eau de Parfum (100ml)", "men"),
            "ba-acc-men-fragrance",
        )
        self.assertEqual(
            intl.accessory_leaf("The New Origins for Her Eau de Parfum (50ml)", "women"),
            "ba-acc-women-fragrance",
        )
        self.assertEqual(
            intl.accessory_leaf("Barbour For Him 100ml", "men"),
            "ba-acc-men-fragrance",
        )

    def test_unknown_accessory_does_not_default_to_hats(self):
        self.assertEqual(intl.accessory_leaf("Beacon Keychain", "women"), "ba-acc-women")
        self.assertEqual(intl.accessory_leaf("Rain Choker", "men"), "ba-acc-men")
        self.assertEqual(
            intl.accessory_leaf("Chatton Leather Card Holder", "men"),
            "ba-acc-men-wallets",
        )

    def test_waxed_headwear_and_hoods_are_not_wax_care(self):
        self.assertFalse(uk.is_wax_care_product("waxed bucket hat", []))
        self.assertFalse(uk.is_wax_care_product("waxed cotton hood", ["/gb/accessories/wax-care"]))
        self.assertFalse(uk.is_wax_care_product("ambleside tartan waxed cap", []))
        self.assertTrue(uk.is_wax_care_product("thornproof dressing", []))
        self.assertTrue(uk.is_wax_care_product("leather footwear care kit", []))

    def test_retain_accessory_leaf_strips_hats_from_fragrance(self):
        tags = intl.retain_accessory_leaf(
            [
                "barbour",
                "ba-acc-men",
                "ba-acc-men-hats",
                "ba-acc-men-fragrance",
            ],
            "ba-acc-men-fragrance",
        )
        self.assertIn("ba-acc-men-fragrance", tags)
        self.assertNotIn("ba-acc-men-hats", tags)

    def test_catalog_variants_do_not_keep_hats_on_fragrance(self):
        import json

        catalog = json.loads((ROOT / "src/data/ba/ba-catalog.json").read_text())
        leaked = []
        for product in catalog:
            pid = str(product.get("id") or "")
            name = str(product.get("name") or "").lower()
            fragrance = (
                "-mlf" in pid
                or "-llf" in pid
                or any(k in name for k in ("parfum", "fragrance", "eau de"))
            )
            if not fragrance:
                continue
            cols = set(product.get("baCollections") or [])
            for variant in product.get("variants") or []:
                cols.update(variant.get("baCollections") or [])
            if "ba-acc-men-hats" in cols or "ba-acc-women-hats" in cols:
                leaked.append(pid)
        self.assertEqual(leaked, [])

    def test_chatton_card_holder_is_not_hats(self):
        import json

        catalog = json.loads((ROOT / "src/data/ba/ba-catalog.json").read_text())
        product = next(
            row
            for row in catalog
            if row.get("id") == "ba-chatton-leather-card-holder-mlg0068ny91"
        )
        cols = set(product.get("baCollections") or [])
        for variant in product.get("variants") or []:
            cols.update(variant.get("baCollections") or [])
        self.assertEqual(product.get("subcategory"), "ba-acc-men-wallets")
        self.assertNotIn("ba-acc-men-hats", cols)


if __name__ == "__main__":
    unittest.main()
