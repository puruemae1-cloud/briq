#!/usr/bin/env python3
"""Repair Barbour accessory leaves that leaked onto hats or wax care."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "src/data/ba/ba-catalog.json"

_UK = importlib.util.spec_from_file_location(
    "import_ba_uk", ROOT / "scripts/import-ba-uk.py"
)
uk = importlib.util.module_from_spec(_UK)
assert _UK.loader is not None
_UK.loader.exec_module(uk)
intl = uk.intl

HAT_WORD_RE = __import__("re").compile(
    r"\b(hat|beanie|cap|beret|fedora|trapper|glove|mitt|mitten)s?\b",
    __import__("re").I,
)


def gender_of(product: dict) -> str:
    sku = str(product.get("sku") or product.get("productCode") or "").upper()
    if sku.startswith("L"):
        return "women"
    if sku.startswith("M"):
        return "men"
    sub = str(product.get("subcategory") or "")
    if "women" in sub:
        return "women"
    cols = [str(c) for c in (product.get("baCollections") or [])]
    tags = [str(c) for c in (product.get("tags") or [])]
    blob = cols + tags
    if "ba-women" in blob and "ba-men" not in blob:
        return "women"
    if "ba-kids" in blob:
        return "kids"
    return "men"


def is_accessory_row(product: dict) -> bool:
    cat = str(product.get("category") or "")
    sub = str(product.get("subcategory") or "")
    cols = [str(c) for c in (product.get("baCollections") or [])]
    if any(c.startswith("ba-dogs") for c in cols) or sub.startswith("ba-dogs"):
        return False
    if cat in {"shoes", "bags", "luxury"}:
        return False
    return cat == "accessories" or sub.startswith("ba-acc")


def is_fragrance_name(name: str, sku: str) -> bool:
    n = name.lower()
    if any(k in n for k in ("fragrance", "parfum", "cologne", "perfume", "eau de")):
        return True
    if sku.upper().startswith(("MLF", "LLF")):
        return True
    return ("for him" in n or "for her" in n or n.endswith(" her 100ml") or " her " in n) and any(
        k in n for k in ("ml", "100", "50")
    )


def desired_leaf(product: dict) -> str | None:
    if not is_accessory_row(product):
        return None
    name = str(product.get("name") or "")
    n = name.lower()
    sku = str(product.get("sku") or product.get("productCode") or "")
    gender = gender_of(product)
    g = "men" if gender == "kids" else gender
    prefix = "ba-acc-men" if g == "men" else "ba-acc-women"
    current = str(product.get("subcategory") or "")

    if "gift" in n:
        return current if current.endswith("-gifts") else f"{prefix}-gifts"
    if is_fragrance_name(name, sku):
        return f"{prefix}-fragrance"
    if uk.is_wax_care_product(n, []):
        return "ba-acc-wax-care"
    if "umbrella" in n:
        return "ba-acc-umbrellas"
    if ("pin" in n and "badge" in n) or current == "ba-acc-pin-badges":
        return "ba-acc-pin-badges"

    # Only recompute rows that landed on the hats fallback or wax-care bucket.
    if current in {"ba-acc-men-hats", "ba-acc-women-hats", "ba-acc-wax-care"}:
        if current.endswith("-hats") and HAT_WORD_RE.search(name):
            return current
        return intl.accessory_leaf(name, g)
    return current or intl.accessory_leaf(name, g)


def apply_leaf(product: dict, leaf: str) -> bool:
    changed = False
    gender = gender_of(product)
    if product.get("category") != "accessories":
        product["category"] = "accessories"
        changed = True
    if product.get("subcategory") != leaf:
        product["subcategory"] = leaf
        changed = True
    for key in ("baCollections", "tags"):
        tags = [str(t) for t in (product.get(key) or [])]
        next_tags = intl.retain_accessory_leaf(tags, leaf)
        if gender == "men":
            for hub in ("ba-men", "ba-acc-men", "barbour-accessories"):
                if hub not in next_tags:
                    next_tags.append(hub)
        elif gender == "women":
            for hub in ("ba-women", "ba-acc-women", "barbour-accessories"):
                if hub not in next_tags:
                    next_tags.append(hub)
        if next_tags != tags:
            product[key] = next_tags
            changed = True
    collections = [str(t) for t in (product.get("baCollections") or [])]
    for variant in product.get("variants") or []:
        if not isinstance(variant, dict):
            continue
        current = [str(t) for t in (variant.get("baCollections") or [])]
        if current != collections:
            variant["baCollections"] = list(collections)
            changed = True
    return changed


def main() -> int:
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    changed = 0
    for product in data:
        if not isinstance(product, dict):
            continue
        if not str(product.get("id") or "").startswith("ba-"):
            continue
        leaf = desired_leaf(product)
        if not leaf:
            continue
        if apply_leaf(product, leaf):
            changed += 1
    CATALOG.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    print(f"repaired {changed} Barbour accessory rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
