#!/usr/bin/env python3
"""Import the official Barbour UK men, women, and kids ranges into ba-catalog.

Reuses the International pipeline: Demandware grid + Product-Variation, official
JPEG packshots under public/products/ba-pdp, Korean copy, and
round_1000(GBP × 1800 × 1.05 + 20,000). Existing International SKUs keep their
copy and photos; this run refreshes their price, sizes, and stock.

  python3 scripts/import-ba-uk.py crawl
  python3 scripts/import-ba-uk.py scrape
  python3 scripts/import-ba-uk.py images
  python3 scripts/import-ba-uk.py build
  python3 scripts/import-ba-uk.py dogs
"""
from __future__ import annotations

import html as html_lib
import importlib.util
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from catalog_copy import repair_name_en, repair_name_ko  # noqa: E402
from ko_qa import gtx_translate, is_good_korean  # noqa: E402

_SPEC = importlib.util.spec_from_file_location(
    "import_ba_international", ROOT / "scripts/import-ba-international.py"
)
intl = importlib.util.module_from_spec(_SPEC)
assert _SPEC.loader is not None
_SPEC.loader.exec_module(intl)


def _gtx_once(text: str) -> str:
    import urllib.parse
    import urllib.request

    q = urllib.parse.quote(text[:4500])
    url = (
        "https://translate.googleapis.com/translate_a/single"
        f"?client=gtx&sl=en&tl=ko&dt=t&q={q}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=12) as r:
        data = json.loads(r.read().decode())
    return "".join(part[0] for part in data[0] if part and part[0])


_TR_FRESH = None


def _fresh_chrome(text: str) -> str:
    global _TR_FRESH
    from curl_cffi import requests as cffi_requests

    if _TR_FRESH is None:
        _TR_FRESH = cffi_requests.Session(impersonate="chrome")
    url = (
        "https://clients5.google.com/translate_a/t"
        f"?client=dict-chrome-ex&sl=en&tl=ko&q={cffi_requests.utils.quote(text)}"
    )
    r = _TR_FRESH.get(url, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"chrome status {r.status_code}")
    data = r.json()
    if isinstance(data, list) and data and isinstance(data[0], str):
        return data[0]
    if isinstance(data, list) and data and isinstance(data[0], list):
        return "".join(part[0] for part in data[0] if part and part[0])
    raise RuntimeError("unexpected translate payload")


def _chrome_translate(text: str) -> str:
    """EN→KO. Pace requests so the public endpoints do not 429 mid-import."""
    last = ""
    for attempt in range(5):
        for fn in (_fresh_chrome, _gtx_once):
            try:
                ko = fn(text).strip()
                if ko:
                    time.sleep(0.35)
                    return (
                        ko.replace("Barbour International", "바버 인터내셔널")
                        .replace("Barbour's", "바버의")
                        .replace("Barbour", "바버")
                    )
            except Exception as exc:  # noqa: BLE001
                last = str(exc)
        time.sleep(min(8, 1.2 * (attempt + 1)))
    raise RuntimeError(f"translate failed: {last}")


# Keep the original International chrome translator before monkeypatching.
intl_chrome_translate = intl.chrome_translate


intl.chrome_translate = _chrome_translate

WORK = Path("/tmp/ba-uk-import")
RAW = WORK / "raw"
IMG_ROOT = ROOT / "public/products/ba-pdp"
CATALOG = ROOT / "src/data/ba/ba-catalog.json"
INDEX = WORK / "index.json"
TR_CACHE = WORK / "tr-cache.json"
REPORT = WORK / "report.json"

GRID = intl.GRID
BASE = "https://www.barbour.com"

# Official GB leaves that already exist on Briq, plus kids refinements.
PAGES: list[tuple[str, list[str]]] = [
    ("/gb/mens", ["ba-men"]),
    ("/gb/mens/new-arrivals", ["ba-men", "ba-men-new"]),
    ("/gb/mens/mens-tartan-collection", ["ba-men", "ba-men-tartan"]),
    ("/gb/mens-rainwear", ["ba-men", "ba-men-rainwear"]),
    ("/gb/mens/mens-cosy-edit", ["ba-men", "ba-men-cosy"]),
    ("/gb/mens/jackets", ["ba-men", "ba-men-jackets"]),
    ("/gb/mens/jackets/waxed-jackets", ["ba-men", "ba-men-jackets", "ba-men-waxed"]),
    ("/gb/mens/jackets/quilted-jackets", ["ba-men", "ba-men-jackets", "ba-men-quilted"]),
    ("/gb/mens/mens-jackets-coats/mens-puffer-jackets", ["ba-men", "ba-men-jackets", "ba-men-puffer"]),
    ("/gb/mens/jackets/waterproof-jackets", ["ba-men", "ba-men-jackets", "ba-men-rain-jackets"]),
    ("/gb/mens/jackets/casual-jackets", ["ba-men", "ba-men-jackets", "ba-men-casual-jackets"]),
    ("/gb/mens/jackets/gilets-liners", ["ba-men", "ba-men-jackets", "ba-men-gilets"]),
    ("/gb/mens/jackets/wool-jackets", ["ba-men", "ba-men-jackets", "ba-men-wool-jackets"]),
    ("/gb/mens/clothing/fleeces", ["ba-men", "ba-men-jackets", "ba-men-fleeces"]),
    ("/gb/mens/clothing", ["ba-men", "ba-men-clothing"]),
    ("/gb/mens/clothing/t-shirts", ["ba-men", "ba-men-clothing", "ba-men-tshirts"]),
    ("/gb/mens/clothing/shirts", ["ba-men", "ba-men-clothing", "ba-men-shirts"]),
    ("/gb/mens/clothing/polo-shirts", ["ba-men", "ba-men-clothing", "ba-men-polos"]),
    ("/gb/mens/clothing/overshirts", ["ba-men", "ba-men-clothing", "ba-men-overshirts"]),
    ("/gb/mens/clothing/knitwear", ["ba-men", "ba-men-clothing", "ba-men-knitwear"]),
    ("/gb/mens/mens-clothing/mens-half-zip-quarter-zip-jumpers", ["ba-men", "ba-men-clothing", "ba-men-quarter-zip"]),
    ("/gb/mens/clothing/hoodies-sweatshirts", ["ba-men", "ba-men-clothing", "ba-men-hoodies"]),
    ("/gb/mens/clothing/trousers-shorts", ["ba-men", "ba-men-clothing", "ba-men-trousers"]),
    ("/gb/mens/tailoring-edit", ["ba-men", "ba-men-clothing", "ba-men-tailoring"]),
    ("/gb/mens/mens-collaborations", ["ba-men", "ba-men-collaborations"]),
    ("/gb/mens/collections", ["ba-men", "ba-men-collections"]),
    ("/gb/mens/collections/heritage-plus", ["ba-men", "ba-men-collections", "ba-men-heritage-plus"]),
    ("/gb/mens/mens-collections/heritage-re-engineered", ["ba-men", "ba-men-collections", "ba-men-heritage-re"]),
    ("/gb/mens/collections/modern-heritage", ["ba-men", "ba-men-collections", "ba-men-modern-heritage"]),
    ("/gb/mens/collections/essentials", ["ba-men", "ba-men-collections", "ba-men-essentials"]),
    ("/gb/mens/mens-collections/mens-shirt-department", ["ba-men", "ba-men-collections", "ba-men-shirt-dept"]),
    ("/gb/mens/footwear", ["ba-men", "barbour-shoes", "ba-shoes-men"]),
    ("/gb/mens/footwear/shoes", ["ba-men", "barbour-shoes", "ba-shoes-men", "ba-shoes-men-shoes"]),
    ("/gb/mens/footwear/boots", ["ba-men", "barbour-shoes", "ba-shoes-men", "ba-shoes-men-boots"]),
    ("/gb/mens/footwear/wellingtons", ["ba-men", "barbour-shoes", "ba-shoes-men", "ba-shoes-men-wellingtons"]),
    ("/gb/mens/footwear/slippers", ["ba-men", "barbour-shoes", "ba-shoes-men", "ba-shoes-men-slippers"]),
    ("/gb/mens/accessories", ["ba-men", "barbour-accessories", "ba-acc-men"]),
    ("/gb/mens/accessories/bags-luggage", ["ba-men", "barbour-bags", "ba-bags-men", "ba-acc-men", "ba-acc-men-bags"]),
    ("/gb/mens/accessories/hats-gloves", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-hats"]),
    ("/gb/mens/accessories/caps", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-caps"]),
    ("/gb/mens/accessories/wallets-cardholders", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-wallets"]),
    ("/gb/mens/accessories/belts", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-belts"]),
    ("/gb/mens/accessories/scarves-gloves", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-scarves"]),
    ("/gb/mens/accessories/socks", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-socks"]),
    ("/gb/mens/accessories/hoods", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-hoods"]),
    ("/gb/mens/accessories/fragrance", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-fragrance"]),
    ("/gb/mens/accessories/gift-sets", ["ba-men", "barbour-accessories", "ba-acc-men", "ba-acc-men-gifts"]),
    ("/gb/womens", ["ba-women"]),
    ("/gb/womens/new-arrivals", ["ba-women", "ba-women-new"]),
    ("/gb/womens/women%E2%80%99s-tartan-collection", ["ba-women", "ba-women-tartan"]),
    ("/gb/womens/womens-rainwear", ["ba-women", "ba-women-rainwear"]),
    ("/gb/womens/womens-cosy-edit", ["ba-women", "ba-women-cosy"]),
    ("/gb/womens/jackets", ["ba-women", "ba-women-jackets"]),
    ("/gb/womens/jackets/waxed-jackets", ["ba-women", "ba-women-jackets", "ba-women-waxed"]),
    ("/gb/womens/jackets/quilted-jackets", ["ba-women", "ba-women-jackets", "ba-women-quilted"]),
    ("/gb/womens/womens-jackets/womens-puffer-jackets", ["ba-women", "ba-women-jackets", "ba-women-puffer"]),
    ("/gb/womens/jackets/trench-coats", ["ba-women", "ba-women-jackets", "ba-women-trench"]),
    ("/gb/womens/jackets/waterproof-jackets", ["ba-women", "ba-women-jackets", "ba-women-rain-jackets"]),
    ("/gb/womens/jackets/gilets-liners", ["ba-women", "ba-women-jackets", "ba-women-gilets"]),
    ("/gb/womens/jackets/casual-jackets", ["ba-women", "ba-women-jackets", "ba-women-casual-jackets"]),
    ("/gb/womens/jackets/wool-coats", ["ba-women", "ba-women-jackets", "ba-women-wool-jackets"]),
    ("/gb/womens/clothing/fleeces", ["ba-women", "ba-women-jackets", "ba-women-fleeces"]),
    ("/gb/womens/clothing", ["ba-women", "ba-women-clothing"]),
    ("/gb/womens/clothing/knitwear", ["ba-women", "ba-women-clothing", "ba-women-knitwear"]),
    ("/gb/womens/clothing/cardigans", ["ba-women", "ba-women-clothing", "ba-women-cardigans"]),
    ("/gb/womens/clothing/shirts-blouses", ["ba-women", "ba-women-clothing", "ba-women-shirts"]),
    ("/gb/womens/clothing/skirts", ["ba-women", "ba-women-clothing", "ba-women-skirts"]),
    ("/gb/womens/clothing/dresses", ["ba-women", "ba-women-clothing", "ba-women-dresses"]),
    ("/gb/womens/clothing/hoodies-sweatshirts", ["ba-women", "ba-women-clothing", "ba-women-hoodies"]),
    ("/gb/womens/clothing/t-shirts", ["ba-women", "ba-women-clothing", "ba-women-tshirts"]),
    ("/gb/womens/clothing/co-ords", ["ba-women", "ba-women-clothing", "ba-women-coords"]),
    ("/gb/womens/clothing/trousers", ["ba-women", "ba-women-clothing", "ba-women-trousers"]),
    ("/gb/womens/jackets/blazers", ["ba-women", "ba-women-clothing", "ba-women-blazers"]),
    ("/gb/womens/collaborations", ["ba-women", "ba-women-collaborations"]),
    ("/gb/womens/collaborations/barbour-farm-rio", ["ba-women", "ba-women-collaborations", "ba-women-farm-rio"]),
    ("/gb/womens/collections", ["ba-women", "ba-women-collections"]),
    ("/gb/womens/collections/the-edit", ["ba-women", "ba-women-collections", "ba-women-the-edit"]),
    ("/gb/womens/collections/re-engineered-for-today", ["ba-women", "ba-women-collections", "ba-women-reengineered"]),
    ("/gb/womens/collections/modern-heritage", ["ba-women", "ba-women-collections", "ba-women-modern-heritage"]),
    ("/gb/womens/collections/timeless-classics", ["ba-women", "ba-women-collections", "ba-women-timeless"]),
    ("/gb/womens/footwear", ["ba-women", "barbour-shoes", "ba-shoes-women"]),
    ("/gb/womens/footwear/shoes", ["ba-women", "barbour-shoes", "ba-shoes-women", "ba-shoes-women-shoes"]),
    ("/gb/womens/footwear/boots", ["ba-women", "barbour-shoes", "ba-shoes-women", "ba-shoes-women-boots"]),
    ("/gb/womens/footwear/wellingtons", ["ba-women", "barbour-shoes", "ba-shoes-women", "ba-shoes-women-wellingtons"]),
    ("/gb/womens/footwear/slippers", ["ba-women", "barbour-shoes", "ba-shoes-women", "ba-shoes-women-slippers"]),
    ("/gb/womens/accessories", ["ba-women", "barbour-accessories", "ba-acc-women"]),
    ("/gb/womens/accessories/bags-purses", ["ba-women", "barbour-bags", "ba-bags-women", "ba-acc-women", "ba-acc-women-bags"]),
    ("/gb/womens/accessories/hats-gloves", ["ba-women", "barbour-accessories", "ba-acc-women", "ba-acc-women-hats"]),
    ("/gb/womens/accessories/scarves-wraps", ["ba-women", "barbour-accessories", "ba-acc-women", "ba-acc-women-scarves"]),
    ("/gb/womens/accessories/socks", ["ba-women", "barbour-accessories", "ba-acc-women", "ba-acc-women-socks"]),
    ("/gb/womens/acessories/sunglasses", ["ba-women", "barbour-accessories", "ba-acc-women", "ba-acc-women-sunglasses"]),
    ("/gb/womens/accessories/hoods", ["ba-women", "barbour-accessories", "ba-acc-women", "ba-acc-women-hoods"]),
    ("/gb/womens/accessories/fragrance", ["ba-women", "barbour-accessories", "ba-acc-women", "ba-acc-women-fragrance"]),
    ("/gb/womens/accessories/gift-sets", ["ba-women", "barbour-accessories", "ba-acc-women", "ba-acc-women-gifts"]),
    ("/gb/kids", ["ba-kids"]),
    ("/gb/kids?prefn1=gender&prefv1=Boys", ["ba-kids", "ba-kids-boys"]),
    ("/gb/kids?prefn1=gender&prefv1=Girls", ["ba-kids", "ba-kids-girls"]),
    ("/gb/kids?prefn1=pType&prefv1=Waxed%20Jackets", ["ba-kids", "ba-kids-waxed"]),
    ("/gb/kids?prefn1=pType&prefv1=Quilted%20Jackets", ["ba-kids", "ba-kids-quilted"]),
    ("/gb/kids?prefn1=pType&prefv1=Liners", ["ba-kids", "ba-kids-liners"]),
    ("/gb/kids?prefn1=pType&prefv1=Wellingtons", ["ba-kids", "ba-kids-wellingtons", "barbour-shoes", "ba-shoes-kids"]),
    ("/gb/accessories/umbrellas", ["barbour-accessories", "ba-acc-umbrellas"]),
    ("/gb/accessories/wax-care", ["barbour-accessories", "ba-acc-wax-care"]),
    ("/gb/accessories/care-kits", ["barbour-accessories", "ba-acc-wax-care"]),
    ("/gb/accessories/pin-badges", ["barbour-accessories", "ba-acc-pin-badges"]),
    ("/gb/dogs", ["barbour-accessories", "ba-dogs"]),
    ("/gb/dogs/coats", ["barbour-accessories", "ba-dogs", "ba-dogs-coats"]),
    ("/gb/dogs/bed-blankets", ["barbour-accessories", "ba-dogs", "ba-dogs-beds"]),
    ("/gb/dogs/collars-harnesses", ["barbour-accessories", "ba-dogs", "ba-dogs-collars"]),
    ("/gb/dogs/leads", ["barbour-accessories", "ba-dogs", "ba-dogs-leads"]),
    ("/gb/dogs/toys", ["barbour-accessories", "ba-dogs", "ba-dogs-toys"]),
    ("/gb/dogs/dog-accessories", ["barbour-accessories", "ba-dogs", "ba-dogs-accessories"]),
    ("/gb/gifts/dogs", ["barbour-accessories", "ba-dogs", "ba-gifts", "ba-gifts-dogs"]),
    ("/gb/all-sale/dogs", ["barbour-accessories", "ba-dogs"]),
    ("/gb/gifts", ["barbour-accessories", "ba-gifts"]),
]

DOG_PAGES: list[tuple[str, list[str]]] = [row for row in PAGES if "/dogs" in row[0]]

NAME_KO = list(intl.NAME_KO) + [
    ("Wellington Boots", "웰링턴 부츠"),
    ("Wellingtons", "웰링턴"),
    ("Chelsea Boots", "첼시 부츠"),
    ("Boots", "부츠"),
    ("Slippers", "슬리퍼"),
    ("Loafers", "로퍼"),
    ("Shoes", "슈즈"),
    ("Trainers", "트레이너"),
    ("Trench Coat", "트렌치 코트"),
    ("Wool Coat", "울 코트"),
    ("Wool Jacket", "울 재킷"),
    ("Rain Jacket", "레인 재킷"),
    ("Waterproof", "방수"),
    ("Quilted", "퀼팅"),
    ("Waxed", "왁스"),
    ("Liner", "라이너"),
    ("Gilet", "질레"),
    ("Blazer", "블레이저"),
    ("Cardigan", "가디건"),
    ("Jumper", "점퍼"),
    ("Rollneck", "롤넥"),
    ("Crew Neck", "크루넥"),
    ("V-Neck", "브이넥"),
    ("Half Zip", "하프 집"),
    ("Quarter Zip", "쿼터 집"),
    ("Fleece", "플리스"),
    ("Hoodie", "후디"),
    ("Sweatshirt", "스웨트셔츠"),
    ("Overshirt", "오버셔츠"),
    ("Polo Shirt", "폴로 셔츠"),
    ("T-Shirt", "티셔츠"),
    ("Shirt", "셔츠"),
    ("Blouse", "블라우스"),
    ("Dress", "드레스"),
    ("Skirt", "스커트"),
    ("Trousers", "트라우저"),
    ("Shorts", "쇼츠"),
    ("Jeans", "진"),
    ("Chinos", "치노"),
    ("Beanie", "비니"),
    ("Scarf", "스카프"),
    ("Gloves", "장갑"),
    ("Socks", "양말"),
    ("Belt", "벨트"),
    ("Wallet", "지갑"),
    ("Card Holder", "카드 홀더"),
    ("Holdall", "홀드올"),
    ("Backpack", "백팩"),
    ("Tote", "토트"),
    ("Umbrella", "우산"),
    ("Waxed Dog Coat", "왁스 도그 코트"),
    ("Quilted Dog Coat", "퀼팅 도그 코트"),
    ("Dog Coat", "도그 코트"),
    ("Dog Jumper", "도그 점퍼"),
    ("Dog Shirt", "도그 셔츠"),
    ("Dog Bed", "도그 베드"),
    ("Dog Blanket", "도그 블랭킷"),
    ("Dog Collar", "도그 칼라"),
    ("Dog Harness", "도그 하네스"),
    ("Dog Lead", "도그 리드"),
    ("Dog Toy", "도그 토이"),
    ("Bandana", "반다나"),
    ("Bow Tie", "보타이"),
    ("Harness", "하네스"),
    ("Collar", "칼라"),
    ("Lead", "리드"),
    ("Boys'", "남아"),
    ("Girls'", "여아"),
    ("Children's", "키즈"),
    ("Childrens", "키즈"),
    ("Men's", "남성"),
    ("Women's", "여성"),
    ("Ladies'", "여성"),
    ("Barbour", "바버"),
]


def session():
    return intl.session()


def slug_of(url: str) -> str:
    slug = unquote(url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".html")).lower()
    slug = slug.replace("®", "").replace("™", "")
    return re.sub(r"[^a-z0-9]+", "-", slug).strip("-")


def sku_of(url: str) -> str:
    slug = unquote(url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".html"))
    return slug.rsplit("-", 1)[-1].upper()


def product_urls(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for href in re.findall(r'href="((?:https://www\.barbour\.com)?/gb/[^"?#]+\.html)"', text):
        if href.startswith("/"):
            href = BASE + href
        slug = unquote(href.rsplit("/", 1)[-1])
        sku = slug.removesuffix(".html").rsplit("-", 1)[-1]
        if not re.fullmatch(r"[A-Z]{2,4}\d{4}[A-Z]{2}\d{2,3}", sku):
            continue
        href = href.split("?")[0]
        if href not in seen:
            seen.add(href)
            found.append(href)
    return found


def cgid_of(text: str) -> str | None:
    ids = re.findall(r"Search-UpdateGrid\?cgid=([a-zA-Z0-9_\-]+)", text)
    return ids[0] if ids else None


def crawl_page(s, page: str) -> tuple[str | None, list[str]]:
    url = page if page.startswith("http") else BASE + page
    r = s.get(url, timeout=40, headers={"Accept-Language": "en-GB"})
    if r.status_code != 200:
        print(f"skip {r.status_code} {page}", flush=True)
        return None, []
    cg = cgid_of(r.text)
    urls: list[str] = []
    if cg:
        start = 0
        while start <= 4000:
            gr = s.get(
                f"{GRID}?cgid={cg}&start={start}&sz=96",
                timeout=40,
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": url},
            )
            if gr.status_code != 200:
                break
            batch = product_urls(gr.text)
            new = [u for u in batch if u not in urls]
            if not new:
                break
            urls.extend(new)
            start += 96
            time.sleep(0.04)
    if not urls:
        urls = product_urls(r.text)
    # Filtered kids URLs share cgid=kids; apply the same refinement on the grid.
    if "prefn1=" in page and cg:
        query = page.split("?", 1)[1]
        urls = []
        start = 0
        while start <= 800:
            gr = s.get(
                f"{GRID}?cgid={cg}&{query}&start={start}&sz=96",
                timeout=40,
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": url},
            )
            if gr.status_code != 200:
                break
            batch = product_urls(gr.text)
            new = [u for u in batch if u not in urls]
            if not new:
                break
            urls.extend(new)
            start += 96
    return cg, urls


def crawl(s, pages: list[tuple[str, list[str]]] | None = None) -> dict:
    index: dict[str, dict] = {}
    for page, tags in pages or PAGES:
        cg, urls = crawl_page(s, page)
        index[page] = {"cgid": cg, "urls": urls, "tags": tags}
        print(f"crawl {len(urls):4d} {cg or '-':40} {page}", flush=True)
        time.sleep(0.05)
    urls = sorted({u for rec in index.values() for u in rec["urls"]})
    payload = {"index": index, "urls": urls}
    INDEX.write_text(json.dumps(payload, indent=2))
    print(f"unique {len(urls)}", flush=True)
    return payload


def is_dog_page(page: str) -> bool:
    path = page.split("?", 1)[0]
    return path == "/gb/dogs" or path.startswith("/gb/dogs/") or path.endswith("/dogs") or "/sale/dogs" in path


def is_dog_product(url: str, hits: list[tuple[str, list[str]]], raw: dict | None) -> bool:
    pages = [p for p, _ in hits]
    if any(is_dog_page(p) for p in pages):
        return True
    name = clean_name((raw or {}).get("productName") or "").lower()
    sku = sku_of(url)
    if sku.startswith(("DCO", "DAC")) and any(
        token in name
        for token in (
            "dog",
            "harness",
            "lead",
            "collar",
            "bandana",
            "poop bag",
        )
    ):
        return True
    return False


def dog_leaf(name: str, tags: list[str]) -> str:
    n = name.lower()
    preferred = next((t for t in tags if t.startswith("ba-dogs-")), None)
    if "coat" in n or "jacket" in n or "jumper" in n or "shirt" in n or "gilet" in n:
        return "ba-dogs-coats"
    if "bed" in n or "blanket" in n or "mat" in n:
        return "ba-dogs-beds"
    if "collar" in n or "harness" in n:
        return "ba-dogs-collars"
    if "lead" in n or "leash" in n:
        return "ba-dogs-leads"
    if "toy" in n:
        return "ba-dogs-toys"
    return preferred or "ba-dogs-accessories"


def listed_dog_products(products: list[dict]) -> list[dict]:
    out = []
    for product in products:
        tags = product.get("baCollections") or product.get("tags") or []
        sub = str(product.get("subcategory") or "")
        if "ba-dogs" in tags or sub == "ba-dogs" or sub.startswith("ba-dogs-"):
            out.append(product)
    return out


def scrape(s, urls: list[str]) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for i, url in enumerate(urls, 1):
        sku = sku_of(url)
        dest = RAW / f"{sku}.json"
        if dest.exists() and dest.stat().st_size > 500:
            continue
        try:
            product = intl.fetch_variation(s, sku)
        except Exception as exc:  # noqa: BLE001
            print(f"scrape fail {sku}: {exc}", flush=True)
            continue
        product["_sourceUrl"] = url
        product["_sku"] = sku
        dest.write_text(json.dumps(product))
        if i % 25 == 0 or i == len(urls):
            print(f"scrape {i}/{len(urls)}", flush=True)
        time.sleep(0.04)


def _download_one(url: str) -> str | None:
    """Save official packshots. Skip a 404 gallery frame; keep the rest."""
    sku = sku_of(url)
    raw = json.loads((RAW / f"{sku}.json").read_text())
    folder = IMG_ROOT / slug_of(url)
    folder.mkdir(parents=True, exist_ok=True)
    images = (raw.get("images") or {}).get("large") or []
    if not images:
        return f"no images {sku}"
    s = session()
    saved = 0
    for img in images:
        src = intl.hi_res(img.get("url") or img.get("absURL") or "")
        if not src:
            continue
        dest = folder / f"{saved + 1}.jpg"
        if dest.exists() and dest.stat().st_size > 4000:
            saved += 1
            continue
        ok = False
        for attempt in range(3):
            try:
                r = s.get(src, timeout=40)
                data = r.content
                if r.status_code == 404:
                    break
                if r.status_code == 200 and data[:3] == b"\xff\xd8\xff":
                    dest.write_bytes(data)
                    ok = True
                    break
                if r.status_code == 200 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
                    from io import BytesIO
                    from PIL import Image

                    im = Image.open(BytesIO(data)).convert("RGB")
                    im.save(dest, format="JPEG", quality=92, optimize=True)
                    ok = True
                    break
            except Exception:
                pass
            time.sleep(0.3 * (attempt + 1))
        if ok:
            saved += 1
    if saved == 0:
        return f"image fail {sku}"
    return None


def download_images(urls: list[str]) -> None:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    done = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_download_one, url) for url in urls]
        for fut in as_completed(futures):
            err = fut.result()
            if err:
                print(err, flush=True)
            done += 1
            if done % 25 == 0 or done == len(urls):
                print(f"images {done}/{len(urls)}", flush=True)


def gbp_of(raw: dict) -> float:
    price = raw.get("price") or {}
    sales = (price.get("sales") or {}).get("value")
    if sales is not None:
        return float(sales)
    # Kids jackets publish a size range instead of a single sales price.
    minimum = ((price.get("min") or {}).get("sales") or {}).get("value")
    if minimum is not None:
        return float(minimum)
    raise RuntimeError("missing price")


def clean_name(name: str) -> str:
    text = html_lib.unescape(name or "")
    text = text.replace("®", "").replace("™", "")
    return re.sub(r"\s+", " ", text).strip()


def name_ko(name: str, cache: dict[str, str] | None = None) -> str:
    cache_key = f"name::{name}"
    if cache is not None and cache_key in cache and re.search(r"[\uac00-\ud7a3]", cache[cache_key]):
        return cache[cache_key]
    out = name
    for en, ko in NAME_KO:
        out = re.sub(re.escape(en), ko, out, flags=re.I)
    if re.search(r"[A-Za-z]{3,}", out):
        try:
            translated = _chrome_translate(name).strip()
        except Exception:
            translated = ""
        translated = translated.replace("Barbour International", "바버 인터내셔널").replace("Barbour", "바버")
        translated = repair_name_ko(name, translated, brand="Barbour")
        if translated and re.search(r"[\uac00-\ud7a3]", translated):
            if cache is not None:
                cache[cache_key] = translated
            return translated
    result = repair_name_ko(name, out, brand="Barbour")
    if cache is not None:
        cache[cache_key] = result
    return result


def membership(url: str, index: dict) -> list[tuple[str, list[str]]]:
    hits = []
    for page, rec in index.items():
        if url in rec["urls"]:
            hits.append((page, rec.get("tags") or []))
    return hits


def is_international(raw: dict, existing: dict | None) -> bool:
    brand = str(raw.get("brand") or "")
    if "international" in brand.lower():
        return True
    if existing and "barbour-international" in (existing.get("tags") or []):
        return True
    name = str(raw.get("productName") or "")
    return "international" in name.lower()


def gender_of(pages: list[str], raw: dict, url: str) -> str:
    if any("/kids" in p or "kids?" in p for p in pages):
        return "kids"
    if any("/womens" in p for p in pages):
        return "women"
    if any("/mens" in p for p in pages):
        return "men"
    attrs = raw.get("attributes") or []
    for group in attrs:
        for attr in group.get("attributes") or []:
            if str(attr.get("label") or "").lower() == "gender":
                val = " ".join(attr.get("value") or []).lower()
                if "girl" in val or "boy" in val or "child" in val:
                    return "kids"
                if "women" in val or "ladies" in val:
                    return "women"
                if "men" in val:
                    return "men"
    sku = sku_of(url)
    if sku.startswith(("C", "G")) and any(k in (raw.get("productName") or "").lower() for k in ("boy", "girl", "child")):
        return "kids"
    if sku.startswith("L"):
        return "women"
    return "men"


def keyword_leaf(name: str, gender: str) -> str:
    n = name.lower()
    if gender == "kids":
        if "wellington" in n:
            return "ba-kids-wellingtons"
        if "liner" in n:
            return "ba-kids-liners"
        if "quilt" in n:
            return "ba-kids-quilted"
        if "wax" in n:
            return "ba-kids-waxed"
        if "girl" in n:
            return "ba-kids-girls"
        if "boy" in n:
            return "ba-kids-boys"
        return "ba-kids"
    if gender == "men":
        if "gilet" in n or "liner" in n:
            return "ba-men-gilets"
        if "puffer" in n:
            return "ba-men-puffer"
        if "quilt" in n:
            return "ba-men-quilted"
        if "wax" in n:
            return "ba-men-waxed"
        if "wool" in n and any(k in n for k in ("jacket", "coat")):
            return "ba-men-wool-jackets"
        if any(k in n for k in ("waterproof", "rain")):
            return "ba-men-rain-jackets"
        if "fleece" in n:
            return "ba-men-fleeces"
        if any(k in n for k in ("jacket", "coat")):
            return "ba-men-casual-jackets"
        if "polo" in n:
            return "ba-men-polos"
        if "t-shirt" in n or "tee" in n:
            return "ba-men-tshirts"
        if "overshirt" in n:
            return "ba-men-overshirts"
        if "shirt" in n:
            return "ba-men-shirts"
        if "quarter" in n or "half zip" in n:
            return "ba-men-quarter-zip"
        if any(k in n for k in ("jumper", "knit", "cardigan")):
            return "ba-men-knitwear"
        if any(k in n for k in ("hoodie", "sweat")):
            return "ba-men-hoodies"
        if any(k in n for k in ("trouser", "short", "jean", "chino")):
            return "ba-men-trousers"
        return "ba-men-clothing"
    if "gilet" in n or "liner" in n:
        return "ba-women-gilets"
    if "trench" in n:
        return "ba-women-trench"
    if "puffer" in n:
        return "ba-women-puffer"
    if "quilt" in n:
        return "ba-women-quilted"
    if "wax" in n:
        return "ba-women-waxed"
    if "wool" in n and any(k in n for k in ("jacket", "coat")):
        return "ba-women-wool-jackets"
    if any(k in n for k in ("waterproof", "rain")):
        return "ba-women-rain-jackets"
    if "fleece" in n:
        return "ba-women-fleeces"
    if "blazer" in n:
        return "ba-women-blazers"
    if any(k in n for k in ("jacket", "coat")):
        return "ba-women-casual-jackets"
    if "cardigan" in n:
        return "ba-women-cardigans"
    if any(k in n for k in ("jumper", "knit")):
        return "ba-women-knitwear"
    if "dress" in n:
        return "ba-women-dresses"
    if "skirt" in n:
        return "ba-women-skirts"
    if any(k in n for k in ("trouser", "jean")):
        return "ba-women-trousers"
    if any(k in n for k in ("hoodie", "sweat")):
        return "ba-women-hoodies"
    if "t-shirt" in n or "tee" in n:
        return "ba-women-tshirts"
    if "shirt" in n or "blouse" in n:
        return "ba-women-shirts"
    return "ba-women-clothing"


HEADWEAR_OR_HOOD = (
    "cap",
    "hat",
    "beanie",
    "hood",
    "beret",
    "fedora",
    "trapper",
    "mitt",
    "glove",
    "gaiter",
)
WAX_CARE_MARKERS = (
    "dressing",
    "reproof",
    "sponge",
    "care kit",
    "conditioner",
    "cleaner",
    "polish",
    "wax tin",
    "thornproof dressing",
    "footwear care",
    "buffing spray",
)


def is_wax_care_product(name: str, pages: list[str]) -> bool:
    n = name.lower()
    if any(k in n for k in HEADWEAR_OR_HOOD):
        return False
    if any(k in n for k in WAX_CARE_MARKERS):
        return True
    if "care" in n and "wax" in n:
        return True
    return any("wax-care" in p or "care-kits" in p for p in pages) and not any(
        k in n for k in HEADWEAR_OR_HOOD
    )


def shoe_leaf(name: str, gender: str) -> str:
    n = name.lower()
    if gender == "kids":
        return "ba-shoes-kids"
    prefix = "ba-shoes-men" if gender == "men" else "ba-shoes-women"
    if "wellington" in n or "welly" in n:
        return f"{prefix}-wellingtons"
    if "slipper" in n:
        return f"{prefix}-slippers"
    if "boot" in n:
        return f"{prefix}-boots"
    return f"{prefix}-shoes"


def classify(url: str, hits: list[tuple[str, list[str]]], raw: dict) -> tuple[str, str, list[str], str]:
    pages = [p for p, _ in hits]
    tags: list[str] = ["barbour"]
    for _, page_tags in hits:
        tags.extend(page_tags)
    name = clean_name(raw.get("productName") or "")
    gender = gender_of(pages, raw, url)
    n = name.lower()
    is_shoe = any("/footwear" in p or "Wellingtons" in p for p in pages) or any(
        k in n for k in ("boot", "shoe", "wellington", "welly", "slipper", "loafer", "trainer")
    )
    is_bag = any("bags" in p for p in pages) or (
        any("/accessories" in p for p in pages)
        and any(k in n for k in ("bag", "backpack", "holdall", "tote", "pouch", "luggage"))
    )
    is_acc = any("/accessories" in p or "/accessories/" in p or "sunglass" in p for p in pages) or any(
        k in n
        for k in (
            "beanie",
            "scarf",
            "glove",
            "sock",
            "belt",
            "wallet",
            "umbrella",
            "fragrance",
            "sunglass",
        )
    )
    if gender == "kids":
        tags.append("ba-kids")
        if "girl" in n:
            tags.append("ba-kids-girls")
        if "boy" in n:
            tags.append("ba-kids-boys")
        if is_shoe:
            tags.extend(["barbour-shoes", "ba-shoes-kids", "ba-kids-wellingtons"])
            return "shoes", "ba-shoes-kids", uniq(tags), gender
        leaf = next((t for t in tags if t.startswith("ba-kids-") and t not in {"ba-kids-boys", "ba-kids-girls"}), None)
        if not leaf:
            leaf = keyword_leaf(name, "kids")
            tags.append(leaf)
        return "luxury", leaf if leaf != "ba-kids" else "ba-kids", uniq(tags), gender
    if is_dog_product(url, hits, raw):
        tags.extend(["barbour-accessories", "ba-dogs"])
        if any("gifts/dogs" in p or p.startswith("/gb/gifts") for p in pages):
            tags.extend(["ba-gifts", "ba-gifts-dogs"])
        leaf = dog_leaf(name, tags)
        tags.append(leaf)
        return "accessories", leaf, uniq(tags), "dogs"
    if is_shoe:
        leaf = next((t for t in tags if t.startswith("ba-shoes-") and t.count("-") >= 3), None) or shoe_leaf(name, gender)
        tags.extend(["barbour-shoes", "ba-shoes-men" if gender == "men" else "ba-shoes-women", leaf])
        if gender == "men":
            tags.append("ba-men")
        else:
            tags.append("ba-women")
        return "shoes", leaf, uniq(tags), gender
    if is_bag:
        leaf = "ba-bags-men" if gender == "men" else "ba-bags-women"
        tags.extend(["barbour-bags", leaf, "ba-men" if gender == "men" else "ba-women"])
        return "bags", leaf, uniq(tags), gender
    clothing_leaf = any(
        t.startswith("ba-men-") or t.startswith("ba-women-")
        for t in tags
        if t
        not in {
            "ba-men-new",
            "ba-men-clothing",
            "ba-men-jackets",
            "ba-men-collections",
            "ba-men-collaborations",
            "ba-women-new",
            "ba-women-clothing",
            "ba-women-jackets",
            "ba-women-collections",
            "ba-women-collaborations",
        }
    )
    if is_acc and (not clothing_leaf or "sunglass" in n or "gift" in n):
        if "umbrella" in n or any("umbrellas" in p for p in pages):
            leaf = "ba-acc-umbrellas"
        elif "pin" in n or "badge" in n:
            leaf = "ba-acc-pin-badges"
        elif "sunglass" in n:
            leaf = "ba-acc-women-sunglasses" if gender != "men" else "ba-acc-men"
        elif is_wax_care_product(n, pages):
            leaf = "ba-acc-wax-care"
        else:
            leaf = intl.accessory_leaf(name, gender if gender != "kids" else "men")
        tags.extend(["barbour-accessories", leaf])
        if gender == "men":
            tags.extend(["ba-men", "ba-acc-men"])
        elif gender == "women":
            tags.extend(["ba-women", "ba-acc-women"])
        if "gift" in n or any("gift" in p for p in pages):
            tags.append("ba-gifts")
            tags.append("ba-gifts-him" if gender == "men" else "ba-gifts-her")
        tags = intl.retain_accessory_leaf(tags, leaf)
        if gender == "men":
            tags.extend(["ba-men", "ba-acc-men"])
        elif gender == "women":
            tags.extend(["ba-women", "ba-acc-women"])
        tags.append("barbour-accessories")
        return "accessories", leaf, uniq(tags), gender
    skip_specific = {
        "ba-men-new",
        "ba-men-clothing",
        "ba-men-jackets",
        "ba-men-collections",
        "ba-men-collaborations",
        "ba-women-new",
        "ba-women-clothing",
        "ba-women-jackets",
        "ba-women-collections",
        "ba-women-collaborations",
    }
    specific = [
        t
        for t in tags
        if (t.startswith("ba-men-") or t.startswith("ba-women-")) and t not in skip_specific
    ]
    leaf = specific[0] if specific else keyword_leaf(name, gender)
    tags.append(leaf)
    if gender == "men":
        tags.append("ba-men")
        if leaf.startswith("ba-men-") and leaf not in {"ba-men-jackets"} and "jacket" not in leaf and leaf not in {
            "ba-men-waxed",
            "ba-men-quilted",
            "ba-men-puffer",
            "ba-men-rain-jackets",
            "ba-men-casual-jackets",
            "ba-men-gilets",
            "ba-men-wool-jackets",
            "ba-men-fleeces",
        }:
            tags.append("ba-men-clothing")
        elif any(k in leaf for k in ("waxed", "quilted", "puffer", "rain", "casual", "gilet", "wool", "fleece", "jacket")):
            tags.append("ba-men-jackets")
    else:
        tags.append("ba-women")
        if any(k in leaf for k in ("waxed", "quilted", "puffer", "trench", "rain", "casual", "gilet", "wool", "fleece", "jacket")):
            tags.append("ba-women-jackets")
        elif leaf.startswith("ba-women-"):
            tags.append("ba-women-clothing")
    return "luxury", leaf, uniq(tags), gender


def uniq(tags: list[str]) -> list[str]:
    seen: list[str] = []
    for t in tags:
        if t and t not in seen:
            seen.append(t)
    return seen


def image_paths(url: str) -> list[str]:
    folder = IMG_ROOT / slug_of(url)
    if not folder.exists():
        return []
    files = sorted(folder.glob("*.jpg"), key=lambda p: int(p.stem) if p.stem.isdigit() else 999)
    return [f"/products/ba-pdp/{slug_of(url)}/{p.name}" for p in files if p.stat().st_size > 4000]


def refresh_existing(product: dict, raw: dict, now: str) -> dict:
    try:
        gbp = gbp_of(raw)
    except Exception:
        return product
    price = intl.krw(gbp)
    sizes = intl.size_rows(raw)
    by_size = {s: ok for s, ok in sizes}
    product["gbpPrice"] = gbp
    product["price"] = price
    product["updatedAt"] = now
    in_stock = False
    for variant in product.get("variants") or []:
        size = str(variant.get("size") or "")
        ok = by_size.get(size)
        if ok is None and sizes:
            # keep previous flag if the live size label moved
            ok = bool(variant.get("inStock"))
        if ok is None:
            ok = bool(raw.get("available"))
        variant["gbpPrice"] = gbp
        variant["price"] = price
        variant["inStock"] = bool(ok)
        in_stock = in_stock or bool(ok)
    if not product.get("variants"):
        in_stock = bool(raw.get("available"))
    product["inStock"] = in_stock or any(ok for _, ok in sizes)
    # Add newly published sizes without rewriting copy.
    existing_sizes = {str(v.get("size") or "") for v in product.get("variants") or []}
    color = intl.selected_color(raw) or "Multi"
    images = product.get("images") or []
    for size, ok in sizes:
        if size in existing_sizes or not images:
            continue
        pid = product["id"]
        product.setdefault("variants", []).append(
            {
                "id": f"{pid}-{re.sub(r'[^a-z0-9]+', '-', size.lower()).strip('-')}",
                "name": f"{color} / {size}",
                "nameKo": f"{(product.get('variants') or [{}])[0].get('colorNameKo') or color} / {size}",
                "sku": f"{product.get('sku')}{size.replace(' ', '')}",
                "gbpPrice": gbp,
                "price": price,
                "image": images[0],
                "images": images,
                "hoverImage": images[1] if len(images) > 1 else images[0],
                "sourceUrl": product.get("sourceUrl"),
                "inStock": ok,
                "colorKey": re.sub(r"[^a-z0-9]+", "-", color.lower()).strip("-") or "multi",
                "colorNameKo": (product.get("variants") or [{}])[0].get("colorNameKo") or color,
                "size": size,
                "baCollections": product.get("baCollections") or product.get("tags") or [],
            }
        )
    return product


def mark_hidden(product: dict, now: str) -> dict:
    product["inStock"] = False
    product["updatedAt"] = now
    for variant in product.get("variants") or []:
        variant["inStock"] = False
    return product


def build_new(url: str, raw: dict, hits, cache: dict, now: str) -> dict | None:
    images = image_paths(url)
    if not images:
        return None
    try:
        gbp = gbp_of(raw)
    except Exception:
        return None
    category, sub, tags, gender = classify(url, hits, raw)
    name = repair_name_en(clean_name(raw.get("productName") or sku_of(url)))
    desc_en = intl.clean_text(raw.get("longDescription") or raw.get("shortDescription") or name)
    desc_ko = intl.translate(desc_en, cache)
    title_ko = name_ko(name, cache)
    color = intl.selected_color(raw) or "Multi"
    color_k = intl.color_ko(color, cache)
    sizes = intl.size_rows(raw)
    size_labels = [s for s, _ in sizes]
    price = intl.krw(gbp)
    feats_en = intl.sentences(desc_en)[:6] or [desc_en]
    features = [intl.translate(sent, cache) for sent in feats_en]
    story = []
    story_src = intl.sentences(desc_en)
    if story_src:
        story.append({"titleKo": "제품 이야기", "bodyKo": intl.translate(story_src[0], cache), "image": images[0]})
    if len(story_src) > 1:
        story.append(
            {
                "titleKo": "디테일",
                "bodyKo": intl.translate(" ".join(story_src[1:3]), cache),
                "image": images[min(1, len(images) - 1)],
                "reverse": True,
            }
        )
    chart = None
    if gender == "dogs":
        if size_labels and size_labels not in (["ONE SIZE"], ["One Size"], ["OS"], ["원 사이즈"]):
            chart = {
                "id": "ba-dog-size-note",
                "titleKo": "사이즈 안내",
                "noteKo": "표시된 사이즈는 바버 영국 공식 반려견 사이즈입니다. 스타일에 따라 핏이 다를 수 있으니 반려견의 가슴둘레와 등길이를 재 공식 사이즈와 맞춰 주세요.",
                "headers": ["사이즈"],
                "rows": [[s] for s in size_labels],
            }
    else:
        chart_gender = "women" if gender == "women" else "men"
        chart = intl.size_chart(size_labels, chart_gender) if gender != "kids" else intl.size_chart(size_labels, "men")
    in_stock = any(ok for _, ok in sizes) or bool(raw.get("available"))
    pid = "ba-" + slug_of(url)
    sku = sku_of(url)
    variants = []
    for size, ok in sizes:
        variants.append(
            {
                "id": f"{pid}-{re.sub(r'[^a-z0-9]+', '-', size.lower()).strip('-')}",
                "name": f"{color} / {size}",
                "nameKo": f"{color_k} / {size}",
                "sku": f"{sku}{size.replace(' ', '')}",
                "gbpPrice": gbp,
                "price": price,
                "image": images[0],
                "images": images,
                "hoverImage": images[1] if len(images) > 1 else images[0],
                "sourceUrl": url,
                "inStock": ok,
                "colorKey": re.sub(r"[^a-z0-9]+", "-", color.lower()).strip("-") or "multi",
                "colorNameKo": color_k,
                "size": size,
                "baCollections": tags,
            }
        )
    brand = "Barbour International" if is_international(raw, None) else "Barbour"
    product = {
        "id": pid,
        "name": name,
        "nameKo": title_ko,
        "brand": brand,
        "price": price,
        "gbpPrice": gbp,
        "accent": "#1C1C1C",
        "category": category,
        "subcategory": sub,
        "baCollections": tags,
        "tags": tags,
        "sku": sku,
        "productCode": sku,
        "sourceUrl": url,
        "inStock": in_stock,
        "registeredAt": now,
        "updatedAt": now,
        "newBadgeAt": now,
        "image": images[0],
        "images": images,
        "hoverImage": images[1] if len(images) > 1 else images[0],
        "descriptionKo": desc_ko if desc_ko.endswith("관부가세가 포함된 제품입니다.") else f"{desc_ko}\n관부가세가 포함된 제품입니다.",
        "featuresKo": features,
        "techSpecs": [
            {"labelKo": "브랜드", "valueKo": "바버 인터내셔널" if brand.endswith("International") else "바버"},
            {"labelKo": "제품 코드", "valueKo": sku},
            {"labelKo": "색상", "valueKo": color_k if re.search(r"[\uac00-\ud7a3]", color_k) else color},
            {"labelKo": "사이즈", "valueKo": ", ".join(size_labels)},
        ],
        "storySections": story,
        "variants": variants,
    }
    if chart:
        product["sizeChart"] = chart
    if not is_good_korean(desc_ko):
        raise RuntimeError(f"weak korean {sku}")
    return product


def section_of(product: dict) -> str:
    tags = product.get("baCollections") or product.get("tags") or []
    if "ba-dogs" in tags or str(product.get("subcategory") or "").startswith("ba-dogs"):
        return "dogs"
    if "ba-kids" in tags or str(product.get("subcategory") or "").startswith("ba-kids") or product.get("subcategory") == "ba-shoes-kids":
        return "kids"
    if "ba-women" in tags or str(product.get("subcategory") or "").startswith("ba-women") or str(product.get("subcategory") or "").startswith("ba-shoes-women") or product.get("subcategory") == "ba-bags-women":
        return "women"
    if "barbour-international" in tags:
        return "international"
    return "men"


def build(cache: dict) -> list[dict]:
    payload = json.loads(INDEX.read_text())
    index = payload["index"]
    existing = json.loads(CATALOG.read_text())
    existing_by_id = {p["id"]: p for p in existing}
    existing_by_sku = {str(p.get("sku") or "").upper(): p for p in existing}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    live_ids: set[str] = set()
    products: list[dict] = []
    failures: list[str] = []
    stats = {
        "men": {"added": 0, "updated": 0, "hidden": 0},
        "women": {"added": 0, "updated": 0, "hidden": 0},
        "kids": {"added": 0, "updated": 0, "hidden": 0},
        "dogs": {"added": 0, "updated": 0, "hidden": 0},
        "international": {"added": 0, "updated": 0, "hidden": 0},
        "footwear_added": 0,
    }
    for url in payload["urls"]:
        sku = sku_of(url)
        pid = "ba-" + slug_of(url)
        raw_path = RAW / f"{sku}.json"
        raw = json.loads(raw_path.read_text()) if raw_path.exists() else None
        prev = existing_by_id.get(pid) or existing_by_sku.get(sku)
        if prev and is_international(raw or {}, prev):
            live_ids.add(prev["id"])
            if raw:
                refresh_existing(prev, raw, now)
                stats["international"]["updated"] += 1
            products.append(prev)
            continue
        if prev and raw:
            live_ids.add(prev["id"])
            refresh_existing(prev, raw, now)
            # Keep copy; refresh category membership from the live PLP.
            hits = membership(url, index)
            if hits:
                category, sub, tags, _gender = classify(url, hits, raw)
                prev["category"] = category
                prev["subcategory"] = sub
                prev["baCollections"] = tags
                prev["tags"] = tags
            products.append(prev)
            stats[section_of(prev)]["updated"] += 1
            continue
        if not raw:
            failures.append(f"missing raw {sku}")
            continue
        if is_international(raw, None):
            # International SKUs stay on the earlier International import.
            continue
        try:
            product = build_new(url, raw, membership(url, index), cache, now)
        except Exception as exc:  # noqa: BLE001
            failures.append(f"build {sku}: {exc}")
            print(f"build fail {sku}: {exc}", flush=True)
            continue
        if not product:
            failures.append(f"incomplete {sku}")
            continue
        live_ids.add(product["id"])
        products.append(product)
        sec = section_of(product)
        stats[sec]["added"] += 1
        if product["category"] == "shoes":
            stats["footwear_added"] += 1
        added = stats["men"]["added"] + stats["women"]["added"] + stats["kids"]["added"] + stats["dogs"]["added"]
        if added % 20 == 0:
            TR_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2))
            print(f"build new {stats}", flush=True)
        if added and added % 100 == 0:
            (WORK / "partial-catalog.json").write_text(json.dumps(products, ensure_ascii=False))
    kept_ids = {p["id"] for p in products}
    for prev in existing:
        if prev["id"] in kept_ids:
            continue
        # International SKUs missing from this UK crawl stay unless they 404 later.
        if "barbour-international" in (prev.get("tags") or []):
            products.append(prev)
            continue
        mark_hidden(prev, now)
        products.append(prev)
        stats[section_of(prev)]["hidden"] += 1
    products.sort(key=lambda p: p["id"])
    TR_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2))
    if failures:
        (WORK / "failures.json").write_text(json.dumps(failures, ensure_ascii=False, indent=2))
        print(f"failures {len(failures)}", flush=True)
        for row in failures[:40]:
            print(" ", row, flush=True)
    REPORT.write_text(json.dumps({"stats": stats, "failures": failures, "count": len(products)}, indent=2))
    print(json.dumps(stats, indent=2), flush=True)
    dogs = listed_dog_products(products)
    if not dogs:
        raise RuntimeError("Barbour dog range is empty after UK import; refusing to write ba-catalog.json")
    return products


def build_dogs(cache: dict) -> tuple[list[dict], dict]:
    """Merge the live dog range into the existing catalogue without touching other SKUs."""
    payload = json.loads(INDEX.read_text())
    index = payload["index"]
    existing = json.loads(CATALOG.read_text())
    existing_by_id = {p["id"]: p for p in existing}
    existing_by_sku = {str(p.get("sku") or "").upper(): p for p in existing}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stats = {"found": 0, "added": 0, "updated": 0, "skipped": 0, "hidden": 0, "skip_reasons": []}
    dog_urls: list[str] = []
    for url in payload["urls"]:
        raw_path = RAW / f"{sku_of(url)}.json"
        raw = json.loads(raw_path.read_text()) if raw_path.exists() else None
        hits = membership(url, index)
        if is_dog_product(url, hits, raw):
            dog_urls.append(url)
        else:
            stats["skipped"] += 1
            stats["skip_reasons"].append(f"{sku_of(url)}: not a dog-range SKU")
    stats["found"] = len(dog_urls)
    if not dog_urls:
        raise RuntimeError("Barbour dog crawl returned no products")
    live_ids: set[str] = set()
    failures: list[str] = []
    merged = {p["id"]: p for p in existing}
    for url in dog_urls:
        sku = sku_of(url)
        pid = "ba-" + slug_of(url)
        raw_path = RAW / f"{sku}.json"
        raw = json.loads(raw_path.read_text()) if raw_path.exists() else None
        prev = existing_by_id.get(pid) or existing_by_sku.get(sku)
        hits = membership(url, index)
        if prev and raw:
            refresh_existing(prev, raw, now)
            category, sub, tags, _gender = classify(url, hits, raw)
            prev["category"] = category
            prev["subcategory"] = sub
            prev["baCollections"] = tags
            prev["tags"] = tags
            desc = str(prev.get("descriptionKo") or "")
            if "관부가세가 포함된 제품입니다." not in desc and "blog.naver.com" not in str(prev.get("sourceUrl") or ""):
                prev["descriptionKo"] = f"{desc}\n관부가세가 포함된 제품입니다." if desc else "관부가세가 포함된 제품입니다."
            merged[prev["id"]] = prev
            live_ids.add(prev["id"])
            stats["updated"] += 1
            continue
        if not raw:
            failures.append(f"missing raw {sku}")
            stats["skipped"] += 1
            stats["skip_reasons"].append(f"{sku}: missing variation payload")
            continue
        try:
            product = build_new(url, raw, hits, cache, now)
        except Exception as exc:  # noqa: BLE001
            failures.append(f"build {sku}: {exc}")
            stats["skipped"] += 1
            stats["skip_reasons"].append(f"{sku}: {exc}")
            print(f"build fail {sku}: {exc}", flush=True)
            continue
        if not product:
            failures.append(f"incomplete {sku}")
            stats["skipped"] += 1
            stats["skip_reasons"].append(f"{sku}: missing images or price")
            continue
        merged[product["id"]] = product
        live_ids.add(product["id"])
        stats["added"] += 1
        if stats["added"] % 10 == 0:
            TR_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2))
            print(f"dogs build {stats['added']}/{stats['found']}", flush=True)
    for prev in existing:
        tags = prev.get("baCollections") or prev.get("tags") or []
        sub = str(prev.get("subcategory") or "")
        is_dog = "ba-dogs" in tags or sub.startswith("ba-dogs")
        if is_dog and prev["id"] not in live_ids:
            mark_hidden(prev, now)
            merged[prev["id"]] = prev
            stats["hidden"] += 1
    products = sorted(merged.values(), key=lambda p: p["id"])
    TR_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2))
    dogs = listed_dog_products(products)
    if not dogs:
        raise RuntimeError("Barbour dog range is empty after dog import; refusing to write ba-catalog.json")
    report = {"stats": stats, "failures": failures, "count": len(products), "dogs": len(dogs)}
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)
    return products, report


def write_catalog(products: list[dict]) -> None:
    CATALOG.write_text(json.dumps(products, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"wrote {len(products)} products", flush=True)


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    dogs_only = step == "dogs" or step.startswith("dogs-")
    s = session()
    if dogs_only:
        if step in {"dogs", "dogs-crawl"} or not INDEX.exists():
            crawl(s, DOG_PAGES)
        payload = json.loads(INDEX.read_text())
        if step in {"dogs", "dogs-scrape"}:
            scrape(s, payload["urls"])
        if step in {"dogs", "dogs-images"}:
            download_images(payload["urls"])
        if step in {"dogs", "dogs-build"}:
            cache = json.loads(TR_CACHE.read_text()) if TR_CACHE.exists() else {}
            products, _report = build_dogs(cache)
            write_catalog(products)
        return 0
    if step in {"all", "crawl"} or not INDEX.exists():
        crawl(s)
    payload = json.loads(INDEX.read_text())
    if step in {"all", "scrape"}:
        scrape(s, payload["urls"])
    if step in {"all", "images"}:
        download_images(payload["urls"])
    if step in {"all", "build"}:
        cache = intl.load_cache() if TR_CACHE.exists() else {}
        if TR_CACHE.exists():
            cache = json.loads(TR_CACHE.read_text())
        products = build(cache)
        write_catalog(products)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
