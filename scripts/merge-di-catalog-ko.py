#!/usr/bin/env python3
"""Incrementally merge Dior raw catalogs into di-catalog with KO Algolia + deep-translator.

Preserves existing good Korean rows. Use after each scrape stage.

  python3 scripts/merge-di-catalog-ko.py
  python3 scripts/check-catalog-korean.py --brand di --fail
"""
from __future__ import annotations

import functools
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from di_common import (  # noqa: E402
    ALGOLIA_MERCH_INDEX_KO,
    algolia_merch_post,
    algolia_merch_hits_by_codes,
    algolia_variant_gbp,
    di_price_anomalies,
    dior_code_to_object_id,
    gbp_to_krw,
    normalize_di_product_prices,
    slugify,
)
from di_size_charts import (  # noqa: E402
    format_di_belt_size,
    is_di_belt_leaf,
    size_chart_for_di_belts,
    size_chart_for_di_mens_rtw,
    size_chart_for_di_mens_shoes,
    size_chart_for_di_womens_shoes,
    size_chart_for_di_womens_rtw,
)
from catalog_category_guard import demote_non_bag  # noqa: E402
from ko_qa import en_ratio, ensure_official_english_name, has_hangul, is_good_korean  # noqa: E402

RAW_PATHS = [
    ROOT / "src/data/di/di-tableware-catalog-raw.json",
    ROOT / "src/data/di/di-objects-catalog-raw.json",
    ROOT / "src/data/di/di-decor-catalog-raw.json",
    ROOT / "src/data/di/di-textile-catalog-raw.json",
    ROOT / "src/data/di/di-jewelry-catalog-raw.json",
    ROOT / "src/data/di/di-women-jewelry-catalog-raw.json",
    ROOT / "src/data/di/di-timepieces-catalog-raw.json",
    ROOT / "src/data/di/di-icons-catalog-raw.json",
    ROOT / "src/data/di/di-bags-women-catalog-raw.json",
    ROOT / "src/data/di/di-bags-men-catalog-raw.json",
    ROOT / "src/data/di/di-men-rtw-catalog-raw.json",
    ROOT / "src/data/di/di-women-rtw-catalog-raw.json",
    ROOT / "src/data/di/di-men-slg-catalog-raw.json",
    ROOT / "src/data/di/di-women-slg-catalog-raw.json",
    ROOT / "src/data/di/di-women-accessories-catalog-raw.json",
    ROOT / "src/data/di/di-men-accessories-catalog-raw.json",
    ROOT / "src/data/di/di-men-shoes-catalog-raw.json",
    ROOT / "src/data/di/di-women-shoes-catalog-raw.json",
    ROOT / "src/data/di/di-men-essentials-catalog-raw.json",
]
CAT = ROOT / "src/data/di/di-catalog.json"
OUT_TS = ROOT / "src/data/di/di-catalog.ts"
ACCESSORIZE_RAW = ROOT / "src/data/di/di-accessorize-bag-catalog-raw.json"
ACCENTS = ["#1A1A1A", "#2C2420", "#243028", "#3A2F28", "#1E2830", "#2A2028"]
ACC_BAG_LEAF_PREFIX = "di-acc-bag-"

OBJECTISH = {
    "di-objects",
    "di-objects-all",
    "di-books",
    "di-notebooks",
    "di-desk-accessories",
    "di-candleholders-candles",
    "di-small-objects",
    "di-trinket-trays",
    "di-trays",
    "di-leisure",
    "di-paperweights",
}

DECORISH = {
    "di-decor",
    "di-decor-all",
    "di-decorative-pieces",
    "di-lighting",
    "di-baskets",
    "di-wallpapers",
    "di-vases",
    "di-furniture",
}

TEXTILEISH = {
    "di-textile",
    "di-textile-all",
    "di-cushions",
    "di-bath-linen",
    "di-table-linen",
    "di-throws",
}

JEWELRYISH = {
    "di-jewelry-timepieces",
    "di-jewelry-all",
    "di-earrings",
    "di-bracelets",
    "di-rings",
    "di-necklaces",
    "di-dior-icons",
    "di-women-jewelry",
    "di-women-jewelry-all",
    "di-women-earrings",
    "di-women-necklaces",
    "di-women-brooches",
    "di-women-bracelets",
    "di-women-rings",
    "di-women-dior-tribales",
}

TIMEPIECEISH = {
    "dior-watches",
    "di-timepieces-all",
    "di-la-d-de-dior",
    "di-straps",
}

BAGISH = {
    "dior-bags",
    "di-bags-womens",
    "di-bags-all",
    "di-handbags",
    "di-crossbody-shoulder-bags",
    "di-tote-bags",
    "di-bucket-bags",
    "di-clutches",
    "di-mini-bags",
    "di-accessorize-bag",
    "di-acc-bag-jewelry",
    "di-acc-bag-totes",
    "di-acc-bag-mini",
    "di-acc-bag-shoulder",
    "di-acc-bag-bucket",
    "di-acc-bag-clutches",
    "di-acc-bag-key-rings",
    "di-acc-bag-mitzah",
    "di-acc-bag-purse",
    "di-bags-mens",
    "di-men-bags-all",
    "di-men-crossbody-shoulder-bags",
    "di-men-backpacks",
    "di-men-small-bags",
    "di-men-tote-bags",
    "di-men-travel-bags",
    "di-men-briefcases",
    "di-men-accessorize-bag",
}

RTWISH = {
    "di-mens",
    "di-men-rtw-all",
    "di-men-tshirts-polos",
    "di-men-shirts",
    "di-men-knitwear-sweatshirts",
    "di-men-trousers-shorts",
    "di-men-denim",
    "di-men-beachwear",
    "di-men-outerwear",
    "di-men-tailored-jackets",
    "di-men-leather",
    "di-men-suits-tuxedos",
    "di-womens",
    "di-women-rtw-all",
    "di-women-tshirts",
    "di-women-shirts",
    "di-women-sweaters-cardigans",
    "di-women-dresses",
    "di-women-skirts",
    "di-women-trousers-shorts",
    "di-women-denim",
    "di-women-swimsuits",
    "di-women-homewear-lingerie",
    "di-women-coats",
    "di-women-jackets",
}

WOMEN_RTWISH = {
    "di-womens",
    "di-women-rtw-all",
    "di-women-tshirts",
    "di-women-shirts",
    "di-women-sweaters-cardigans",
    "di-women-dresses",
    "di-women-skirts",
    "di-women-trousers-shorts",
    "di-women-denim",
    "di-women-swimsuits",
    "di-women-homewear-lingerie",
    "di-women-coats",
    "di-women-jackets",
}

MEN_SLGISH = {
    "di-men-slg",
    "di-men-slg-all",
    "di-men-card-holders",
    "di-men-compact-wallets",
    "di-men-long-wallets",
    "di-men-pouches",
    "di-men-tech-accessories",
}

WOMEN_SLGISH = {
    "di-women-slg",
    "di-women-slg-all",
    "di-women-card-holders",
    "di-women-wallets",
    "di-women-pouches",
    "di-women-slg-tech",
}

SLGISH = MEN_SLGISH | WOMEN_SLGISH

WOMEN_ACCISH = {
    "di-women-accessories",
    "di-women-acc-all",
    "di-women-sunglasses",
    "di-women-optical-glasses",
    "di-women-belts",
    "di-women-jewelry",
    "di-women-jewelry-all",
    "di-women-earrings",
    "di-women-necklaces",
    "di-women-brooches",
    "di-women-bracelets",
    "di-women-rings",
    "di-women-dior-tribales",
    "di-women-hats-gloves",
    "di-women-hair-accessories",
    "di-women-silk-scarves-mitzah",
    "di-women-scarves-shawls",
    "di-women-beach-accessories",
    "di-women-key-rings",
}

MEN_ACCISH = {
    "di-men-accessories",
    "di-men-acc-all",
    "di-men-sunglasses",
    "di-men-belts",
    "di-men-ties-pocket-squares",
    "di-men-scarves",
    "di-men-hats-gloves",
    "di-men-socks",
    "di-men-fashion-jewelry",
    "di-men-silver-jewelry",
    "di-men-key-rings",
    "di-men-charm-jewelry",
    "di-men-lifestyle",
    "di-men-acc-tech",
    "di-men-pet-accessories",
}

MEN_SHOESISH = {
    "dior-shoes",
    "di-men-shoes",
    "di-men-shoes-all",
    "di-men-sneakers",
    "di-men-sandals-mules",
    "di-men-loafers",
    "di-men-lace-ups",
    "di-men-boots",
}

WOMEN_SHOESISH = {
    "dior-shoes",
    "di-women-shoes",
    "di-women-shoes-all",
    "di-women-pumps",
    "di-women-sandals",
    "di-women-loafers-flats",
    "di-women-ballerinas",
    "di-women-sneakers",
    "di-women-boots",
}

SHOESISH = MEN_SHOESISH | WOMEN_SHOESISH

# Prefer specific Maison / jewelry leaves over *-all when picking subcategory.
LEAF_PREF = [
    "di-plates-bowls",
    "di-glasses",
    "di-carafes",
    "di-cutlery",
    "di-tea-coffee",
    "di-books",
    "di-notebooks",
    "di-desk-accessories",
    "di-leisure",
    "di-candleholders-candles",
    "di-small-objects",
    "di-trinket-trays",
    "di-paperweights",
    "di-trays",
    "di-decorative-pieces",
    "di-vases",
    "di-lighting",
    "di-baskets",
    "di-wallpapers",
    "di-furniture",
    "di-cushions",
    "di-bath-linen",
    "di-table-linen",
    "di-throws",
    "di-earrings",
    "di-bracelets",
    "di-rings",
    "di-necklaces",
    "di-la-d-de-dior",
    "di-straps",
    "di-dior-icons",
    "di-handbags",
    "di-crossbody-shoulder-bags",
    "di-tote-bags",
    "di-bucket-bags",
    "di-clutches",
    "di-mini-bags",
    # Specific Accessorize Your Bag leaves before the parent hub.
    "di-acc-bag-jewelry",
    "di-acc-bag-totes",
    "di-acc-bag-mini",
    "di-acc-bag-shoulder",
    "di-acc-bag-bucket",
    "di-acc-bag-clutches",
    "di-acc-bag-key-rings",
    "di-acc-bag-mitzah",
    "di-acc-bag-purse",
    "di-accessorize-bag",
    "di-women-dior-tribales",
    "di-women-rings",
    "di-women-bracelets",
    "di-women-brooches",
    "di-women-necklaces",
    "di-women-earrings",
    "di-women-jewelry-all",
    "di-men-tech-accessories",
    "di-men-pouches",
    "di-men-long-wallets",
    "di-men-compact-wallets",
    "di-men-card-holders",
    "di-women-key-rings",
    "di-women-beach-accessories",
    "di-women-scarves-shawls",
    "di-women-silk-scarves-mitzah",
    "di-women-hair-accessories",
    "di-women-hats-gloves",
    "di-women-belts",
    "di-women-optical-glasses",
    "di-women-sunglasses",
    "di-women-slg-tech",
    "di-women-pouches",
    "di-women-wallets",
    "di-women-card-holders",
    "di-men-sunglasses",
    "di-men-belts",
    "di-men-ties-pocket-squares",
    "di-men-scarves",
    "di-men-hats-gloves",
    "di-men-socks",
    "di-men-fashion-jewelry",
    "di-men-silver-jewelry",
    "di-men-key-rings",
    "di-men-charm-jewelry",
    "di-men-lifestyle",
    "di-men-acc-tech",
    "di-men-pet-accessories",
    "di-men-sneakers",
    "di-men-sandals-mules",
    "di-men-loafers",
    "di-men-lace-ups",
    "di-men-boots",
    "di-women-pumps",
    "di-women-sandals",
    "di-women-loafers-flats",
    "di-women-ballerinas",
    "di-women-sneakers",
    "di-women-boots",
    "di-women-homewear-lingerie",
    "di-women-swimsuits",
    "di-women-tshirts",
    "di-women-shirts",
    "di-women-sweaters-cardigans",
    "di-women-dresses",
    "di-women-skirts",
    "di-women-trousers-shorts",
    "di-women-denim",
    "di-women-coats",
    "di-women-jackets",
    "di-men-crossbody-shoulder-bags",
    "di-men-backpacks",
    "di-men-small-bags",
    "di-men-tote-bags",
    "di-men-travel-bags",
    "di-men-briefcases",
    "di-men-accessorize-bag",
    "di-tableware-all",
    "di-objects-all",
    "di-decor-all",
    "di-textile-all",
    "di-jewelry-all",
    "di-women-jewelry-all",
    "di-timepieces-all",
    "di-bags-all",
    "di-men-bags-all",
    "di-men-slg-all",
    "di-women-slg-all",
    "di-women-acc-all",
    "di-men-acc-all",
    "di-men-shoes-all",
    "di-women-shoes-all",
    "di-women-rtw-all",
]
_LEAF_RANK = {lid: i for i, lid in enumerate(LEAF_PREF)}


def list_price_from_variants(variants: list[dict], fallback: int = 0) -> int:
    prices = [
        int(v["price"])
        for v in variants
        if isinstance(v.get("price"), (int, float)) and v.get("price") > 0
    ]
    return min(prices) if prices else fallback


def features_from_ko_hit(h: dict | None) -> list[str]:
    if not h:
        return []
    chars = h.get("characteristics") or ""
    if not isinstance(chars, str):
        return []
    return [ln.strip() for ln in chars.replace("\r", "").split("\n") if ln.strip()]


def story_sections_for_di(
    description_ko: str,
    images: list[str],
    *,
    rtw: bool = False,
    features_ko: list[str] | None = None,
    material_ko: str = "",
    madein_ko: str = "",
) -> list[dict]:
    if not images:
        return [{"titleKo": "제품 소개", "bodyKo": description_ko, "image": ""}]
    if rtw:
        detail_body = (
            " · ".join((features_ko or [])[:8])
            if features_ko
            else (
                "Dior 공식 제품 컷으로 확인하는 실루엣·소재·"
                "테일러링 디테일입니다."
            )
        )
        material_body = (
            f"주요 소재: {material_ko}. {madein_ko}."
            if material_ko and madein_ko
            else (f"주요 소재: {material_ko}." if material_ko else madein_ko)
        )
        look_idx = next(
            (i for i, img in enumerate(images) if "look_" in img.lower()),
            None,
        )
        sections: list[dict] = [
            {"titleKo": "제품 소개", "bodyKo": description_ko, "image": images[0]},
        ]
        if len(images) > 3:
            sections.append(
                {
                    "titleKo": "디테일 & 특징",
                    "bodyKo": detail_body,
                    "image": images[min(3, len(images) - 1)],
                }
            )
        if len(images) > 5:
            sections.append(
                {
                    "titleKo": "소재 & 제작",
                    "bodyKo": material_body or detail_body,
                    "image": images[min(5, len(images) - 1)],
                }
            )
        if look_idx is not None:
            sections.append(
                {
                    "titleKo": "디올 룩",
                    "bodyKo": (
                        "Dior 남성 컬렉션 룩과 함께 제안되는 "
                        "스타일링 레퍼런스입니다."
                    ),
                    "image": images[look_idx],
                }
            )
        elif len(images) > 7:
            sections.append(
                {
                    "titleKo": "착용 & 스타일",
                    "bodyKo": (
                        "포멀부터 데일리까지 다양한 룩에 어울리는 "
                        "디올 남성 레디투웨어 실루엣입니다."
                    ),
                    "image": images[min(7, len(images) - 1)],
                }
            )
        return sections
    sections = [
        {"titleKo": "제품 소개", "bodyKo": description_ko, "image": images[0]},
    ]
    if len(images) > 4:
        sections.append(
            {
                "titleKo": "디테일",
                "bodyKo": (
                    "Dior 공식 제품 컷으로 확인하는 실루엣·소재·"
                    "시그니처 장식 디테일입니다."
                ),
                "image": images[4],
            }
        )
    if len(images) > 8:
        sections.append(
            {
                "titleKo": "착용 & 스타일",
                "bodyKo": (
                    "데일리부터 트래블까지 다양한 룩에 어울리는 "
                    "디올 백 실루엣입니다."
                ),
                "image": images[min(8, len(images) - 1)],
            }
        )
    return sections


def prefer_leaf(collections: list[str], fallback: str) -> tuple[str, list[str]]:
    """Return (subcategory, reordered collections) preferring specific leaves."""
    cols = list(dict.fromkeys(collections or []))
    leaf_cols = [c for c in cols if c in _LEAF_RANK]
    if not leaf_cols:
        leaf = fallback if fallback in _LEAF_RANK else (fallback or "di-tableware-all")
        if leaf not in cols:
            cols.append(leaf)
        return leaf, cols
    best = min(leaf_cols, key=lambda c: _LEAF_RANK[c])
    parents = [c for c in cols if c not in _LEAF_RANK]
    ordered = parents + sorted(leaf_cols, key=lambda c: _LEAF_RANK[c])
    return best, list(dict.fromkeys(ordered))


def load_accessorize_leaf_by_id() -> dict[str, str]:
    """Map product id / sku keys → specific Accessorize Your Bag leaf (di-acc-bag-*)."""
    if not ACCESSORIZE_RAW.is_file():
        return {}
    raw = json.loads(ACCESSORIZE_RAW.read_text())
    out: dict[str, str] = {}

    def put(key: str | None, leaf: str) -> None:
        if not key:
            return
        out[str(key)] = leaf
        out[str(key).upper()] = leaf
        out[str(key).lower()] = leaf

    for row in raw.get("products") or []:
        leaf = row.get("leaf") or ""
        if not (isinstance(leaf, str) and leaf.startswith(ACC_BAG_LEAF_PREFIX)):
            continue
        put(row.get("id"), leaf)
        sku = row.get("sku") or ""
        put(sku, leaf)
        put(sku.replace("_TU", ""), leaf)
        if sku:
            put(f"di-{slugify(sku.replace('_TU', ''))}", leaf)
    return out


def with_accessorize_leaf(
    collections: list[str],
    *,
    product_id: str | None = None,
    sku: str | None = None,
    existing_cols: list[str] | None = None,
    leaf_by_id: dict[str, str] | None = None,
) -> list[str]:
    """Keep specific accessorize leaves across bags-women merges that only tag the hub."""
    cols = list(dict.fromkeys(collections or []))
    # Preserve any leaf already on the catalog row.
    for c in existing_cols or []:
        if isinstance(c, str) and c.startswith(ACC_BAG_LEAF_PREFIX) and c not in cols:
            cols.append(c)
    lookup = leaf_by_id or {}
    leaf = None
    for key in (product_id, sku, (sku or "").replace("_TU", "")):
        if not key:
            continue
        leaf = lookup.get(key) or lookup.get(str(key).upper()) or lookup.get(str(key).lower())
        if leaf:
            break
    if leaf:
        if leaf not in cols:
            cols.append(leaf)
        if "di-accessorize-bag" not in cols:
            cols.append("di-accessorize-bag")
    return cols


def load_raw() -> dict[str, dict]:
    by: dict[str, dict] = {}
    for path in RAW_PATHS:
        if not path.is_file():
            continue
        raw = json.loads(path.read_text())
        is_essentials = path.name == "di-men-essentials-catalog-raw.json"
        for row in raw.get("products") or []:
            code = row.get("id")
            if not code or not row.get("images"):
                continue
            prev = by.get(code)
            if prev:
                if is_essentials:
                    # Essentials hub is authoritative for shoes/RTW/accessories routing.
                    cols = list(dict.fromkeys(row.get("collections") or []))
                    merged = {**prev, **row, "collections": cols}
                    if "di-men-essentials" not in merged["collections"]:
                        merged["collections"].append("di-men-essentials")
                else:
                    cols = list(
                        dict.fromkeys(
                            (prev.get("collections") or [])
                            + (row.get("collections") or [])
                        )
                    )
                    merged = {**prev, **row, "collections": cols}
                    # Don't let later category raws wipe an Essentials route.
                    if prev.get("essentialsBucket") and "di-men-essentials" in (
                        prev.get("collections") or []
                    ):
                        merged["collections"] = list(
                            dict.fromkeys(prev.get("collections") or [])
                        )
                        merged["leafId"] = prev.get("leafId") or merged.get("leafId")
                        merged["leafLabel"] = prev.get("leafLabel") or merged.get(
                            "leafLabel"
                        )
                        merged["leafLabelKo"] = prev.get("leafLabelKo") or merged.get(
                            "leafLabelKo"
                        )
                        merged["essentialsBucket"] = prev.get("essentialsBucket")
                if len(prev.get("images") or []) > len(merged.get("images") or []):
                    merged["images"] = prev["images"]
                by[code] = merged
            else:
                by[code] = row
    return by


def fetch_ko_one(code: str) -> dict | None:
    oid = dior_code_to_object_id(code)
    params = urllib.parse.urlencode(
        {
            "query": code.replace("_", ""),
            "hitsPerPage": 8,
            "attributesToRetrieve": "*",
        }
    )
    body = json.dumps(
        {"requests": [{"indexName": ALGOLIA_MERCH_INDEX_KO, "params": params}]}
    ).encode()
    hits = algolia_merch_post(body, timeout=30)["results"][0].get("hits") or []
    ko_hit = None
    for h in hits:
        if h.get("objectID") == oid:
            ko_hit = h
            break
    merch_hit = None
    try:
        merch_hit = algolia_merch_hits_by_codes([code]).get(code)
    except Exception:
        merch_hit = None
    if merch_hit and ko_hit:
        merged = dict(merch_hit)
        merged.update(ko_hit)
        if not isinstance(merged.get("variants"), list) or not merged.get("variants"):
            merged["variants"] = merch_hit.get("variants") or []
        if not merged.get("characteristics"):
            merged["characteristics"] = merch_hit.get("characteristics")
        if not merged.get("material"):
            merged["material"] = merch_hit.get("material")
        if not merged.get("madein"):
            merged["madein"] = merch_hit.get("madein")
        return merged
    return ko_hit or merch_hit


@functools.lru_cache(maxsize=None)
def translate(text: str) -> str:
    s = re.sub(r"\s+", " ", (text or "").strip())
    if not s:
        return ""
    if is_good_korean(s):
        return s
    try:
        from deep_translator import GoogleTranslator

        tr = GoogleTranslator(source="en", target="ko")
    except Exception:
        from ko_qa import gtx_translate, translation_disabled

        for attempt in range(4):
            # Once the shared breaker trips every call fails fast; retrying
            # with sleeps per colour label stalled the weekly sync for hours.
            if translation_disabled():
                break
            try:
                ko = gtx_translate(s)
                if is_good_korean(ko):
                    return ko
            except Exception:
                time.sleep(3 * (attempt + 1))
        return ""
    for attempt in range(4):
        try:
            ko = tr.translate(s[:4500])
            if is_good_korean(ko):
                return ko
        except Exception as e:
            print(f"  tr err: {e}", flush=True)
            time.sleep(4 * (attempt + 1))
    return ""


TITLE_PHRASE_KO = {
    "Book:": "도서:",
    "Set of Three Scented Mini Candles": "센티드 미니 캔들 3개 세트",
    "Dioriviera": "디올리비에라",
    "Lady Dior": "레이디 디올",
    "DiorTravel": "디올트래블",
    "Walk'n'Dior": "워크앤디올",
    "J'Adior": "J'Adior",
    "Dior Cœur": "디올 쿠르",
    "Dior Chrono": "디올 크로노",
    "Diorly": "디올리",
    "D-Quest": "D-Quest",
    "D-Town": "D-Town",
    "Belle Dior": "벨 디올",
    "Dior Flora": "디올 플로라",
    "Dior Nymphéas": "디올 님페아",
    "Dior Bloom": "디올 블룸",
    "Dior Qixi": "디올 칠석",
    "Dior Dentelle": "디올 당텔",
    "Dior Aurore": "디올 오로르",
    "Dior Palais": "디올 팔레",
    "Dior Ride": "디올 라이드",
    "Dior Black Suit": "디올 블랙수트",
    "DiorBlackSuit": "디올 블랙수트",
    "DiorTag": "디올태그",
    "Dior Timeless": "디올 타임리스",
    "Dior Or": "디올 오르",
    "Dio(r)evolution": "디오(레볼루션)",
    "Dior Infini": "디올 인피니",
    "Dior Avenue": "디올 애비뉴",
    "Inside Dior Avenue": "인사이드 디올 애비뉴",
    "Dior Treasures": "디올 트레저",
    "Dior Infini Tartan": "디올 인피니 타탄",
    "Diortwin": "디올트윈",
    "Dior Jardin": "디올 자르댕",
    "Voyageur": "보야주르",
    "Sun Stripes": "선 스트라이프",
    "Heeled Thong Sandal": "힐드 통 샌들",
    "Heeled Slingback Sandal": "힐드 슬링백 샌들",
    "Heeled Sandal": "힐드 샌들",
    "Heeled Slide": "힐드 슬라이드",
    "Wedge Sandal": "웨지 샌들",
    "Slingback Sandal": "슬링백 샌들",
    "Slingback Pump": "슬링백 펌프스",
    "Pump": "펌프스",
    "Ballet Flat": "발레 플랫",
    "Triangle Scarf": "트라이앵글 스카프",
    "Denim Shawl": "데님 숄",
    "Reversible Scarf": "리버서블 스카프",
    "Platform Sneaker": "플랫폼 스니커즈",
    "Platform Sandal": "플랫폼 샌들",
    "Sneaker": "스니커즈",
    "Swim Shorts": "스윔 쇼츠",
    "T-Shirt": "티셔츠",
    "Windbreaker": "윈드브레이커",
    "Jacket": "재킷",
    "Shirt": "셔츠",
    "Pants": "팬츠",
    "Shorts": "쇼츠",
    "Sarong": "사롱",
    "Passport Cover": "패스포트 커버",
    "Coin Purse": "코인 퍼스",
    "Slim Wallet": "슬림 월렛",
    "Long Wallet": "롱 월렛",
    "Wallet": "월렛",
    "Zipped Pouch": "지퍼 파우치",
    "Pouch": "파우치",
    "Travel Kit": "트래블 키트",
    "Zipped Key Case": "지퍼 키 케이스",
    "Belt": "벨트",
    "Bucket Hat": "버킷 햇",
    "Large Brim Hat": "라지 브림 햇",
    "Small Brim Hat": "스몰 브림 햇",
    "Slide": "슬라이드",
    "Square Scarf": "스퀘어 스카프",
    "Chelsea Boot": "첼시 부츠",
    "Heeled Boot": "힐드 부츠",
    "Ankle Boot": "앵클 부츠",
    "Mule": "뮬",
    "Loafer": "로퍼",
    "Derby shoe": "더비 슈즈",
    "Oxford Shoe": "옥스퍼드 슈즈",
    "Cloche": "클로슈",
    "Visor": "바이저",
    "Mitzah": "미차",
    "Pumps": "펌프스",
    "Sandals": "샌들",
    "Sneakers": "스니커즈",
    "Bio-Acetate": "바이오 아세테이트",
    "BioAcetate": "바이오 아세테이트",
    "Bag Charm": "백 참",
    "Earrings": "이어링",
    "Bangle": "뱅글",
    "Bracelet": "브레이슬릿",
    "Scented Candle": "센티드 캔들",
    "Portable Lantern": "포터블 랜턴",
}


def translate_title(text: str) -> str:
    s = re.sub(r"\s+", " ", (text or "").strip())
    if not s or has_hangul(s):
        return s
    out = s
    for en in sorted(TITLE_PHRASE_KO, key=len, reverse=True):
        out = out.replace(en, TITLE_PHRASE_KO[en])
    if has_hangul(out):
        return out
    ko = translate(s)
    if ko and is_good_korean(ko):
        return ko
    return ko or s


def needs_korean_title(text: str | None) -> bool:
    s = (text or "").strip()
    if not s:
        return True
    return not has_hangul(s)


def needs_korean_text(text: str | None) -> bool:
    s = (text or "").strip()
    if not s:
        return True
    return not is_good_korean(s)


def translated_color_label(label: str | None) -> str:
    s = (label or "").strip()
    if not s:
        return "기본"
    if has_hangul(s):
        return s
    hits = translate.cache_info().hits
    ko = translate(s) or s
    if translate.cache_info().hits == hits:
        time.sleep(0.3)
    return ko.strip() or s


def di_variant_sort_key(size: str | None) -> tuple:
    s = str(size or "").strip()
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    if m:
        return (0, float(m.group(1)), s)
    order = ["XXXS", "XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL", "4XL"]
    su = s.upper()
    if su in order:
        return (1, order.index(su), s)
    return (2, s)


def tags_for(collections: list[str], leaf: str) -> list[str]:
    tags = ["dior", "디올"]
    cols = collections + [leaf]
    if any(c in TIMEPIECEISH for c in cols):
        tags += ["watches", "timepieces", "시계", "타임피스"]
    elif any(c in WOMEN_SHOESISH for c in cols) or any(c in MEN_SHOESISH for c in cols):
        tags += ["shoes", "슈즈", "footwear"]
        if any(c in WOMEN_SHOESISH for c in cols):
            tags += ["여성"]
        if any(c in MEN_SHOESISH for c in cols):
            tags += ["남성", "sneakers"]
    elif any(c in BAGISH for c in cols):
        tags += ["bags", "handbags", "가방", "핸드백"]
    elif any(c in WOMEN_RTWISH for c in cols):
        tags += ["luxury", "rtw", "ready-to-wear", "의류", "여성"]
    elif any(c in RTWISH for c in cols):
        tags += ["luxury", "rtw", "ready-to-wear", "의류", "남성"]
    elif any(c in WOMEN_SLGISH for c in cols):
        tags += ["slg", "small leather goods", "악세서리", "여성", "wallet", "card holder"]
    elif any(c in WOMEN_ACCISH for c in cols):
        tags += ["accessories", "악세서리", "여성"]
    elif any(c in MEN_SLGISH for c in cols):
        tags += ["slg", "small leather goods", "악세서리", "남성", "wallet", "card holder"]
    elif any(c in MEN_ACCISH for c in cols):
        tags += ["accessories", "악세서리", "남성"]
    elif any(c in JEWELRYISH for c in cols):
        tags += ["jewelry", "jewellery", "쥬얼리"]
    else:
        tags += ["maison"]
    if any(
        "tableware" in c
        or c.startswith("di-plates")
        or c.startswith("di-glass")
        or c.startswith("di-carafe")
        or c.startswith("di-tea")
        or c.startswith("di-cutlery")
        for c in cols
    ):
        tags += ["tableware", "테이블웨어"]
    if any(c in OBJECTISH for c in cols):
        tags += ["objects", "오브젝트"]
    if any(c in DECORISH for c in cols):
        tags += ["decor", "데코"]
    if any(c in TEXTILEISH for c in cols):
        tags += ["textile", "텍스타일", "텍스타일즈"]
    return list(dict.fromkeys(tags))


def _category_for(collections: list[str], leaf: str, fallback: str = "accessories") -> str:
    cols = collections + [leaf]
    if any(c in TIMEPIECEISH for c in cols):
        return "watches"
    # Shoes win over bags: men's sneaker PDPs also carry travel-bag crumbs.
    if any(c in SHOESISH for c in cols):
        return "shoes"
    if any(c in BAGISH for c in cols):
        return "bags"
    if any(c in RTWISH for c in cols):
        return "luxury"
    return fallback


def refresh_existing(
    existing: dict,
    row: dict,
    *,
    leaf_by_id: dict[str, str] | None = None,
) -> dict:
    images = [img for img in (row.get("images") or []) if img]
    image = images[0]
    raw_leaf = row.get("leafId") or existing.get("subcategory") or "di-tableware-all"
    collections = list(dict.fromkeys(row.get("collections") or existing.get("diCollections") or []))
    if raw_leaf not in collections:
        collections.append(raw_leaf)
    collections = with_accessorize_leaf(
        collections,
        product_id=existing.get("id"),
        sku=existing.get("sku") or row.get("id") or row.get("sku"),
        existing_cols=list(existing.get("diCollections") or []),
        leaf_by_id=leaf_by_id,
    )
    leaf, collections = prefer_leaf(collections, raw_leaf)
    gbp = row.get("gbpPrice")
    try:
        gbp_f = float(gbp) if gbp is not None else float(existing.get("gbpPrice") or 0)
    except (TypeError, ValueError):
        gbp_f = 0.0
    price = gbp_to_krw(gbp_f) if gbp_f else 0
    if not gbp_f:
        # A blocked PDP must not wipe a known list price down to 0원.
        try:
            prev_gbp = float(existing.get("gbpPrice") or 0)
        except (TypeError, ValueError):
            prev_gbp = 0.0
        if prev_gbp > 0:
            gbp_f = prev_gbp
            price = int(existing.get("price") or gbp_to_krw(gbp_f))
    p = dict(existing)
    p["images"] = images
    p["image"] = image
    p["gbpPrice"] = gbp_f
    p["diCollections"] = collections
    p["subcategory"] = leaf
    p["category"] = _category_for(collections, leaf, p.get("category") or "accessories")
    p["tags"] = tags_for(collections, leaf)
    p["sourceUrl"] = row.get("url") or p.get("sourceUrl") or ""
    beltish = is_di_belt_leaf(leaf, collections)
    if p.get("variants"):
        new_vars: list[dict] = []
        for v in p["variants"]:
            vv = dict(v)
            vv["images"] = images
            vv["image"] = image
            vv["gbpPrice"] = gbp_f
            vv["price"] = price
            vv["diCollections"] = collections
            vv["sourceUrl"] = p["sourceUrl"]
            vv["colorNameKo"] = translated_color_label(vv.get("colorNameKo"))
            if beltish:
                sz = format_di_belt_size(vv.get("size"))
                vv["size"] = sz
                vv["name"] = sz
                vv["nameKo"] = sz
            new_vars.append(vv)
        p["variants"] = sorted(
            new_vars,
            key=lambda v: di_variant_sort_key(v.get("size")),
        )
    if needs_korean_title(p.get("nameKo")):
        p["nameKo"] = translate_title(row.get("title") or p.get("name") or "") or p.get("nameKo") or p.get("name") or ""
        time.sleep(0.6)
    p["price"] = list_price_from_variants(p.get("variants") or [], price)
    # Preserve first-seen catalogue date so homepage 최신등록순 is not wiped on weekly merge.
    if not p.get("registeredAt"):
        p["registeredAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    normalize_di_product_prices(p, gbp_f if gbp_f else None)
    if beltish:
        chart = size_chart_for_di_belts(p.get("variants") or [])
        if chart:
            p["sizeChart"] = chart
        elif (p.get("sizeChart") or {}).get("id") == "di-belts":
            p.pop("sizeChart", None)
    elif any(c in WOMEN_RTWISH for c in collections + [leaf]):
        chart = size_chart_for_di_womens_rtw(
            p.get("variants") or [],
            leaf_id=leaf,
            title_en=p.get("name") or "",
        )
        if chart:
            p["sizeChart"] = chart
    elif any(c in RTWISH for c in collections + [leaf]):
        chart = size_chart_for_di_mens_rtw(
            p.get("variants") or [],
            leaf_id=leaf,
            title_en=p.get("name") or "",
        )
        if chart:
            p["sizeChart"] = chart
    elif any(c in WOMEN_SHOESISH for c in collections + [leaf]):
        p["sizeChart"] = size_chart_for_di_womens_shoes()
    elif any(c in MEN_SHOESISH for c in collections + [leaf]):
        p["sizeChart"] = size_chart_for_di_mens_shoes()
    return p


def build_new(
    row: dict,
    idx: int,
    h: dict | None,
    *,
    leaf_by_id: dict[str, str] | None = None,
) -> dict:
    h = h or {}
    images = [img for img in (row.get("images") or []) if img]
    image = images[0]
    sku = row["id"]
    pid = f"di-{slugify(sku)}"
    gbp = row.get("gbpPrice")
    try:
        gbp_f = float(gbp) if gbp is not None else 0.0
    except (TypeError, ValueError):
        gbp_f = 0.0
    price = gbp_to_krw(gbp_f) if gbp_f else 0
    raw_leaf = row.get("leafId") or "di-tableware-all"
    collections = list(dict.fromkeys(row.get("collections") or []))
    if raw_leaf not in collections:
        collections.append(raw_leaf)
    collections = with_accessorize_leaf(
        collections,
        product_id=pid,
        sku=sku,
        leaf_by_id=leaf_by_id,
    )
    leaf, collections = prefer_leaf(collections, raw_leaf)
    color = row.get("color") or {}
    title_en = (row.get("title") or sku).strip()

    title_ko = (h.get("title") or h.get("name") or "").strip()
    sub_ko = (h.get("subtitle") or "").strip()
    desc_ko = re.sub(r"\s+", " ", (h.get("description") or "").strip())

    if not title_ko or not is_good_korean(title_ko):
        title_ko = translate_title(title_en) or title_en
        time.sleep(0.7)
    if not desc_ko or en_ratio(desc_ko) > 0.45:
        en = ((row.get("details") or {}).get("paragraphs") or [""])[0]
        desc_ko = translate(en) or en
        time.sleep(0.7)
    if (row.get("subtitle") or "") and (not sub_ko or not is_good_korean(sub_ko)):
        sub_ko = translate(row.get("subtitle") or "")
        time.sleep(0.5)

    parts: list[str] = []
    if sub_ko and is_good_korean(sub_ko):
        parts.append(sub_ko)
    if desc_ko:
        parts.append(desc_ko)
    description_ko = "\n\n".join(parts)

    color_ko = None
    if isinstance(h.get("color"), dict):
        color_ko = h["color"].get("label")
    color_ko = translated_color_label(color_ko or color.get("label") or "기본")
    color_key = color.get("code") or "default"
    source_url = row.get("url") or ""

    beltish = is_di_belt_leaf(leaf, collections)
    variants: list[dict] = []
    raw_vars = h.get("variantsWithStocks")
    stock_known = isinstance(raw_vars, list) and bool(raw_vars)
    if not stock_known:
        raw_vars = h.get("variants") if isinstance(h.get("variants"), list) else []
    for vv in raw_vars:
        if not isinstance(vv, dict):
            continue
        sz = str(vv.get("sizeFormatted") or vv.get("size") or "").strip()
        if sz.upper().startswith("T") and sz[1:].isdigit():
            sz = sz[1:]
        if not sz or sz.upper() in ("OS", "ONE SIZE", "TU", "U", "ONESIZE"):
            continue
        if beltish:
            sz = format_di_belt_size(sz)
        v_gbp = algolia_variant_gbp(vv.get("price") if isinstance(vv.get("price"), dict) else None, gbp_f)
        in_stock = True
        if stock_known:
            stock = vv.get("stock") if isinstance(vv.get("stock"), dict) else {}
            if "hasStock" in stock:
                in_stock = bool(stock.get("hasStock"))
            elif isinstance(stock.get("stockUnits"), (int, float)):
                in_stock = stock.get("stockUnits") > 0
        variants.append(
            {
                "id": f"{pid}-sz-{slugify(sz, max_len=24)}",
                "name": sz,
                "nameKo": sz,
                "sku": str(vv.get("sku") or row.get("sku") or sku),
                "gbpPrice": v_gbp,
                "price": gbp_to_krw(v_gbp) if v_gbp else price,
                "image": image,
                "images": images,
                "sourceUrl": source_url,
                "inStock": in_stock,
                "colorKey": color_key,
                "colorNameKo": color_ko,
                "size": sz,
                "diCollections": collections,
            }
        )
    if variants:
        variants = sorted(variants, key=lambda v: di_variant_sort_key(v.get("size")))
    else:
        variants = [
            {
                "id": f"{pid}-os",
                "name": "One Size",
                "nameKo": "원 사이즈",
                "sku": str(row.get("sku") or sku),
                "gbpPrice": gbp_f,
                "price": price,
                "image": image,
                "images": images,
                "sourceUrl": source_url,
                "inStock": True,
                "colorKey": color_key,
                "colorNameKo": color_ko,
                "size": "OS",
                "diCollections": collections,
            }
        ]
    product = {
        "id": pid,
        "name": title_en,
        "nameKo": title_ko,
        "brand": "Dior",
        "category": _category_for(collections, leaf, "accessories"),
        "subcategory": leaf,
        "diCollections": collections,
        "tags": tags_for(collections, leaf),
        "descriptionKo": description_ko,
        "image": image,
        "images": images,
        "accent": ACCENTS[idx % len(ACCENTS)],
        "gbpPrice": gbp_f,
        "price": list_price_from_variants(variants, price),
        "sku": sku,
        "sourceUrl": source_url,
        "registeredAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "variants": variants,
        "storySections": story_sections_for_di(
            description_ko or title_ko,
            images,
            rtw=any(c in RTWISH or c in SHOESISH for c in collections + [leaf]),
        ),
    }
    ensure_official_english_name(product, title_en)
    feats = features_from_ko_hit(h)
    if feats:
        product["featuresKo"] = feats
    if beltish:
        chart = size_chart_for_di_belts(variants)
        if chart:
            product["sizeChart"] = chart
    elif any(c in WOMEN_RTWISH for c in collections + [leaf]):
        chart = size_chart_for_di_womens_rtw(
            variants,
            leaf_id=leaf,
            title_en=title_en,
        )
        if chart:
            product["sizeChart"] = chart
    elif any(c in RTWISH for c in collections + [leaf]):
        chart = size_chart_for_di_mens_rtw(
            variants,
            leaf_id=leaf,
            title_en=title_en,
        )
        if chart:
            product["sizeChart"] = chart
    elif any(c in WOMEN_SHOESISH for c in collections + [leaf]):
        product["sizeChart"] = size_chart_for_di_womens_shoes()
    elif any(c in MEN_SHOESISH for c in collections + [leaf]):
        product["sizeChart"] = size_chart_for_di_mens_shoes()
    normalize_di_product_prices(product, gbp_f if gbp_f else None)
    return product


def main() -> None:
    by_raw = load_raw()
    prev = json.loads(CAT.read_text()) if CAT.is_file() else []
    prev_by = {p["sku"]: p for p in prev if p.get("sku")}
    leaf_by_id = load_accessorize_leaf_by_id()
    print(
        f"raw={len(by_raw)} prev={len(prev_by)} accessorizeLeaves={len(set(leaf_by_id.values()))}",
        flush=True,
    )

    need = [
        c
        for c in by_raw
        if not (
            prev_by.get(c)
            and is_good_korean(prev_by[c].get("descriptionKo") or "")
            and is_good_korean(prev_by[c].get("nameKo") or "")
        )
    ]
    print(f"need enrich {len(need)}", flush=True)

    ko: dict[str, dict] = {}
    for i, code in enumerate(need, 1):
        h = fetch_ko_one(code)
        if h:
            ko[code] = h
        if i % 15 == 0:
            print(f"  ko {i}/{len(need)} hits={len(ko)}", flush=True)
            time.sleep(1.5)
        else:
            time.sleep(0.25)
    print(f"ko hits {len(ko)}", flush=True)

    out: list[dict] = []
    for i, (code, row) in enumerate(by_raw.items()):
        existing = prev_by.get(code)
        if (
            existing
            and is_good_korean(existing.get("descriptionKo") or "")
            and is_good_korean(existing.get("nameKo") or "")
        ):
            out.append(refresh_existing(existing, row, leaf_by_id=leaf_by_id))
        else:
            out.append(build_new(row, i, ko.get(code), leaf_by_id=leaf_by_id))
        if (i + 1) % 40 == 0:
            print(f"built {i+1}/{len(by_raw)}", flush=True)

    # Final pass for remaining EN
    bad = [
        p
        for p in out
        if not is_good_korean(p.get("descriptionKo") or "")
        or needs_korean_title(p.get("nameKo"))
    ]
    print(f"translate remaining {len(bad)}", flush=True)
    for i, p in enumerate(bad, 1):
        row = by_raw[p["sku"]]
        if needs_korean_title(p.get("nameKo")):
            p["nameKo"] = translate_title(row.get("title") or p.get("name") or "") or p["nameKo"]
            time.sleep(0.8)
        ensure_official_english_name(p, row.get("title") or p.get("name"))
        en = ((row.get("details") or {}).get("paragraphs") or [""])[0]
        sub = row.get("subtitle") or ""
        parts: list[str] = []
        if sub:
            sk = translate(sub)
            time.sleep(0.6)
            if is_good_korean(sk):
                parts.append(sk)
        dk = translate(en)
        time.sleep(0.9)
        if is_good_korean(dk):
            parts.append(dk)
        if parts:
            p["descriptionKo"] = "\n\n".join(parts)
            if p.get("storySections"):
                p["storySections"][0]["bodyKo"] = p["descriptionKo"]
        print(
            f"[{i}/{len(bad)}] {p['sku']} ok={is_good_korean(p.get('descriptionKo') or '')}",
            flush=True,
        )
        if i % 8 == 0:
            CAT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
            print("--- pause 25s ---", flush=True)
            time.sleep(25)

    raw_gbp = {
        code: float(row["gbpPrice"])
        for code, row in by_raw.items()
        if row.get("gbpPrice") is not None
    }
    for p in out:
        normalize_di_product_prices(p, raw_gbp.get(str(p.get("sku") or "")))
        demote_non_bag(p)
    CAT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    # Keep di-catalog.ts tiny (JSON import) — embedding 1000+ SKUs inline OOMs Cursor/Vercel.
    OUT_TS.write_text(
        "/* Auto-generated — do not edit */\n"
        'import type { Product } from "@/data/product-types";\n'
        'import data from "./di-catalog.json";\n'
        "\n"
        "/** Dior Maison + Jewelry + Bags catalog (JSON import keeps TS small). */\n"
        "export const diCatalogProducts = data as unknown as Product[];\n"
    )
    good = sum(
        1
        for p in out
        if is_good_korean(p.get("descriptionKo") or "")
        and is_good_korean(p.get("nameKo") or "")
    )
    bad_prices = di_price_anomalies(out)
    print(f"DONE {len(out)} good={good} price_anomalies={len(bad_prices)}", flush=True)
    if bad_prices:
        for pid, gbp, pr, exp, vgbp in bad_prices[:15]:
            print(
                f"  price bad: {pid} gbp={gbp} krw={pr} expected={exp} var_gbp={vgbp}",
                flush=True,
            )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
