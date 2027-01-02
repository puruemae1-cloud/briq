#!/usr/bin/env python3
"""Fail if a Bicester Village blog product can land on the signature clothing rail.

The homepage 시그니처 의류 컬렉션 rail must exclude outlet blog products by
source + Bicester flags, not by a hardcoded id list. The Bicester row itself
stays separate.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "src/lib/bicester-blog.ts"
DATA = ROOT / "src/lib/homepage-data.ts"
RAILS = ROOT / "src/lib/homepage-rails.ts"
CATALOG = ROOT / "src/data/bo/bo-catalog.json"

BLOG_RE = re.compile(r"blog\.naver\.com/europenewlove", re.I)


def is_bicester_blog(product: dict) -> bool:
    source = str(product.get("sourceUrl") or "")
    blog = bool(BLOG_RE.search(source))
    sub = str(product.get("subcategory") or "").lower()
    tags = product.get("tags") or []
    outlet = sub == "bicester" or sub.startswith("bicester-") or any(
        re.search(r"bicester|비스터", str(tag), re.I) for tag in tags
    )
    blog_id = str(product.get("id") or "").lower().startswith("bo-")
    return blog and (outlet or blog_id)


def main() -> int:
    errors: list[str] = []
    helper = HELPER.read_text(encoding="utf-8")
    data = DATA.read_text(encoding="utf-8")
    rails = RAILS.read_text(encoding="utf-8")

    if "blog\\.naver\\.com\\/europenewlove" not in helper and "blog.naver.com/europenewlove" not in helper:
        errors.append("bicester-blog.ts must key off the europenewlove blog source")
    if "bicester-" not in helper or "startsWith(\"bicester-\")" not in helper:
        errors.append("bicester-blog.ts must key off the Bicester subcategory flag")
    if "isBicesterBlogProduct" not in data or 'b.id === "luxury"' not in data:
        errors.append("homepage-data.ts must drop Bicester blog products from the luxury rail pool")
    if "isBicesterBlogProduct" not in rails or 'rail.railId === "luxury"' not in rails:
        errors.append("homepage-rails.ts must drop Bicester blog products when assigning the luxury rail")

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    if not isinstance(catalog, list) or not catalog:
        errors.append("bo-catalog.json is empty — cannot verify the Bicester flag")
    else:
        missed = [p.get("id") for p in catalog if not is_bicester_blog(p)]
        if missed:
            errors.append(
                "Bicester catalogue rows that the source/brand flag would miss: "
                + ", ".join(str(i) for i in missed[:8])
            )
        # A future blog row with a new id still matches when source + outlet flags are set.
        sample = {
            "id": "future-blog-sku",
            "subcategory": "bicester-women",
            "sourceUrl": "https://m.blog.naver.com/europenewlove/1",
            "tags": ["bicester"],
        }
        if not is_bicester_blog(sample):
            errors.append("flag check missed a future Bicester blog product")
        signature_brand = {
            "id": "bb-example",
            "subcategory": "bb-women",
            "sourceUrl": "https://uk.burberry.com/example",
            "tags": ["burberry"],
        }
        if is_bicester_blog(signature_brand):
            errors.append("flag check treated a signature brand as a Bicester blog product")

    if errors:
        print("signature Bicester guard failed:")
        for err in errors:
            print(f"- {err}")
        return 1
    print(
        f"signature Bicester guard ok — {len(catalog)} blog catalogue rows match the source/brand flag"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
