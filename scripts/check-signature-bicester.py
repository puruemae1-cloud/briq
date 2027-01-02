#!/usr/bin/env python3
"""Fail if a Bicester or Flannels product can land on the signature clothing rail.

The homepage 시그니처 의류 컬렉션 rail must exclude outlet blog products and
Flannels mall products by source + flags, not by a hardcoded id list. The
Bicester and Flannels rows themselves stay separate.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BICESTER_HELPER = ROOT / "src/lib/bicester-blog.ts"
FLANNELS_HELPER = ROOT / "src/lib/flannels-product.ts"
EXCLUDE_HELPER = ROOT / "src/lib/signature-rail-exclude.ts"
DATA = ROOT / "src/lib/homepage-data.ts"
RAILS = ROOT / "src/lib/homepage-rails.ts"
BICESTER_CATALOG = ROOT / "src/data/bo/bo-catalog.json"
FLANNELS_CATALOG = ROOT / "src/data/fl/fl-catalog.json"
SSENSE_HELPER = ROOT / "src/lib/ssense-product.ts"
SSENSE_CATALOG = ROOT / "src/data/ss/ss-catalog.json"

BLOG_RE = re.compile(r"blog\.naver\.com/europenewlove", re.I)
FLANNELS_SOURCE_RE = re.compile(r"flannels\.com", re.I)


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


def is_flannels(product: dict) -> bool:
    source = str(product.get("sourceUrl") or "")
    mall = bool(FLANNELS_SOURCE_RE.search(source))
    sub = str(product.get("subcategory") or "").lower()
    tags = product.get("tags") or []
    flag = (
        sub == "flannels"
        or sub.startswith("fl-")
        or any(re.search(r"^(flannels|fl-)", str(tag), re.I) for tag in tags)
        or bool(re.search(r"flannels", str(product.get("brand") or ""), re.I))
    )
    fl_id = str(product.get("id") or "").lower().startswith("fl-")
    return mall and (flag or fl_id)


def is_ssense(product: dict) -> bool:
    source = str(product.get("sourceUrl") or "")
    mall = bool(re.search(r"ssense\.com", source, re.I))
    sub = str(product.get("subcategory") or "").lower()
    tags = product.get("tags") or []
    flag = (
        sub == "ssense"
        or sub.startswith("ss-")
        or any(re.search(r"^(ssense|ss-)", str(tag), re.I) for tag in tags)
        or bool(re.search(r"ssense", str(product.get("brand") or ""), re.I))
    )
    ss_id = str(product.get("id") or "").lower().startswith("ss-")
    return mall and (flag or ss_id)


def is_excluded(product: dict) -> bool:
    return is_bicester_blog(product) or is_flannels(product) or is_ssense(product)


def main() -> int:
    errors: list[str] = []
    bicester_helper = BICESTER_HELPER.read_text(encoding="utf-8")
    flannels_helper = FLANNELS_HELPER.read_text(encoding="utf-8")
    exclude_helper = EXCLUDE_HELPER.read_text(encoding="utf-8")
    data = DATA.read_text(encoding="utf-8")
    rails = RAILS.read_text(encoding="utf-8")

    if "blog\\.naver\\.com\\/europenewlove" not in bicester_helper and "blog.naver.com/europenewlove" not in bicester_helper:
        errors.append("bicester-blog.ts must key off the europenewlove blog source")
    if "bicester-" not in bicester_helper or 'startsWith("bicester-")' not in bicester_helper:
        errors.append("bicester-blog.ts must key off the Bicester subcategory flag")
    if "flannels\\.com" not in flannels_helper and "flannels.com" not in flannels_helper:
        errors.append("flannels-product.ts must key off the flannels.com source")
    if 'startsWith("fl-")' not in flannels_helper:
        errors.append("flannels-product.ts must key off the Flannels subcategory/id flag")
    if (
        "isBicesterBlogProduct" not in exclude_helper
        or "isFlannelsProduct" not in exclude_helper
        or "isSsenseProduct" not in exclude_helper
    ):
        errors.append("signature-rail-exclude.ts must drop Bicester, Flannels, and SSENSE products")
    ssense_helper = SSENSE_HELPER.read_text(encoding="utf-8")
    if "ssense\\.com" not in ssense_helper and "ssense.com" not in ssense_helper:
        errors.append("ssense-product.ts must key off the ssense.com source")
    if 'startsWith("ss-")' not in ssense_helper:
        errors.append("ssense-product.ts must key off the SSENSE subcategory/id flag")
    if "isExcludedFromSignatureRail" not in data or 'b.id === "luxury"' not in data:
        errors.append("homepage-data.ts must drop Bicester and Flannels products from the luxury rail pool")
    if "isExcludedFromSignatureRail" not in rails or 'rail.railId === "luxury"' not in rails:
        errors.append("homepage-rails.ts must drop Bicester and Flannels products when assigning the luxury rail")

    bicester_catalog = json.loads(BICESTER_CATALOG.read_text(encoding="utf-8"))
    if not isinstance(bicester_catalog, list) or not bicester_catalog:
        errors.append("bo-catalog.json is empty — cannot verify the Bicester flag")
    else:
        missed = [p.get("id") for p in bicester_catalog if not is_bicester_blog(p)]
        if missed:
            errors.append(
                "Bicester catalogue rows that the source/brand flag would miss: "
                + ", ".join(str(i) for i in missed[:8])
            )
        sample = {
            "id": "future-blog-sku",
            "subcategory": "bicester-women",
            "sourceUrl": "https://m.blog.naver.com/europenewlove/1",
            "tags": ["bicester"],
        }
        if not is_bicester_blog(sample):
            errors.append("flag check missed a future Bicester blog product")

    flannels_catalog = json.loads(FLANNELS_CATALOG.read_text(encoding="utf-8"))
    if not isinstance(flannels_catalog, list) or not flannels_catalog:
        errors.append("fl-catalog.json is empty — cannot verify the Flannels flag")
    else:
        missed = [p.get("id") for p in flannels_catalog if not is_flannels(p)]
        if missed:
            errors.append(
                "Flannels catalogue rows that the source/brand flag would miss: "
                + ", ".join(str(i) for i in missed[:8])
            )
        leaked = [p.get("id") for p in flannels_catalog if not is_excluded(p)]
        if leaked:
            errors.append(
                "Flannels catalogue rows that could still reach the signature rail: "
                + ", ".join(str(i) for i in leaked[:8])
            )
        sample = {
            "id": "future-flannels-sku",
            "brand": "FLANNELS (영국현지명품몰)",
            "subcategory": "fl-women",
            "sourceUrl": "https://www.flannels.com/future-sku-1",
            "tags": ["flannels", "fl-women"],
        }
        if not is_flannels(sample):
            errors.append("flag check missed a future Flannels product")

    ssense_catalog = json.loads(SSENSE_CATALOG.read_text(encoding="utf-8"))
    if not isinstance(ssense_catalog, list) or not ssense_catalog:
        errors.append("ss-catalog.json is empty — cannot verify the SSENSE flag")
    else:
        missed = [p.get("id") for p in ssense_catalog if not is_ssense(p)]
        if missed:
            errors.append(
                "SSENSE catalogue rows that the source/brand flag would miss: "
                + ", ".join(str(i) for i in missed[:8])
            )
        leaked = [p.get("id") for p in ssense_catalog if not is_excluded(p)]
        if leaked:
            errors.append(
                "SSENSE catalogue rows that could still reach the signature rail: "
                + ", ".join(str(i) for i in leaked[:8])
            )
        sample = {
            "id": "ss-1",
            "brand": "SSENSE",
            "subcategory": "ss-women-jackets-coats",
            "sourceUrl": "https://www.ssense.com/en-gb/women/product/example/1",
            "tags": ["ssense", "ss-women-jackets-coats"],
        }
        if not is_ssense(sample):
            errors.append("flag check missed a future SSENSE product")

    signature_brand = {
        "id": "bb-example",
        "brand": "Burberry",
        "subcategory": "bb-women",
        "sourceUrl": "https://uk.burberry.com/example",
        "tags": ["burberry"],
    }
    if is_excluded(signature_brand):
        errors.append("flag check treated a signature brand as a Bicester or Flannels product")

    if errors:
        print("signature rail guard failed:")
        for err in errors:
            print(f"- {err}")
        return 1
    print(
        "signature rail guard ok — "
        f"{len(bicester_catalog)} Bicester blog rows, "
        f"{len(flannels_catalog)} Flannels rows, and "
        f"{len(ssense_catalog)} SSENSE rows match the source/brand flags"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
