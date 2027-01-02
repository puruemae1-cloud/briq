#!/usr/bin/env python3
"""Fail when SSENSE products, categories, images, or menu links drift."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ssense_taxonomy import all_subcategory_ids, group_map  # noqa: E402

CATALOG = ROOT / "src/data/ss/ss-catalog.json"
CATEGORIES = ROOT / "src/data/categories.ts"
PAGE = ROOT / "src/app/page.tsx"
SHOP = ROOT / "src/app/shop/page.tsx"
EXCLUDE = ROOT / "src/lib/signature-rail-exclude.ts"
BANNER = ROOT / "src/components/SsenseHomeBanner.tsx"
DUTY = "관부가세가 포함된 제품입니다."


def main() -> int:
    errors: list[str] = []
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    if not isinstance(catalog, list) or len(catalog) < 10:
        errors.append("ss-catalog.json must contain the sample SSENSE products")
    cats = CATEGORIES.read_text(encoding="utf-8")
    for sub_id in all_subcategory_ids():
        if f'| "{sub_id}"' not in cats:
            errors.append(f"missing subcategory union {sub_id}")
        if f'id: "{sub_id}"' not in cats:
            errors.append(f"missing nav node {sub_id}")
        if f"/shop?category=luxury&sub={sub_id}" not in cats:
            errors.append(f"missing shop href for {sub_id}")
    groups = group_map()
    if '"ssense":' not in cats:
        errors.append("subcategoryGroups missing ssense")
    for leaf in groups["ssense"]:
        if f'"{leaf}"' not in cats:
            errors.append(f"ssense group missing leaf {leaf}")

    ids = set()
    for product in catalog:
        pid = str(product.get("id") or "")
        if not pid.startswith("ss-"):
            errors.append(f"unstable id {pid}")
        if pid in ids:
            errors.append(f"duplicate id {pid}")
        ids.add(pid)
        if "ssense.com" not in str(product.get("sourceUrl") or ""):
            errors.append(f"{pid}: sourceUrl is not ssense.com")
        if product.get("category") != "luxury":
            errors.append(f"{pid}: category must be luxury")
        sub = str(product.get("subcategory") or "")
        if sub not in all_subcategory_ids():
            errors.append(f"{pid}: unknown subcategory {sub}")
        if DUTY not in str(product.get("descriptionKo") or ""):
            errors.append(f"{pid}: missing duty included line")
        if not product.get("inStock"):
            errors.append(f"{pid}: sample product is not in stock")
        image = str(product.get("image") or "")
        if not image.startswith("/products/ss-pdp/"):
            errors.append(f"{pid}: image path must live under ss-pdp")
        local = ROOT / "public" / image.lstrip("/")
        image_root = ROOT / "public/products/ss-pdp"
        if image_root.is_dir() and not local.is_file():
            errors.append(f"{pid}: missing local image {image}")
        if not product.get("nameKo") or not product.get("descriptionKo"):
            errors.append(f"{pid}: missing Korean copy")

    page = PAGE.read_text(encoding="utf-8")
    if "SsenseHomeBanner" not in page or 'section="ssense"' not in page:
        errors.append("homepage must render the SSENSE banner and rail")
    if "/shop?category=luxury&sub=ssense" not in page:
        errors.append("homepage SSENSE rail must link to the SSENSE listing")
    banner = BANNER.read_text(encoding="utf-8")
    if "/shop?category=luxury&sub=ssense" not in banner:
        errors.append("SSENSE banner must link to the SSENSE listing")
    if "isSsenseProduct" not in EXCLUDE.read_text(encoding="utf-8"):
        errors.append("signature rail must exclude SSENSE products")
    shop = SHOP.read_text(encoding="utf-8")
    if "filterStockedSsenseNav" not in shop:
        errors.append("shop page must hide empty SSENSE subcategories")

    # Menu hrefs used by the banner / homepage must exist as nav ids.
    if 'id: "ssense"' not in cats:
        errors.append("SSENSE menu node missing")

    if errors:
        print("SSENSE catalog guard failed:")
        for err in errors:
            print(f"- {err}")
        return 1
    print(f"SSENSE catalog guard ok — {len(catalog)} products, {len(all_subcategory_ids())} nav ids")
    return 0


if __name__ == "__main__":
    sys.exit(main())
