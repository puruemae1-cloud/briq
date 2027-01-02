#!/usr/bin/env python3
"""Import Barbour International UK categories into the Briq ba catalog.

Price: round half-up to 1,000 KRW of (GBP × 1800 × 1.05 + 20,000).
The existing sample SKU keeps its copy, photos, and registeredAt; only prices change.
"""
from __future__ import annotations

import html as html_lib
import json
import re
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import unquote

from curl_cffi import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from ko_qa import is_good_korean  # noqa: E402

_TR = requests.Session(impersonate="chrome")

WORK = Path("/tmp/ba-import")
RAW = WORK / "raw"
IMG_ROOT = ROOT / "public/products/ba-pdp"
CATALOG = ROOT / "src/data/ba/ba-catalog.json"
INDEX = WORK / "index.json"
TR_CACHE = WORK / "tr-cache.json"
SAMPLE_ID = "ba-international-original-waxed-jacket-mwx0004bk51"

GRID = "https://www.barbour.com/on/demandware.store/Sites-barbour-gb-Site/en_GB/Search-UpdateGrid"
VARIATION = "https://www.barbour.com/on/demandware.store/Sites-barbour-gb-Site/en_GB/Product-Variation"

PAGES = [
    "https://www.barbour.com/gb/barbour-international",
    "https://www.barbour.com/gb/barbour-international/mens",
    "https://www.barbour.com/gb/barbour-international/mens/new-arrivals",
    "https://www.barbour.com/gb/barbour-international/mens/jackets",
    "https://www.barbour.com/gb/barbour-international/mens/clothing",
    "https://www.barbour.com/gb/barbour-international/mens/clothing/polo-shirts",
    "https://www.barbour.com/gb/barbour-international/mens/clothing/t-shirts",
    "https://www.barbour.com/gb/barbour-international/mens/clothing/shirts",
    "https://www.barbour.com/gb/barbour-international/mens/clothing/overshirts",
    "https://www.barbour.com/gb/barbour-international/mens/clothing/knitwear",
    "https://www.barbour.com/gb/barbour-international/mens/clothing/hoodies-sweatshirts",
    "https://www.barbour.com/gb/barbour-international/mens/clothing/trousers",
    "https://www.barbour.com/gb/barbour-international/mens/accessories",
    "https://www.barbour.com/gb/barbour-international/mens/accessories/bags",
    "https://www.barbour.com/gb/barbour-international/mens/collections/black-yellow",
    "https://www.barbour.com/gb/barbour-international/womens",
    "https://www.barbour.com/gb/barbour-international/womens/new-arrivals",
    "https://www.barbour.com/gb/barbour-international/womens/jackets",
    "https://www.barbour.com/gb/barbour-international/womens/jackets/gilets",
    "https://www.barbour.com/gb/barbour-international/womens/clothing",
    "https://www.barbour.com/gb/barbour-international/womens/clothing/tops",
    "https://www.barbour.com/gb/barbour-international/womens/clothing/knitwear",
    "https://www.barbour.com/gb/barbour-international/womens/clothing/hoodies-sweatshirts",
    "https://www.barbour.com/gb/barbour-international/womens/clothing/dresses-skirts",
    "https://www.barbour.com/gb/barbour-international/womens/clothing/trousers-shorts",
    "https://www.barbour.com/gb/barbour-international/womens/accessories",
    "https://www.barbour.com/gb/barbour-international/womens/accessories/bags",
    "https://www.barbour.com/gb/barbour-international/womens/collections/moto",
    "https://www.barbour.com/gb/barbour-international/collections",
    "https://www.barbour.com/gb/all-barbour-international/barbour-international-collections/steve-mcqueen%E2%84%A2-collection",
    "https://www.barbour.com/gb/all-barbour-international/barbour-international-collections/international-collection",
]

PAGE_TAGS = {
    "/mens/new-arrivals": ["bi-men-new"],
    "/mens/jackets": ["bi-men-jackets"],
    "/mens/clothing/polo-shirts": ["bi-men-polos", "bi-men-clothing"],
    "/mens/clothing/t-shirts": ["bi-men-tshirts", "bi-men-clothing"],
    "/mens/clothing/shirts": ["bi-men-shirts", "bi-men-clothing"],
    "/mens/clothing/overshirts": ["bi-men-overshirts", "bi-men-clothing"],
    "/mens/clothing/knitwear": ["bi-men-knitwear", "bi-men-clothing"],
    "/mens/clothing/hoodies-sweatshirts": ["bi-men-hoodies", "bi-men-clothing"],
    "/mens/clothing/trousers": ["bi-men-trousers", "bi-men-clothing"],
    "/mens/clothing": ["bi-men-clothing"],
    "/mens/accessories/bags": ["bi-bags-men"],
    "/mens/collections/black-yellow": ["bi-black-yellow"],
    "/womens/new-arrivals": ["bi-women-new"],
    "/womens/jackets/gilets": ["bi-women-gilets", "bi-women-jackets"],
    "/womens/jackets": ["bi-women-jackets"],
    "/womens/clothing/tops": ["bi-women-tops", "bi-women-clothing"],
    "/womens/clothing/knitwear": ["bi-women-knitwear", "bi-women-clothing"],
    "/womens/clothing/hoodies-sweatshirts": ["bi-women-hoodies", "bi-women-clothing"],
    "/womens/clothing/dresses-skirts": ["bi-women-dresses", "bi-women-clothing"],
    "/womens/clothing/trousers-shorts": ["bi-women-trousers", "bi-women-clothing"],
    "/womens/clothing": ["bi-women-clothing"],
    "/womens/accessories/bags": ["bi-bags-women"],
    "/womens/collections/moto": ["bi-womens-moto"],
    "steve-mcqueen": ["bi-steve-mcqueen"],
    "international-collection": ["bi-international-collection"],
}

NAME_KO = [
    ("Barbour International", "바버 인터내셔널"),
    ("International", "인터내셔널"),
    ("Waxed Jacket", "왁스 재킷"),
    ("Wax Jacket", "왁스 재킷"),
    ("Quilted Jacket", "퀼팅 재킷"),
    ("Puffer Jacket", "푸퍼 재킷"),
    ("Fleece Jacket", "플리스 재킷"),
    ("Waterproof Jacket", "방수 재킷"),
    ("Showerproof Jacket", "샤워프루프 재킷"),
    ("Casual Jacket", "캐주얼 재킷"),
    ("Longline Puffer Jacket", "롱라인 푸퍼 재킷"),
    ("Polo Shirt", "폴로 셔츠"),
    ("T-Shirt", "티셔츠"),
    ("Overshirt", "오버셔츠"),
    ("Sweatshirt", "스웨트셔츠"),
    ("Half Zip", "하프 집"),
    ("Quarter Zip", "쿼터 집"),
    ("Hoodie", "후디"),
    ("Jumper", "점퍼"),
    ("Cardigan", "가디건"),
    ("Gilet", "질레"),
    ("Trousers", "트라우저"),
    ("Shorts", "쇼츠"),
    ("Jeans", "진"),
    ("Dress", "드레스"),
    ("Skirt", "스커트"),
    ("Beanie", "비니"),
    ("Scarf", "스카프"),
    ("Gloves", "장갑"),
    ("Gift Set", "기프트 세트"),
    ("Backpack", "백팩"),
    ("Holdall", "홀드올"),
    ("Wash Bag", "워시백"),
    ("Ladies'", "여성"),
    ("Men's", "남성"),
]

COLOR_KO = {
    "black": "블랙",
    "classic black": "클래식 블랙",
    "navy": "네이비",
    "white": "화이트",
    "grey": "그레이",
    "gray": "그레이",
    "green": "그린",
    "olive": "올리브",
    "brown": "브라운",
    "beige": "베이지",
    "cream": "크림",
    "blue": "블루",
    "red": "레드",
    "yellow": "옐로",
    "pink": "핑크",
    "orange": "오렌지",
    "stone": "스톤",
    "khaki": "카키",
    "charcoal": "차콜",
    "ecru": "에크루",
    "ivory": "아이보리",
}


def session() -> requests.Session:
    return requests.Session(impersonate="chrome")


def krw(gbp: float) -> int:
    raw = Decimal(str(gbp)) * Decimal(1800) * Decimal("1.05") + Decimal(20000)
    thousands = (raw / Decimal(1000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(thousands * 1000)


def slug_of(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".html").lower()


def sku_of(url: str) -> str:
    slug = url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".html")
    return slug.rsplit("-", 1)[-1].upper()


def product_urls(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for href in re.findall(r'href="((?:https://www\.barbour\.com)?/gb/[^"?#]+\.html)"', text):
        if href.startswith("/"):
            href = "https://www.barbour.com" + href
        slug = href.rsplit("/", 1)[-1]
        if not re.search(r"-[A-Z0-9]{6,}\.html$", slug):
            continue
        href = href.split("?")[0]
        if href not in seen:
            seen.add(href)
            found.append(href)
    return found


def cgid_of(text: str) -> str | None:
    ids = [i for i in re.findall(r"Search-UpdateGrid\?cgid=([a-zA-Z0-9_\-]+)", text) if i.startswith("barbour_international")]
    return ids[0] if ids else None


def crawl(s: requests.Session) -> dict:
    index: dict[str, dict] = {}
    for page in PAGES:
        r = s.get(page, timeout=40, headers={"Accept-Language": "en-GB"})
        r.raise_for_status()
        cg = cgid_of(r.text)
        if not cg:
            raise RuntimeError(f"no cgid for {page}")
        urls: list[str] = []
        start = 0
        while start <= 2000:
            gr = s.get(
                f"{GRID}?cgid={cg}&start={start}&sz=96",
                timeout=40,
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": page},
            )
            gr.raise_for_status()
            batch = product_urls(gr.text)
            new = [u for u in batch if u not in urls]
            if not new:
                break
            urls.extend(new)
            start += 96
            time.sleep(0.05)
        index[page] = {"cgid": cg, "urls": urls}
        print(f"crawl {len(urls):4d} {cg}", flush=True)
    urls = sorted({u for rec in index.values() for u in rec["urls"]})
    payload = {"index": index, "urls": urls}
    INDEX.write_text(json.dumps(payload, indent=2))
    print(f"unique {len(urls)}", flush=True)
    return payload


def fetch_variation(s: requests.Session, sku: str) -> dict:
    url = f"{VARIATION}?pid={sku}&quantity=1"
    last = None
    for attempt in range(5):
        try:
            r = s.get(url, timeout=40, headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"})
            if r.status_code == 200 and "json" in (r.headers.get("content-type") or ""):
                return r.json()["product"]
            last = f"status {r.status_code}"
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
        time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"variation failed {sku}: {last}")


def scrape(s: requests.Session, urls: list[str]) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for i, url in enumerate(urls, 1):
        sku = sku_of(url)
        dest = RAW / f"{sku}.json"
        if dest.exists() and dest.stat().st_size > 500:
            continue
        product = fetch_variation(s, sku)
        product["_sourceUrl"] = url
        product["_sku"] = sku
        dest.write_text(json.dumps(product))
        if i % 25 == 0 or i == len(urls):
            print(f"scrape {i}/{len(urls)}", flush=True)
        time.sleep(0.05)


def hi_res(url: str) -> str:
    # Query params make the CDN return WebP. The bare asset is the official JPEG.
    return url.split("?")[0]


def _download_one(sku_url: str) -> str | None:
    url = sku_url
    sku = sku_of(url)
    raw = json.loads((RAW / f"{sku}.json").read_text())
    folder = IMG_ROOT / slug_of(url)
    folder.mkdir(parents=True, exist_ok=True)
    images = (raw.get("images") or {}).get("large") or []
    if not images:
        return f"no images {sku}"
    s = session()
    for n, img in enumerate(images, 1):
        dest = folder / f"{n}.jpg"
        if dest.exists() and dest.stat().st_size > 4000:
            continue
        src = hi_res(img.get("url") or img.get("absURL") or "")
        ok = False
        for attempt in range(4):
            try:
                r = s.get(src, timeout=40)
                data = r.content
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
        if not ok:
            return f"image fail {sku} {n}"
    return None


def download_images(s: requests.Session, urls: list[str]) -> None:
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


def clean_text(text: str) -> str:
    text = html_lib.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s*SKU:\s*[A-Z0-9]+\s*$", "", text).strip()
    return text


def load_cache() -> dict[str, str]:
    if TR_CACHE.exists():
        return json.loads(TR_CACHE.read_text())
    return {}


def chrome_translate(text: str) -> str:
    """EN→KO via the public Google endpoint, using a browser TLS session.

    urllib is often answered with HTTP 429 from this network; the browser session is not.
    """
    chunks: list[str] = []
    if len(text) <= 900:
        chunks = [text]
    else:
        buf = ""
        for part in re.split(r"(?<=[.!?])\s+", text):
            if len(buf) + len(part) + 1 <= 900:
                buf = f"{buf} {part}".strip()
            else:
                if buf:
                    chunks.append(buf)
                buf = part
        if buf:
            chunks.append(buf)
    outs: list[str] = []
    for chunk in chunks:
        url = (
            "https://clients5.google.com/translate_a/t"
            f"?client=dict-chrome-ex&sl=en&tl=ko&q={requests.utils.quote(chunk)}"
        )
        last = ""
        for attempt in range(5):
            r = _TR.get(url, timeout=20)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and data and isinstance(data[0], str):
                    outs.append(data[0])
                elif isinstance(data, list) and data and isinstance(data[0], list):
                    outs.append("".join(part[0] for part in data[0] if part and part[0]))
                else:
                    last = "unexpected translate payload"
                    time.sleep(0.8 * (attempt + 1))
                    continue
                time.sleep(0.05)
                break
            last = f"status {r.status_code}"
            time.sleep(0.8 * (attempt + 1))
        else:
            raise RuntimeError(f"translate http {last}")
    return " ".join(outs).strip()


def translate(text: str, cache: dict[str, str]) -> str:
    src = clean_text(text)
    if not src:
        return ""
    if src in cache and is_good_korean(cache[src]):
        return cache[src]
    last = ""
    for attempt in range(6):
        try:
            ko = chrome_translate(src).strip()
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
            time.sleep(1.5 * (attempt + 1))
            continue
        ko = (
            ko.replace("Barbour International", "바버 인터내셔널")
            .replace("Barbour's", "바버의")
            .replace("Barbour", "바버")
            .replace("International", "인터내셔널")
        )
        ko = polish_korean(ko)
        if is_good_korean(ko):
            cache[src] = ko
            return ko
        last = ko
        time.sleep(0.4)
    raise RuntimeError(f"translate failed: {src[:80]} -> {last[:80]}")


_BODY_TERMS = [
    ("Showerproof", "샤워프루프"),
    ("Waterproof", "방수"),
    ("Quilted", "퀼팅"),
    ("Ripstop", "립스톱"),
    ("Overshirt", "오버셔츠"),
    ("Sweatshirt", "스웨트셔츠"),
    ("T-Shirt", "티셔츠"),
    ("Polo Shirt", "폴로 셔츠"),
    ("Half-Zip", "하프 집"),
    ("Quarter-Zip", "쿼터 집"),
    ("Long-Sleeved", "긴팔"),
    ("Faux-Velvet", "페이크 벨벳"),
    ("Faux-Leather", "페이크 레더"),
    ("Puffer Jacket", "푸퍼 재킷"),
    ("Waxed Jacket", "왁스 재킷"),
    ("Sling Bag", "슬링백"),
    ("Jacket", "재킷"),
    ("Shirt", "셔츠"),
    ("Cap", "캡"),
]


def polish_korean(text: str) -> str:
    """Keep body copy Korean when the translator leaves a style name in Latin."""
    out = text or ""
    for en, ko in _BODY_TERMS:
        out = re.sub(re.escape(en), ko, out, flags=re.I)
    if is_good_korean(out):
        return re.sub(r"\s+", " ", out).strip()
    # Style names such as Abington are titles, not body copy. Drop leftover Latin words.
    protected = {
        "Barbour",
        "International",
        "Sylkoil",
        "GORE-TEX",
        "Polartec",
    }
    def drop(match: re.Match[str]) -> str:
        word = match.group(0)
        return word if word in protected else ""
    out = re.sub(r"[A-Za-z][A-Za-z0-9.&'’/-]*", drop, out)
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"\s+([,.])", r"\1", out)
    return out.strip(" ,")


def name_ko(name: str, cache: dict[str, str]) -> str:
    out = name
    for en, ko in NAME_KO:
        out = re.sub(re.escape(en), ko, out, flags=re.I)
    if re.search(r"[A-Za-z]{3,}", out):
        try:
            translated = chrome_translate(name).strip()
        except Exception:
            translated = ""
        translated = (
            translated.replace("Barbour International", "바버 인터내셔널")
            .replace("Barbour", "바버")
            .replace("International", "인터내셔널")
        )
        if translated and re.search(r"[\uac00-\ud7a3]", translated):
            return translated
    return out


def color_ko(name: str, cache: dict[str, str]) -> str:
    key = name.strip().lower()
    if key in COLOR_KO:
        return COLOR_KO[key]
    parts = re.split(r"\s*/\s*", name)
    mapped = []
    for part in parts:
        low = part.strip().lower()
        mapped.append(COLOR_KO.get(low) or "")
    if mapped and all(mapped):
        return "/".join(mapped)
    try:
        return translate(name, cache)
    except Exception:
        return name


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if len(p.strip()) > 20]


def membership(url: str, index: dict) -> list[str]:
    pages = [page for page, rec in index.items() if url in rec["urls"]]
    return pages


def gender_of(url: str, pages: list[str], raw: dict) -> str:
    if any("/womens" in p or "womens" in p for p in pages):
        return "women"
    if any("/mens" in p for p in pages):
        return "men"
    attrs = raw.get("attributes") or []
    for group in attrs:
        for attr in group.get("attributes") or []:
            if str(attr.get("label") or "").lower() == "gender":
                val = " ".join(attr.get("value") or []).lower()
                if "women" in val or "ladies" in val:
                    return "women"
                if "men" in val:
                    return "men"
    sku = sku_of(url)
    if sku.startswith("L"):
        return "women"
    return "men"


def keyword_leaf(name: str, gender: str) -> str:
    n = name.lower()
    if gender == "men":
        if any(k in n for k in ("jacket", "gilet", "coat")):
            return "bi-men-jackets"
        if "polo" in n:
            return "bi-men-polos"
        if "t-shirt" in n or "tee" in n:
            return "bi-men-tshirts"
        if "overshirt" in n:
            return "bi-men-overshirts"
        if "shirt" in n:
            return "bi-men-shirts"
        if any(k in n for k in ("jumper", "knit", "cardigan", "vest")):
            return "bi-men-knitwear"
        if any(k in n for k in ("hoodie", "sweat", "fleece", "half zip", "quarter zip")):
            return "bi-men-hoodies"
        if any(k in n for k in ("trouser", "short", "jean", "chino")):
            return "bi-men-trousers"
        return "bi-men-clothing"
    if any(k in n for k in ("gilet",)):
        return "bi-women-gilets"
    if any(k in n for k in ("jacket", "coat")):
        return "bi-women-jackets"
    if any(k in n for k in ("dress", "skirt")):
        return "bi-women-dresses"
    if any(k in n for k in ("trouser", "short", "jean")):
        return "bi-women-trousers"
    if any(k in n for k in ("jumper", "knit", "cardigan", "vest")):
        return "bi-women-knitwear"
    if any(k in n for k in ("hoodie", "sweat", "fleece")):
        return "bi-women-hoodies"
    if any(k in n for k in ("shirt", "top", "tee", "t-shirt", "overshirt", "polo")):
        return "bi-women-tops"
    return "bi-women-clothing"


def _name_has_word(name: str, *words: str) -> bool:
    return any(re.search(rf"\b{re.escape(word)}s?\b", name) for word in words)


def accessory_leaf(name: str, gender: str) -> str:
    n = name.lower()
    prefix = "ba-acc-men" if gender == "men" else "ba-acc-women"
    if "gift" in n:
        return f"{prefix}-gifts"
    if any(k in n for k in ("fragrance", "parfum", "cologne", "perfume", "eau de")):
        return f"{prefix}-fragrance"
    if (
        ("for him" in n or "for her" in n or n.startswith("barbour her") or " her " in n)
        and any(k in n for k in ("ml", "100", "50"))
    ):
        return f"{prefix}-fragrance"
    if _name_has_word(n, "cap"):
        return "ba-acc-men-caps" if gender == "men" else "ba-acc-women-hats"
    if _name_has_word(n, "beanie", "hat", "beret", "fedora", "trapper"):
        return f"{prefix}-hats"
    if _name_has_word(n, "scarf", "glove", "snood", "mitt", "mitten"):
        return f"{prefix}-scarves" if gender == "men" else ("ba-acc-women-hats" if _name_has_word(n, "glove", "mitt", "mitten") else "ba-acc-women-scarves")
    if any(k in n for k in ("wallet", "card holder", "cardholder", "billfold", "purse")):
        return "ba-acc-men-wallets" if gender == "men" else "ba-acc-women-bags"
    if "belt" in n:
        return "ba-acc-men-belts" if gender == "men" else "ba-acc-women-bags"
    if any(k in n for k in ("sock", "stocking")):
        return f"{prefix}-socks"
    if _name_has_word(n, "hood"):
        return f"{prefix}-hoods"
    if any(k in n for k in ("bag", "backpack", "holdall", "tote", "pouch")):
        return f"{prefix}-bags"
    if "sunglass" in n:
        return "ba-acc-women-sunglasses" if gender != "men" else prefix
    # Unrecognized accessories stay on the gender hub instead of hats.
    return prefix


ACC_LEAF_TAGS = {
    "ba-acc-umbrellas",
    "ba-acc-wax-care",
    "ba-acc-pin-badges",
}


def retain_accessory_leaf(tags: list[str], leaf: str) -> list[str]:
    """Drop accessory leaf tags that would leak a product onto the wrong PLP."""
    kept: list[str] = []
    for tag in tags:
        if tag == leaf:
            kept.append(tag)
            continue
        if tag in ACC_LEAF_TAGS or tag.startswith("ba-acc-men-") or tag.startswith("ba-acc-women-"):
            continue
        kept.append(tag)
    if leaf not in kept:
        kept.append(leaf)
    return kept


def classify(url: str, pages: list[str], raw: dict) -> tuple[str, str, list[str]]:
    name = raw.get("productName") or ""
    gender = gender_of(url, pages, raw)
    tags: list[str] = ["barbour", "barbour-international"]
    for page in pages:
        path = unquote(page)
        for key, vals in PAGE_TAGS.items():
            if key in path:
                tags.extend(vals)
    is_bag = any("/accessories/bags" in p for p in pages) or (
        any("/accessories" in p for p in pages) and any(k in name.lower() for k in ("bag", "backpack", "holdall", "tote"))
    )
    is_acc = any("/accessories" in p for p in pages) or any(k in name.lower() for k in ("gift set", "beanie", "scarf gift"))
    if is_bag:
        leaf = "bi-bags-men" if gender == "men" else "bi-bags-women"
        tags.extend(["barbour-bags", leaf, "bi-men" if gender == "men" else "bi-women"])
        category = "bags"
        sub = leaf
    elif is_acc and not any(t.startswith("bi-men-") or t.startswith("bi-women-") for t in tags if t not in {"bi-men-new", "bi-women-new"}):
        leaf = accessory_leaf(name, gender)
        tags.extend(["barbour-accessories", "ba-acc-men" if gender == "men" else "ba-acc-women", leaf])
        if "gift" in name.lower():
            tags.append("bi-gifts-him" if gender == "men" else "bi-gifts-her")
            tags.append("ba-gifts")
        tags = retain_accessory_leaf(tags, leaf)
        category = "accessories"
        sub = leaf
    else:
        specific = [
            t
            for t in tags
            if t
            in {
                "bi-men-jackets",
                "bi-men-polos",
                "bi-men-tshirts",
                "bi-men-shirts",
                "bi-men-overshirts",
                "bi-men-knitwear",
                "bi-men-hoodies",
                "bi-men-trousers",
                "bi-women-gilets",
                "bi-women-jackets",
                "bi-women-tops",
                "bi-women-knitwear",
                "bi-women-hoodies",
                "bi-women-dresses",
                "bi-women-trousers",
            }
        ]
        if "bi-women-gilets" in specific:
            leaf = "bi-women-gilets"
        elif specific:
            leaf = specific[0]
        else:
            leaf = keyword_leaf(name, gender)
            tags.append(leaf)
            if leaf.startswith("bi-men-") and leaf not in {"bi-men-jackets", "bi-men-new"}:
                tags.append("bi-men-clothing")
            if leaf.startswith("bi-women-") and leaf not in {"bi-women-jackets", "bi-women-gilets", "bi-women-new"}:
                tags.append("bi-women-clothing")
        if gender == "men":
            tags.extend(["bi-men"])
        else:
            tags.extend(["bi-women"])
        category = "luxury"
        sub = leaf
    # stable unique
    seen: list[str] = []
    for t in tags:
        if t not in seen:
            seen.append(t)
    return category, sub, seen


def size_chart(sizes: list[str], gender: str) -> dict | None:
    if not sizes or sizes == ["ONE SIZE"] or sizes == ["One Size"] or sizes == ["OS"]:
        return None
    upper = [s.upper() for s in sizes]
    if all(re.fullmatch(r"\d+", s) for s in sizes) and gender == "men" and max(int(s) for s in sizes) >= 30:
        rows = []
        for s in sizes:
            inch = int(s)
            cm = int((Decimal(inch) * Decimal("2.54")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            rows.append([s, f'{inch}"', f"{cm}cm"])
        return {
            "id": "ba-men-jacket-chest",
            "titleKo": "바버 남성 재킷 사이즈",
            "noteKo": "바버 남성 재킷 사이즈는 가슴 둘레(인치)입니다. 스타일에 따라 핏이 다를 수 있으니 가슴 둘레를 재 공식 사이즈와 맞춰 주세요.",
            "headers": ["사이즈", "가슴(인치)", "가슴(cm)"],
            "rows": rows,
        }
    if gender == "women" and all(re.fullmatch(r"\d+", s) for s in sizes):
        table = {
            "6": ("78–83", "62–67", "87–92"),
            "8": ("83–88", "67–72", "92–97"),
            "10": ("88–93", "72–77", "97–102"),
            "12": ("93–98", "77–82", "102–107"),
            "14": ("98–103", "82–87", "107–112"),
            "16": ("103–108", "87–92", "112–117"),
            "18": ("108–113", "92–97", "117–122"),
            "20": ("113–118", "97–102", "122–127"),
            "22": ("118–123", "102–107", "127–132"),
        }
        rows = []
        for s in sizes:
            if s in table:
                rows.append([s, *table[s]])
            elif s == "4":
                rows.append(["4", "공식 판매 사이즈", "—", "—"])
        if rows:
            note = "바버 공식 여성 사이즈입니다. 가슴, 허리, 엉덩이는 cm입니다."
            if any(s == "4" for s in sizes):
                note += " UK 4는 공식 판매 사이즈이며, 바버 표준 여성 치수표는 UK 6부터 공개되어 있습니다."
            return {
                "id": "ba-women-upper",
                "titleKo": "바버 여성 사이즈 가이드",
                "noteKo": note,
                "headers": ["UK 사이즈", "가슴(cm)", "허리(cm)", "엉덩이(cm)"],
                "rows": rows,
            }
    men_alpha = {
        "XS": ("86–91", "71–76"),
        "S": ("91–96", "76–81"),
        "M": ("96–102", "81–86"),
        "L": ("102–107", "86–91"),
        "XL": ("107–112", "91–96"),
        "XXL": ("112–117", "96–101"),
        "2XL": ("112–117", "96–101"),
        "3XL": ("117–122", "101–106"),
        "XXXL": ("117–122", "101–106"),
    }
    if gender == "men" and all(s in men_alpha for s in upper):
        rows = []
        for s in sizes:
            key = s.upper()
            if key in men_alpha:
                rows.append([s, *men_alpha[key]])
        if rows:
            return {
                "id": "ba-men-upper",
                "titleKo": "바버 남성 상의 사이즈",
                "noteKo": "바버 공식 남성 상의 사이즈입니다. 가슴과 허리는 cm입니다.",
                "headers": ["사이즈", "가슴(cm)", "허리(cm)"],
                "rows": rows,
            }
    return {
        "id": "ba-size-note",
        "titleKo": "사이즈 안내",
        "noteKo": "표시된 사이즈는 바버 영국 공식 사이즈입니다. 스타일에 따라 핏이 다를 수 있습니다.",
        "headers": ["사이즈"],
        "rows": [[s] for s in sizes],
    }


def selected_color(raw: dict) -> str:
    for attr in raw.get("variationAttributes") or []:
        if attr.get("attributeId") == "color":
            for val in attr.get("values") or []:
                if val.get("selected"):
                    return val.get("displayValue") or val.get("id") or ""
    return ""


def size_rows(raw: dict) -> list[tuple[str, bool]]:
    for attr in raw.get("variationAttributes") or []:
        if attr.get("attributeId") == "size":
            rows = []
            for val in attr.get("values") or []:
                label = str(val.get("displayValue") or val.get("id") or "").strip()
                if not label:
                    continue
                rows.append((label, bool(val.get("selectable"))))
            return rows
    return [("원 사이즈", bool(raw.get("available")))]


def gbp_of(raw: dict) -> float:
    sales = ((raw.get("price") or {}).get("sales") or {})
    value = sales.get("value")
    if value is None:
        raise RuntimeError("missing price")
    return float(value)


def image_paths(url: str) -> list[str]:
    folder = IMG_ROOT / slug_of(url)
    files = sorted(folder.glob("*.jpg"), key=lambda p: int(p.stem) if p.stem.isdigit() else 999)
    return [f"/products/ba-pdp/{slug_of(url)}/{p.name}" for p in files if p.stat().st_size > 4000]


def build(cache: dict[str, str]) -> list[dict]:
    payload = json.loads(INDEX.read_text())
    index = payload["index"]
    existing = json.loads(CATALOG.read_text())
    existing_by_id = {p["id"]: p for p in existing}
    sample = next(p for p in existing if p["id"] == SAMPLE_ID)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    products: list[dict] = []
    failures: list[str] = []
    for url in payload["urls"]:
        pid = "ba-" + slug_of(url)
        sku = sku_of(url)
        if pid == SAMPLE_ID:
            price = krw(float(sample["gbpPrice"]))
            sample["price"] = price
            sample["updatedAt"] = now
            for variant in sample.get("variants") or []:
                variant["price"] = price
            products.append(sample)
            continue
        if pid in existing_by_id:
            products.append(existing_by_id[pid])
            continue
        raw_path = RAW / f"{sku}.json"
        if not raw_path.exists():
            failures.append(f"missing raw {sku}")
            continue
        raw = json.loads(raw_path.read_text())
        images = image_paths(url)
        if not images:
            failures.append(f"missing images {sku}")
            continue
        try:
            gbp = gbp_of(raw)
        except Exception:
            failures.append(f"missing price {sku}")
            continue
        pages = membership(url, index)
        category, sub, tags = classify(url, pages, raw)
        name = raw.get("productName") or sku
        desc_en = clean_text(raw.get("longDescription") or raw.get("shortDescription") or name)
        try:
            desc_ko = translate(desc_en, cache)
            title_ko = name_ko(name, cache)
        except Exception as exc:  # noqa: BLE001
            failures.append(f"translate {sku}: {exc}")
            continue
        color = selected_color(raw) or "Multi"
        color_k = color_ko(color, cache)
        sizes = size_rows(raw)
        size_labels = [s for s, _ in sizes]
        price = krw(gbp)
        feats_en = sentences(desc_en)[:6] or [desc_en]
        features = []
        for sent in feats_en:
            try:
                features.append(translate(sent, cache))
            except Exception as exc:  # noqa: BLE001
                failures.append(f"feature {sku}: {exc}")
                features = []
                break
        if not features:
            continue
        story = []
        story_src = sentences(desc_en)
        if story_src:
            story.append(
                {
                    "titleKo": "제품 이야기",
                    "bodyKo": translate(story_src[0], cache),
                    "image": images[0],
                }
            )
        if len(story_src) > 1:
            story.append(
                {
                    "titleKo": "디테일",
                    "bodyKo": translate(" ".join(story_src[1:3]), cache),
                    "image": images[min(1, len(images) - 1)],
                    "reverse": True,
                }
            )
        gender = gender_of(url, pages, raw)
        chart = size_chart(size_labels, gender)
        in_stock = any(ok for _, ok in sizes) or bool(raw.get("available"))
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
        product = {
            "id": pid,
            "name": name,
            "nameKo": title_ko,
            "brand": "Barbour International",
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
            "descriptionKo": desc_ko,
            "featuresKo": features,
            "techSpecs": [
                {"labelKo": "브랜드", "valueKo": "바버 인터내셔널"},
                {"labelKo": "제품 코드", "valueKo": sku},
                {"labelKo": "색상", "valueKo": color_k if re.search(r"[\uac00-\ud7a3]", color_k) else color},
                {"labelKo": "사이즈", "valueKo": ", ".join(size_labels)},
            ],
            "storySections": story,
            "variants": variants,
        }
        if chart:
            product["sizeChart"] = chart
        products.append(product)
        if len(products) % 20 == 0:
            TR_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2))
            print(f"build {len(products)}", flush=True)
    TR_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2))
    if failures:
        (WORK / "failures.json").write_text(json.dumps(failures, ensure_ascii=False, indent=2))
        print(f"failures {len(failures)}", flush=True)
        for row in failures[:30]:
            print(" ", row, flush=True)
    # sample first, then the rest in crawl order already mostly preserved
    products.sort(key=lambda p: (p["id"] != SAMPLE_ID, p["id"]))
    return products


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    s = session()
    if step in {"all", "crawl"} or not INDEX.exists():
        crawl(s)
    payload = json.loads(INDEX.read_text())
    if step in {"all", "scrape"}:
        scrape(s, payload["urls"])
    if step in {"all", "images"}:
        download_images(s, payload["urls"])
    if step in {"all", "build"}:
        cache = load_cache()
        products = build(cache)
        CATALOG.write_text(json.dumps(products, ensure_ascii=False, indent=2) + "\n")
        print(f"wrote {len(products)} products", flush=True)
        sample = next(p for p in products if p["id"] == SAMPLE_ID)
        print(f"sample price {sample['price']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
