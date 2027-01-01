#!/usr/bin/env python3
"""Build the Vivienne Westwood UK sale catalogue from official PDPs.

Sale prices come from the Smart Store upload JSON (selling / list KRW).
Photos, English titles, sizes, and stock come from the UK Product-Variation
endpoint. Existing Briq Korean copy is reused when the SKU is already in the
maison catalogue.

  python3 scripts/build-vw-sale-catalog.py --sale-json PATH
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from curl_cffi import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from duty_note import apply_duty_included  # noqa: E402
from ko_qa import has_hangul, is_good_korean  # noqa: E402
from vw_common import clean_html_text, normalize_image_url, slugify  # noqa: E402

VW = ROOT / "src/data/vw/vw-catalog.json"
OUT = ROOT / "src/data/vw/vw-sale-catalog.json"
CACHE = ROOT / "src/data/vw/vw-translate-cache.json"
IMG_ROOT = ROOT / "public/products/vws-pdp"
PDP_CACHE = Path("/tmp/vw-sale-pdp")
VARIATION = (
    "https://www.viviennewestwood.com/on/demandware.store/"
    "Sites-viviennewestwood-uk-Site/en_GB/Product-Variation?pid={pid}&format=ajax"
)
COLOR_KO = {
    "BLACK": "블랙",
    "RED": "레드",
    "KHAKI": "카키",
    "MULTI": "멀티",
    "MULTICOLOUR": "멀티컬러",
    "BLUE": "블루",
    "LIME GREEN": "라임 그린",
    "CHESTNUT": "체스트넛",
    "FRASER PINK": "프레이저 핑크",
    "PEARL WHITE": "펄 화이트",
    "PRIMAVERA CHERUBS": "프리마베라 체럽스",
    "NAVY": "네이비",
    "WHITE": "화이트",
    "OFF BLACK": "오프 블랙",
    "GREY": "그레이",
    "CHARCOAL/RED": "차콜/레드",
    "DARK BLUE": "다크 블루",
    "BLACK/BEIGE": "블랙/베이지",
    "PINK": "핑크",
    "IVORY/PINK": "아이보리/핑크",
    "ABSENCE OF MODELS": "앱센스 오브 모델스",
    "BLOSSOM": "블라썸",
    "GREY MELANGE/NAVY": "그레이 멜란지/네이비",
    "DARK GREY MELANGE": "다크 그레이 멜란지",
    "GINGER": "진저",
    "BLACK/MULTICOLOR": "블랙/멀티컬러",
    "BLACK/DIAMANTE ORB": "블랙/디아망테 오브",
    "YELLOW": "옐로",
    "SHINY BLUE/BROWN": "샤이니 블루/브라운",
    "BRONZE": "브론즈",
    "WHITE/BLUE": "화이트/블루",
    "FOREST SHADOW": "포레스트 섀도우",
    "OXBLOOD RED": "옥스블러드 레드",
    "RED SCRIBBLE CHECK": "레드 스크리블 체크",
    "DARK MAHOGANY": "다크 마호가니",
    "CAMEL": "카멜",
    "MIDNIGHT BLUE/BLACK": "미드나이트 블루/블랙",
    "BURGUNDY STRIPE": "버건디 스트라이프",
    "INK STRIPE": "잉크 스트라이프",
    "THYME STRIPE": "타임 스트라이프",
    "GREY MELANGE": "그레이 멜란지",
    "BLACK WHITE": "블랙 화이트",
    "PEARL": "펄",
    "BEIGE": "베이지",
    "OXBLOOD": "옥스블러드",
    "BORDEAUX": "보르도",
    "PURPLE": "퍼플",
    "NAVY BLUE": "네이비 블루",
    "BLACK POLKA DOTS": "블랙 폴카 도트",
    "LIMESTONE": "라임스톤",
    "MOTHER OF PEARL": "마더 오브 펄",
    "GARNET RED": "가넷 레드",
    "BLUE/BROWN": "블루/브라운",
    "MELANGE TOBACCO": "멜란지 토바코",
    "DOVE WHITE": "도브 화이트",
    "ROSE": "로즈",
    "STONE": "스톤",
    "RASPBERRY": "라즈베리",
    "GRAPHITE": "그래파이트",
    "HERRINGBONE STRIPE": "헤링본 스트라이프",
    "BLACK/ORANGE": "블랙/오렌지",
    "ROSES": "로지스",
    "ORB FRAME CHERUBS": "오브 프레임 체럽스",
    "GATES OF INDIA": "게이츠 오브 인디아",
    "BOUCHER CHERUBS": "부셰 체럽스",
    "RED/CORSET": "레드/코르셋",
    "BROWN": "브라운",
    "RUST BIZARRE PRINT": "러스트 비자르 프린트",
    "LIGHT BLUE": "라이트 블루",
    "LIGHT GREY": "라이트 그레이",
    "APRICOT": "애프리콧",
    "AUBERGINE": "오베르진",
    "DARK BROWN": "다크 브라운",
    "ANTHRACITE": "앤트러사이트",
    "PETROL": "페트롤",
    "PRUNE": "프론",
    "BLUE TARTAN": "블루 타탄",
    "BEIGE/BLACK": "베이지/블랙",
    "BLACK CROC": "블랙 크록",
    "LIME GREEN CROC": "라임 그린 크록",
}


def stored_price(selling: int) -> tuple[int, int]:
    target = round(selling * 0.97 / 1000) * 1000
    guess = round(target / 0.95)
    for delta in range(0, 120):
        for stored in (guess - delta, guess + delta):
            if stored > 0 and round(stored * 0.95 / 1000) * 1000 == target:
                return target, stored
    raise RuntimeError(f"no stored price for {selling}")


def strip_brand(name: str) -> str:
    text = re.sub(r"^비비안\s*웨스트우드\s*", "", (name or "").strip())
    return text or name


def gender_of(url: str, korean: str) -> str:
    path = (url or "").lower()
    if "/men/" in path and "/women/" not in path:
        return "men"
    if "/women/" in path:
        return "women"
    if "남성" in korean and "여성" not in korean:
        return "men"
    return "women"


def category_of(url: str, korean: str) -> str:
    path = (url or "").lower()
    if "/bags/" in path:
        return "bags"
    if "/shoes/" in path:
        return "shoes"
    if "/watches/" in path:
        return "watches"
    if "/jewellery/" in path or "/jewelry/" in path or "/accessories/" in path:
        return "accessories"
    if "/clothing/" in path or "/ready-to-wear/" in path:
        return "luxury"
    if any(word in korean for word in ("숄더백", "핸드백", "크로스", "토트", "클러치", "백팩", "쇼퍼", "홀드올", "파우치", "브리프")):
        return "bags"
    if any(word in korean for word in ("슈즈", "부츠", "힐", "트레이너", "더비", "몽크", "로퍼", "샌들")):
        return "shoes"
    if "워치" in korean or "시계" in korean:
        return "watches"
    if any(word in korean for word in ("지갑", "카드", "스카프", "비니", "모자", "양말", "넥타이", "벨트", "장갑", "키링", "열쇠", "참", "손수건", "베레", "목걸이", "반지", "귀걸이", "팔찌", "브로치")):
        return "accessories"
    return "luxury"


def placement(existing: dict | None, url: str, korean: str) -> tuple[str, str, list[str]]:
    if existing and existing.get("vwCollections") and existing.get("category") and existing.get("subcategory"):
        return existing["category"], existing["subcategory"], list(existing["vwCollections"])
    category = category_of(url, korean)
    gender = gender_of(url, korean)
    path = (url or "").lower()
    if category == "bags":
        if gender == "men":
            return "bags", "vw-men-bags-all", [
                "vivienne-westwood-bags", "vw-bags", "vw-men-bags", "vw-men-bags-all",
            ]
        return "bags", "vw-women-bags-all", [
            "vivienne-westwood-bags", "vw-bags", "vw-women-bags", "vw-women-bags-all",
        ]
    if category == "shoes":
        if gender == "men":
            return "shoes", "vw-men-shoes-all", [
                "vivienne-westwood-shoes", "vw-shoes", "vw-men-shoes", "vw-men-shoes-all",
            ]
        return "shoes", "vw-women-shoes-all", [
            "vivienne-westwood-shoes", "vw-shoes", "vw-women-shoes", "vw-women-shoes-all",
        ]
    if category == "watches":
        return "watches", "vw-women-watches-all", [
            "vivienne-westwood-watches", "vw-watches", "vw-women-watches", "vw-women-watches-all",
        ]
    if category == "accessories":
        jewellery = "/jewellery/" in path or "/jewelry/" in path or any(
            word in korean for word in ("목걸이", "반지", "귀걸이", "팔찌", "브로치", "주얼리")
        )
        if jewellery:
            return "accessories", "vw-women-jewellery-all", [
                "vivienne-westwood-accessories", "vw-accessories",
                "vw-women-accessories", "vw-women-jewellery", "vw-women-jewellery-all",
            ]
        if gender == "men":
            return "accessories", "vw-men-acc-all", [
                "vivienne-westwood-accessories", "vw-accessories",
                "vw-men-accessories", "vw-men-acc-all",
            ]
        return "accessories", "vw-women-acc-all", [
            "vivienne-westwood-accessories", "vw-accessories",
            "vw-women-accessories", "vw-women-acc-all",
        ]
    if gender == "men":
        return "luxury", "vw-men-rtw-all", [
            "vivienne-westwood", "vw-men", "vw-men-rtw", "vw-men-rtw-all",
        ]
    return "luxury", "vw-women-rtw-all", [
        "vivienne-westwood", "vw-women", "vw-women-rtw", "vw-women-rtw-all",
    ]


def image_urls(product: dict) -> list[str]:
    images = ((product.get("images") or {}).get("extraLarge")) or ((product.get("images") or {}).get("large")) or []
    urls: list[str] = []
    for item in images:
        raw = item.get("url") if isinstance(item, dict) else str(item)
        url = normalize_image_url(raw or "")
        if url and url not in urls:
            urls.append(url)
    return urls


def sizes_of(product: dict) -> list[tuple[str, bool]]:
    for attr in product.get("variationAttributes") or []:
        if attr.get("attributeId") != "size" and attr.get("id") != "size":
            continue
        rows = []
        for value in attr.get("values") or []:
            label = str(value.get("displayValue") or value.get("value") or value.get("id") or "").strip()
            if not label:
                continue
            rows.append((label, bool(value.get("selectable"))))
        if rows:
            return rows
    return [("OS", bool(product.get("available")))]


def color_of(product: dict) -> str:
    for attr in product.get("variationAttributes") or []:
        if attr.get("attributeId") == "color" or attr.get("id") == "color":
            for value in attr.get("values") or []:
                if value.get("selected") or len(attr.get("values") or []) == 1:
                    return str(value.get("displayValue") or value.get("value") or "").strip()
    return ""



def fetch_pdp(pid: str) -> dict:
    PDP_CACHE.mkdir(parents=True, exist_ok=True)
    cache = PDP_CACHE / f"{pid}.json"
    if cache.is_file() and cache.stat().st_size > 200:
        return json.loads(cache.read_text())
    session = requests.Session(impersonate="chrome")
    last = None
    for attempt in range(4):
        try:
            response = session.get(VARIATION.format(pid=pid), timeout=40)
            response.raise_for_status()
            payload = response.json()
            product = payload.get("product") or {}
            if not product.get("productName"):
                raise RuntimeError("no product")
            cache.write_text(json.dumps(product, ensure_ascii=False))
            return product
        except Exception as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{pid}: {last}")


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 2000:
        return
    session = requests.Session(impersonate="chrome")
    last = None
    for attempt in range(4):
        try:
            response = session.get(url, timeout=60)
            response.raise_for_status()
            data = response.content
            if len(data) < 1500:
                raise RuntimeError(f"tiny {len(data)}")
            dest.write_bytes(data)
            return
        except Exception as exc:
            last = exc
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"download {url}: {last}")


def translate(text: str, cache: dict[str, str]) -> str:
    key = (text or "").strip()
    if not key:
        return ""
    cached = cache.get(key)
    if cached and (is_good_korean(cached) or has_hangul(cached)):
        return cached
    last = None
    query = urllib.parse.quote(key[:4500])
    url = (
        "https://translate.googleapis.com/translate_a/single"
        f"?client=gtx&sl=en&tl=ko&dt=t&q={query}"
    )
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as response:
                data = json.loads(response.read().decode())
            out = "".join(part[0] for part in data[0] if part and part[0]).strip()
        except Exception as exc:
            last = exc
            print(f"translate retry {attempt + 1} {key[:48]!r}: {exc}", flush=True)
            time.sleep(1.5 * (attempt + 1))
            continue
        if out and (is_good_korean(out) or has_hangul(out)):
            cache[key] = out
            return out
        last = out
        time.sleep(1.2 * (attempt + 1))
    print(f"WARN translate failed {key!r}: {last}", flush=True)
    return ""


def korean_copy(existing: dict | None, product: dict, store_name: str, cache: dict[str, str]) -> tuple[str, str, list[str]]:
    if existing and has_hangul(existing.get("nameKo") or "") and has_hangul(existing.get("descriptionKo") or ""):
        name_ko = existing["nameKo"]
        desc = existing.get("descriptionKo") or name_ko
        feats = [f for f in (existing.get("featuresKo") or []) if has_hangul(f)]
        return name_ko, desc, feats
    name_ko = strip_brand(store_name)
    short = clean_html_text(html.unescape(product.get("shortDescription") or ""))
    long = clean_html_text(html.unescape(product.get("longDescription") or ""))
    desc_ko = translate(short, cache) if short else ""
    feats: list[str] = []
    bullets = re.findall(r"<li>(.*?)</li>", product.get("longDescription") or "", flags=re.I | re.S)
    for bullet in bullets[:8]:
        text = clean_html_text(html.unescape(bullet))
        ko = translate(text, cache) if text else ""
        if ko and ko not in feats:
            feats.append(ko)
    if not desc_ko:
        desc_ko = translate(long, cache) if long else name_ko
    if not has_hangul(desc_ko):
        desc_ko = name_ko
    return name_ko, desc_ko, feats


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sale-json", required=True)
    args = parser.parse_args()
    sale = json.loads(Path(args.sale_json).read_text())
    items = sale["uploadedItems"]
    maison = {p.get("sku"): p for p in json.loads(VW.read_text())}
    cache = json.loads(CACHE.read_text()) if CACHE.is_file() else {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    print(f"fetch {len(items)} UK PDPs", flush=True)
    pdps: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(fetch_pdp, item["officialCode"]): item["officialCode"] for item in items}
        done = 0
        for fut in as_completed(futs):
            code = futs[fut]
            pdps[code] = fut.result()
            done += 1
            if done % 40 == 0:
                print(f"  pdp {done}/{len(items)}", flush=True)

    jobs: list[tuple[str, Path]] = []
    products: list[dict] = []
    for item in items:
        code = item["officialCode"]
        product = pdps[code]
        urls = image_urls(product)
        if not urls:
            raise SystemExit(f"no official photos for {code}")
        sale_gbp = ((product.get("price") or {}).get("sales") or {}).get("value")
        list_gbp = ((product.get("price") or {}).get("list") or {}).get("value")
        if sale_gbp is not None and abs(float(sale_gbp) - float(item["saleGbp"])) > 0.05:
            print(f"WARN gbp sale {code} site {sale_gbp} json {item['saleGbp']}", flush=True)
        if list_gbp is not None and abs(float(list_gbp) - float(item["wasGbp"])) > 0.05:
            print(f"WARN gbp list {code} site {list_gbp} json {item['wasGbp']}", flush=True)
        folder = "sale-" + slugify(code)
        for index, url in enumerate(urls, 1):
            jobs.append((url, IMG_ROOT / folder / f"{index}.jpg"))
        item["_urls"] = urls
        item["_folder"] = folder

    print(f"download {len(jobs)} official photos", flush=True)
    failed = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(download, url, dest) for url, dest in jobs]
        done = 0
        for fut in as_completed(futs):
            done += 1
            try:
                fut.result()
            except Exception as exc:
                failed += 1
                print("FAIL", exc, flush=True)
            if done % 80 == 0:
                print(f"  img {done}/{len(jobs)}", flush=True)
    if failed:
        raise SystemExit(f"photo downloads failed: {failed}")

    for item in items:
        code = item["officialCode"]
        product = pdps[code]
        existing = maison.get(code)
        name_en = (product.get("productName") or "").strip() or (existing or {}).get("name") or code
        if not existing:
            print(f"translate {code}", flush=True)
        name_ko, desc_ko, feats = korean_copy(existing, product, item["koreanName"], cache)
        if not existing:
            CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n")
        stamped = {"descriptionKo": desc_ko}
        apply_duty_included(stamped)
        desc_ko = stamped["descriptionKo"]
        display, stored = stored_price(int(item["sellingKrw"]))
        compare = int(item["listKrw"])
        category, subcategory, collections = placement(
            existing, product.get("selectedProductUrl") or "", item["koreanName"]
        )
        folder = item["_folder"]
        images = [f"/products/vws-pdp/{folder}/{i}.jpg" for i in range(1, len(item["_urls"]) + 1)]
        color = color_of(product) or (existing or {}).get("color") or ""
        color_ko = ""
        if existing:
            prev = next((v.get("colorNameKo") for v in existing.get("variants") or [] if v.get("colorNameKo")), "") or ""
            if prev and prev != "기본" and has_hangul(prev):
                color_ko = prev
        if not color_ko and color:
            color_ko = COLOR_KO.get(color.strip().upper()) or translate(color, cache) or color
        sizes = sizes_of(product)
        pid = "vw-sale-" + slugify(code)
        variants = []
        for size, ok in sizes:
            variants.append(
                {
                    "id": f"{pid}-{slugify(size)}",
                    "name": f"{name_en} — {size}",
                    "nameKo": f"{name_ko} — {size}",
                    "sku": f"{code}-{size}",
                    "size": size,
                    "colorKey": slugify(color) or "c0",
                    "colorName": color,
                    "colorNameKo": color_ko or color,
                    "gbpPrice": float(item["saleGbp"]),
                    "price": stored,
                    "compareAtPrice": compare,
                    "image": images[0],
                    "images": images,
                    "inStock": bool(ok),
                    "sourceUrl": "https://www.viviennewestwood.com" + (product.get("selectedProductUrl") or ""),
                }
            )
        in_stock = any(v["inStock"] for v in variants)
        products.append(
            {
                "id": pid,
                "name": name_en,
                "nameKo": name_ko,
                "brand": "Vivienne Westwood",
                "price": stored,
                "compareAtPrice": compare,
                "category": category,
                "subcategory": subcategory,
                "vwCollections": collections,
                "tags": ["vivienne-westwood", "비비안 웨스트우드", "sale", code, *collections],
                "image": images[0],
                "hoverImage": images[1] if len(images) > 1 else images[0],
                "images": images,
                "accent": "#1a1a1a",
                "badge": "Sale",
                "gbpPrice": float(item["saleGbp"]),
                "gbpListPrice": float(item["wasGbp"]),
                "sku": code,
                "productCode": code,
                "sourceUrl": "https://www.viviennewestwood.com" + (product.get("selectedProductUrl") or ""),
                "inStock": in_stock,
                "registeredAt": now,
                "color": color,
                "colorNameKo": color_ko or color,
                "descriptionKo": desc_ko,
                "featuresKo": feats or [name_ko],
                "variants": variants,
            }
        )
        print(f"built {pid} display {display} photos {len(images)} stock {in_stock}", flush=True)

    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n")
    OUT.write_text(json.dumps(products, ensure_ascii=False, indent=2) + "\n")
    print(f"wrote {len(products)} -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
