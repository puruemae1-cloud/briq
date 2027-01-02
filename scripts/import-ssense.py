#!/usr/bin/env python3
"""Import SSENSE products into Briq.

Public HTML only (en-gb). Stable ids are ``ss-{ssenseProductId}``. Re-running
skips ids already in the catalogue unless ``--refresh`` is set. Progress is
written to ``src/data/ss/import-state.json`` so a full-catalogue run can resume.

  python3 scripts/import-ssense.py --sample 10
  python3 scripts/import-ssense.py --all --limit 200
  python3 scripts/import-ssense.py --resume

Does not schedule stock or price syncs.
"""
from __future__ import annotations

import argparse
import html as htmlmod
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from ko_qa import gtx_translate  # noqa: E402
from ssense_taxonomy import (  # noqa: E402
    SAMPLE_PLPS,
    classify,
    plp_url,
    walk_leaves,
)

CATALOG = ROOT / "src/data/ss/ss-catalog.json"
STATE = ROOT / "src/data/ss/import-state.json"
COPY = ROOT / "src/data/ss/ss-ko-copy.json"
IMAGE_ROOT = ROOT / "public/products/ss-pdp"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-GB,en;q=0.9",
}
DUTY = "관부가세가 포함된 제품입니다."
MAX_FRAMES = 6
IMAGE_MAX_W = 1000
JPEG_QUALITY = 76

COLOR_KO = {
    "black": "블랙",
    "white": "화이트",
    "brown": "브라운",
    "beige": "베이지",
    "grey": "그레이",
    "gray": "그레이",
    "navy": "네이비",
    "blue": "블루",
    "red": "레드",
    "pink": "핑크",
    "green": "그린",
    "ivory": "아이보리",
    "cream": "크림",
    "gold": "골드",
    "silver": "실버",
    "burgundy": "버건디",
    "khaki": "카키",
    "orange": "오렌지",
    "yellow": "옐로",
    "purple": "퍼플",
    "off-white": "오프화이트",
    "off white": "오프화이트",
}

BRAND_KO = {
    "rick owens": "릭 오웬스",
    "alaia": "알라이아",
    "isabel marant": "이자벨 마랑",
    "cp company": "CP컴퍼니",
    "c.p. company": "CP컴퍼니",
    "rabanne": "라반",
    "paco rabanne": "라반",
    "marc jacobs": "마크 제이콥스",
    "rag & bone": "랙앤본",
    "rag and bone": "랙앤본",
    "ami": "아미",
    "ami paris": "아미",
    "acne studios": "아크네 스튜디오",
    "maison margiela": "메종 마르지엘라",
    "bottega veneta": "보테가 베네타",
    "saint laurent": "생로랑",
    "the row": "더 로우",
    "toteme": "토템",
    "lemaire": "르메르",
    "jil sander": "질 샌더",
    "burberry": "버버리",
    "gucci": "구찌",
    "prada": "프라다",
    "moncler": "몽클레어",
    "stone island": "스톤 아일랜드",
    "our legacy": "아워 레가시",
    "dries van noten": "드리스 반 노튼",
}


def js_round(n: float) -> int:
    return int(n + 0.5) if n >= 0 else int(n - 0.5)


def gbp_to_briq_krw(gbp: float) -> int:
    base = js_round((gbp * 1800 * 1.05 + 200_000) / 10_000) * 10_000
    return js_round((base * 0.95) / 1_000) * 1_000


def fetch(url: str, timeout: int = 35) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    last: Exception | None = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


def fetch_text(url: str) -> str:
    return fetch(url).decode("utf-8", "replace")


def unescape_flight(text: str) -> str:
    return (
        text.replace("\\\\", "\\")
        .replace('\\"', '"')
        .replace("\\/", "/")
    )


def parse_json_ld(page: str) -> dict:
    m = re.search(
        r'<script type="application/ld\+json">(.*?)</script>',
        page,
        re.S,
    )
    if not m:
        raise ValueError("missing JSON-LD")
    return json.loads(m.group(1))


def parse_sizes(page: str) -> list[dict]:
    m = re.search(r'\\"sizes\\":(\[.*?\])', page)
    if not m:
        m = re.search(r'"sizes":(\[.*?\])', page)
        raw = m.group(1) if m else "[]"
    else:
        raw = m.group(1).replace('\\"', '"')
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def parse_category_keyword(page: str) -> str | None:
    m = re.search(
        r'newCategory\\":\{\\"id\\":\d+,\\"level\\":\d+,\\"seoKeyword\\":\{\\"en\\":\\"([^\\"]+)\\"',
        page,
    )
    if m:
        return m.group(1)
    m = re.search(
        r'"newCategory":\{"id":\d+,"level":\d+,"seoKeyword":\{"en":"([^"]+)"',
        page,
    )
    return m.group(1) if m else None


def parse_prices(page: str, fallback: float) -> tuple[float, float | None]:
    regular = None
    lowest = None
    m = re.search(
        r'regularPrice\\":\{\\"full_price\\":\{\\"amount\\":([0-9.]+)',
        page,
    )
    if m:
        regular = float(m.group(1))
    m = re.search(
        r'lowestPrice\\":\{\\"source\\":\\"[^"]+\\",\\"amount\\":([0-9.]+)',
        page,
    )
    if m:
        lowest = float(m.group(1))
    sell = lowest or regular or fallback
    compare = regular if regular and lowest and regular > lowest else None
    return sell, compare


def parse_composition(page: str) -> str:
    m = re.search(
        r'compositionByLanguage\\":\{\\"en\\":\\"(.*?)\\"',
        page,
    )
    if not m:
        return ""
    return htmlmod.unescape(m.group(1).replace("\\/", "/"))


def parse_origin(page: str) -> str:
    m = re.search(
        r'countryOrigin\\":\{\\"nameByLanguage\\":\{\\"en\\":\\"([^\\"]+)\\"',
        page,
    )
    return m.group(1) if m else ""


def plp_product_urls(gender: str, leaf: str, page: int = 1) -> list[str]:
    text = fetch_text(plp_url(gender, leaf, page))
    found: list[str] = []
    for path in re.findall(
        rf'href="(/en-gb/{re.escape(gender)}/product/[^"]+)"',
        text,
    ):
        url = "https://www.ssense.com" + path.split("?")[0]
        if url not in found:
            found.append(url)
    return found


def color_from_name(name: str, description: str) -> str:
    m = re.search(r"Supplier color:\s*(.+)", description or "", re.I)
    if m:
        return m.group(1).strip()
    first = (name or "").split()[0] if name else ""
    return first or "Black"


def color_ko(color: str) -> str:
    key = color.strip().lower()
    if key in COLOR_KO:
        return COLOR_KO[key]
    for token, ko in COLOR_KO.items():
        if token in key:
            return ko
    try:
        translated = gtx_translate(color).strip()
        if translated:
            return translated
    except Exception:
        pass
    return color


def brand_ko(brand: str) -> str:
    return BRAND_KO.get(brand.strip().lower(), brand)


def load_copy() -> dict:
    if not COPY.exists():
        return {}
    data = json.loads(COPY.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def translate_ko(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    last: Exception | None = None
    for attempt in range(4):
        try:
            out = gtx_translate(text).strip()
            if out:
                return out
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"translate failed: {last}")


def slug_sku(sku: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "", sku)


def download_images(product_id: str, sku: str, slug: str) -> list[str]:
    dest = IMAGE_ROOT / product_id
    dest.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required to compress SSENSE images") from exc

    for n in range(1, MAX_FRAMES + 1):
        url = f"https://img.ssensemedia.com/images/{sku}_{n}/{slug}.jpg"
        try:
            raw = fetch(url, timeout=40)
        except Exception:
            if n == 1:
                raise
            break
        if len(raw) < 2000:
            break
        im = Image.open(BytesIO(raw)).convert("RGB")
        if im.width > IMAGE_MAX_W:
            h = max(1, round(im.height * IMAGE_MAX_W / im.width))
            im = im.resize((IMAGE_MAX_W, h), Image.Resampling.LANCZOS)
        out = dest / f"{n}.jpg"
        im.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
        paths.append(f"/products/ss-pdp/{product_id}/{n}.jpg")
    if not paths:
        raise RuntimeError(f"no images for {product_id}")
    return paths


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def product_id_from_url(url: str) -> str:
    m = re.search(r"/(\d+)/?$", url.rstrip("/"))
    if not m:
        raise ValueError(f"no product id in {url}")
    return f"ss-{m.group(1)}"


def build_product(url: str, registered_at: str) -> dict:
    page = fetch_text(url)
    ld = parse_json_ld(page)
    ssense_id = str(ld.get("productID") or url.rstrip("/").rsplit("/", 1)[-1])
    pid = f"ss-{ssense_id}"
    brand = ((ld.get("brand") or {}).get("name") or "").strip() or "SSENSE"
    name_en = (ld.get("name") or "").strip()
    official = f"{brand} {name_en}".strip()
    sku = str(ld.get("sku") or "").strip()
    slug = url.rstrip("/").split("/")[-2]
    offer = ld.get("offers") or {}
    availability = str(offer.get("availability") or "")
    fallback_price = float(offer.get("price") or 0)
    gbp, gbp_list = parse_prices(page, fallback_price)
    if gbp <= 0:
        raise RuntimeError(f"no GBP price for {url}")
    sizes = parse_sizes(page)
    in_stock_sizes = [s for s in sizes if int(s.get("stock") or 0) > 0]
    in_stock = bool(in_stock_sizes) or availability.endswith("InStock")
    if not in_stock:
        raise RuntimeError(f"sold out {url}")
    keyword = parse_category_keyword(page)
    classified = classify(url, keyword, official)
    description_en = (ld.get("description") or "").strip()
    composition = parse_composition(page)
    origin = parse_origin(page)
    color = color_from_name(name_en, description_en)
    images = download_images(pid, sku, slug)
    curated = load_copy().get(pid) or {}
    if curated.get("nameKo") and curated.get("descriptionKo"):
        name_ko = str(curated["nameKo"]).strip()
        desc_ko = str(curated["descriptionKo"]).strip()
        features = [str(x).strip() for x in (curated.get("featuresKo") or []) if str(x).strip()]
        color_name_ko = str(curated.get("colorNameKo") or color_ko(color))
    else:
        name_ko_core = translate_ko(name_en)
        brand_ko_name = brand_ko(brand)
        name_ko = f"{brand_ko_name} {name_ko_core}".strip()
        desc_ko = translate_ko(re.sub(r"\s+", " ", description_en.replace("·", ". ")))
        features = []
        for line in description_en.splitlines():
            line = line.strip(" ·-\t")
            if line and not line.lower().startswith("supplier color"):
                features.append(translate_ko(line))
        if composition:
            features.append("소재: " + translate_ko(composition))
        if origin:
            features.append("제조국: " + translate_ko(origin))
        features = [f for f in features if f][:8]
        color_name_ko = color_ko(color)
    price = gbp_to_briq_krw(gbp)
    compare = gbp_to_briq_krw(gbp_list) if gbp_list else None
    color_key = re.sub(r"[^a-z0-9]+", "-", color.lower()).strip("-") or "default"
    variants = []
    size_rows = sizes or [{"name": "One Size", "sku": sku, "stock": 1}]
    for size in size_rows:
        size_name = str(size.get("name") or "One Size")
        stock = int(size.get("stock") or 0)
        size_sku = str(size.get("sku") or sku)
        variants.append(
            {
                "id": f"{pid}-{slug_sku(size_name).lower() or 'os'}",
                "name": f"{official} — {size_name}",
                "nameKo": f"{name_ko} — {size_name}",
                "sku": size_sku,
                "size": size_name,
                "colorKey": color_key,
                "colorNameKo": color_name_ko,
                "gbpPrice": gbp,
                "price": price,
                **({"compareAtPrice": compare} if compare else {}),
                "image": images[0],
                "inStock": stock > 0,
            }
        )
    tags = [
        "ssense",
        classified["gender"] if classified["gender"] != "everything-else" else "everything-else",
        classified["leaf"],
        *classified["collections"],
        brand.lower(),
    ]
    product = {
        "id": pid,
        "name": official,
        "nameKo": name_ko,
        "brand": "SSENSE",
        "price": price,
        "category": "luxury",
        "subcategory": classified["subcategory"],
        "ssCollections": classified["collections"],
        "tags": tags,
        "descriptionKo": f"{desc_ko}\n\n{DUTY}",
        "image": images[0],
        "images": images,
        "hoverImage": images[1] if len(images) > 1 else images[0],
        "accent": "#1a1a1a",
        "gbpPrice": gbp,
        "sku": sku,
        "sourceUrl": url,
        "inStock": True,
        "registeredAt": registered_at,
        "color": color,
        "colorNameKo": color_name_ko,
        "shopColorKey": color_key,
        "variants": variants,
        "featuresKo": features,
        "designer": brand,
    }
    if compare:
        product["compareAtPrice"] = compare
        product["gbpListPrice"] = gbp_list
        product["badge"] = "Sale"
    return product


def pick_sample(limit: int, existing_ids: set[str]) -> list[str]:
    urls: list[str] = []
    seen_brands: set[str] = set()
    for gender, leaf in SAMPLE_PLPS:
        if len(urls) >= limit:
            break
        candidates: list[str] = []
        for page in (1, 2, 3):
            try:
                candidates.extend(plp_product_urls(gender, leaf, page))
            except Exception as exc:  # noqa: BLE001
                print(f"PLP fail {gender}/{leaf} p{page}: {exc}", flush=True)
                break
            brands = {
                u.split("/product/")[1].split("/")[0]
                for u in candidates
                if "/product/" in u
            }
            if brands - {"adidas-originals", "adidas", "nike", "new-balance", "rick-owens"}:
                break
            if page == 1 and brands - {"adidas-originals", "adidas", "nike", "new-balance"}:
                # Keep paging when page 1 is only a repeated maison.
                continue
        for url in candidates:
            pid = product_id_from_url(url)
            if pid in existing_ids:
                continue
            brand = url.split("/product/")[1].split("/")[0]
            if brand in {"adidas-originals", "adidas", "nike", "new-balance"}:
                continue
            if brand in seen_brands and len(urls) < limit - 1:
                continue
            urls.append(url)
            seen_brands.add(brand)
            break
        time.sleep(0.35)
    if len(urls) < limit:
        for gender, leaf in SAMPLE_PLPS:
            if len(urls) >= limit:
                break
            for url in plp_product_urls(gender, leaf, 1):
                pid = product_id_from_url(url)
                if pid in existing_ids or url in urls:
                    continue
                urls.append(url)
                if len(urls) >= limit:
                    break
    return urls[:limit]


def iter_all_urls(state: dict) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    start = state.get("leafIndex", 0)
    leaves = list(walk_leaves())
    for idx, (gender, leaf) in enumerate(leaves):
        if idx < start:
            continue
        page = 1
        empty_pages = 0
        while page <= 40:
            try:
                batch = plp_product_urls(gender, leaf, page)
            except Exception as exc:  # noqa: BLE001
                print(f"PLP fail {gender}/{leaf} p{page}: {exc}", flush=True)
                break
            new = [u for u in batch if u not in seen]
            if not new:
                empty_pages += 1
                if empty_pages >= 1:
                    break
            else:
                empty_pages = 0
            for url in new:
                seen.add(url)
                urls.append(url)
            if len(batch) < 120:
                break
            page += 1
            time.sleep(0.25)
        state["leafIndex"] = idx + 1
        save_json(STATE, state)
    return urls


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sample", type=int, default=0, help="Import N diverse in-stock samples")
    ap.add_argument("--all", action="store_true", help="Walk every SSENSE leaf PLP")
    ap.add_argument("--limit", type=int, default=0, help="Stop after N successful imports")
    ap.add_argument("--resume", action="store_true", help="Resume from import-state.json")
    ap.add_argument("--refresh", action="store_true", help="Rebuild ids already in the catalogue")
    ap.add_argument("--urls", default="", help="Comma-separated PDP URLs")
    args = ap.parse_args()

    catalog = load_json(CATALOG, [])
    if not isinstance(catalog, list):
        raise SystemExit("ss-catalog.json must be a list")
    by_id = {p["id"]: p for p in catalog if isinstance(p, dict) and p.get("id")}
    state = load_json(STATE, {"done": [], "failed": {}, "leafIndex": 0})
    registered_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if args.urls:
        urls = [u.strip() for u in args.urls.split(",") if u.strip()]
    elif args.sample:
        urls = pick_sample(args.sample, set() if args.refresh else set(by_id))
    elif args.all or args.resume:
        urls = iter_all_urls(state if args.resume or args.all else {"leafIndex": 0})
    else:
        ap.print_help()
        return 2

    imported = 0
    for url in urls:
        pid = product_id_from_url(url)
        if pid in by_id and not args.refresh:
            print(f"skip existing {pid}", flush=True)
            continue
        try:
            product = build_product(url, registered_at)
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL {url}: {exc}", flush=True)
            state.setdefault("failed", {})[pid] = str(exc)
            save_json(STATE, state)
            continue
        by_id[pid] = product
        state.setdefault("done", [])
        if pid not in state["done"]:
            state["done"].append(pid)
        state.get("failed", {}).pop(pid, None)
        save_json(CATALOG, list(by_id.values()))
        save_json(STATE, state)
        imported += 1
        print(
            f"OK {pid} {product['subcategory']} {product['name']} £{product['gbpPrice']}",
            flush=True,
        )
        if args.limit and imported >= args.limit:
            break
        if args.sample and imported >= args.sample:
            break
        time.sleep(0.4)

    print(f"imported {imported}; catalogue {len(by_id)}", flush=True)
    return 0 if imported or by_id else 1


if __name__ == "__main__":
    sys.exit(main())
