#!/usr/bin/env python3
"""Build the Herno women sale catalogue from the London Newlove upload report.

Reads the store JSON, fetches official Herno GB/KR PDPs, downloads gallery
photos, and writes src/data/hr/hr-catalog.json.

  python3 scripts/import-herno-sale-women.py
"""
from __future__ import annotations

import argparse
import json
import math
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE_JSON = Path(
    "/cursor/stores/bc-95faad35-e48c-442d-8727-da1ef91f4170/internal/herno-sale-women-100.json"
)
CACHE = Path("/tmp/herno-sale-cache")
OUT_JSON = ROOT / "src/data/hr/hr-catalog.json"
IMG_ROOT = ROOT / "public/products/hr-pdp"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
DUTY_INCLUDED = "관부가세가 포함된 제품입니다."
DUTY_EXCLUDED = "관부가세가 미포함된 제품입니다."

MATERIAL_MAP = (
    ("MAIN FABRIC", "겉감"),
    ("LINING", "안감"),
    ("TRIMMING 2", "장식 2"),
    ("TRIMMING", "장식"),
    ("PADDING", "충전재"),
    ("FILLING", "충전재"),
    ("POLYESTER", "폴리에스터"),
    ("POLYAMIDE", "폴리아미드"),
    ("VISCOSE / RAYON", "비스코스/레이온"),
    ("VISCOSE", "비스코스"),
    ("RAYON", "레이온"),
    ("COTTON", "코튼"),
    ("WOOL", "울"),
    ("CASHMERE", "캐시미어"),
    ("SILK", "실크"),
    ("ALPACA", "알파카"),
    ("ELASTANE", "엘라스테인"),
    ("NYLON", "나일론"),
    ("ACRYLIC", "아크릴"),
    ("MODAL", "모달"),
    ("CUPRO", "큐프라"),
    ("ACETATE", "아세테이트"),
    ("POLYURETHANE", "폴리우레탄"),
    ("GOOSE DOWN", "구스다운"),
    ("DUCK DOWN", "덕다운"),
    ("DOWN", "다운"),
    ("FEATHER", "페더"),
    ("LEATHER", "가죽"),
)


def js_round(value: float) -> int:
    return int(math.floor(value + 0.5))


def nearest_1000(value: float) -> int:
    return js_round(value / 1000) * 1000


def display_price(selling: int) -> int:
    return nearest_1000(selling * 0.97)


def stored_price(display: int) -> int:
    guess = js_round(display / 0.95)
    for delta in range(0, 40):
        for price in (guess - delta, guess + delta):
            if price > 0 and js_round((price * 0.95) / 1000) * 1000 == display:
                return price
    raise SystemExit(f"no stored price for display {display}")


def fetch(url: str, dest: Path | None = None, binary: bool = False) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    last: Exception | None = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                data = resp.read()
            if dest is not None:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            return data
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


def cached_html(url: str, name: str) -> str:
    path = CACHE / name
    if path.is_file() and path.stat().st_size > 1000:
        return path.read_text(errors="replace")
    data = fetch(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    time.sleep(0.25)
    return data.decode("utf-8", "replace")


def mobify_product(html: str, pid: str) -> dict:
    match = re.search(
        r'<script id="mobify-data" type="application/json">(.*?)</script>',
        html,
        re.S,
    )
    if not match:
        raise RuntimeError(f"no mobify data for {pid}")
    data = json.loads(match.group(1))

    def walk(obj):
        if isinstance(obj, dict):
            if obj.get("id") == pid and "longDescription" in obj:
                return obj
            for value in obj.values():
                hit = walk(value)
                if hit:
                    return hit
        elif isinstance(obj, list):
            for value in obj:
                hit = walk(value)
                if hit:
                    return hit
        return None

    product = walk(data)
    if not product:
        raise RuntimeError(f"product {pid} missing from page")
    return product


def html_to_text(value: str) -> str:
    text = unescape(value or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


FIBER_CODE = {
    "WOR": "울",
    "WO": "울",
    "WV": "버진 울",
    "WS": "캐시미어",
    "WP": "알파카",
    "WK": "캐멀",
    "PL": "폴리에스터",
    "PLR": "폴리에스터",
    "PA": "폴리아미드",
    "PAR": "폴리아미드",
    "VI": "비스코스",
    "EA": "엘라스테인",
    "AF": "기타 섬유",
    "MD": "모달",
    "SEM": "실크",
    "SE": "실크",
    "CO": "코튼",
    "AC": "아세테이트",
    "PC": "아크릴",
}
FIBER_PREFIX = re.compile(r"^(?:\d+%\s*[A-Z]{1,4}\s*-\s*)+")


def polish_ko(text: str, english_title: str) -> str:
    out = text or ""
    if re.search(r"lynx", english_title or "", re.I) or "링스" in out or "린스" in out or "란스" in out:
        out = out.replace("란스 이펙트", "링스 이펙트")
        out = out.replace("린스 이펙트", "링스 이펙트")
        out = out.replace("란스 모피", "링스 모피")
        out = out.replace("린스 모피", "링스 모피")
    out = out.replace("SOFIA", "소피아").replace("Sofia", "소피아")
    out = out.replace("A-셰이프", "A라인").replace("A 셰이프", "A라인")
    out = out.replace("폴리아마드", "폴리아미드")
    out = out.replace("트리밍 2", "장식 2").replace("트리밍", "장식")
    out = out.replace("Herno", "에르노").replace("HERNO", "에르노")
    out = out.replace(" & ", " ")
    return out


def expand_fiber_codes(text: str) -> str:
    raw = (text or "").strip()
    if not raw or re.search(r"[가-힣]", raw):
        return raw
    if not re.search(r"\d+%\s*[A-Z]{1,4}", raw):
        return raw
    parts = [
        f"{pct}% {FIBER_CODE.get(code, code)}"
        for pct, code in re.findall(r"(\d+)%\s*([A-Z]{1,4})", raw)
    ]
    return "겉감: " + ", ".join(parts) if parts else raw


def polish_material(text: str, english_title: str) -> str:
    lines = []
    for raw in (text or "").splitlines():
        line = FIBER_PREFIX.sub("", raw).strip(" -")
        line = polish_ko(line, english_title)
        line = re.sub(r"안감\s*:", "안감:", line)
        if line:
            lines.append(line)
    joined = "\n".join(lines)
    if joined and not re.search(r"[가-힣]", joined):
        return expand_fiber_codes(joined.replace("\n", " "))
    return joined


def listing_place(url: str) -> tuple[str, str, list[str]]:
    path = url.lower()
    if "/accessories/bags/" in path:
        return "bags", "hr-women-bags", ["herno", "hr-women-bags", "women", "bags", "sale"]
    if "/accessories/footwear/" in path:
        return "shoes", "hr-women-shoes", ["herno", "hr-women-shoes", "women", "shoes", "sale"]
    if "/accessories/" in path:
        return (
            "accessories",
            "hr-women-accessories",
            ["herno", "hr-women-accessories", "women", "accessories", "sale"],
        )
    return "luxury", "hr-women", ["herno", "hr-women", "women", "sale"]


def size_slug(size: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", size.lower()).strip("-")
    if slug:
        return slug
    if size.strip() in {"단일", "원 사이즈", "OS", "TU"}:
        return "os"
    return "size"


def korean_material(raw: str) -> str:
    text = html_to_text(raw)
    if not text:
        return ""
    if re.search(r"[A-Za-z]{4,}", text) and not re.search(r"[가-힣]", text):
        upper = text.upper()
        for src, dst in MATERIAL_MAP:
            upper = upper.replace(src, dst)
        text = upper
    lines = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip(" -")
        line = re.sub(r"^100%\s*PL\s*-?\s*", "", line, flags=re.I)
        if line:
            lines.append(line)
    return "\n".join(lines)


def color_key(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "colour").lower()).strip("-")
    return slug or "colour"


def image_urls(product: dict) -> list[str]:
    urls: list[str] = []
    for group in product.get("imageGroups") or []:
        for image in group.get("images") or []:
            url = image.get("disBaseLink") or image.get("link")
            if url and url not in urls:
                urls.append(url.split("?")[0])
    return urls


def orderable_sizes(product: dict) -> list[str]:
    for attr in product.get("variationAttributes") or []:
        if attr.get("id") == "size":
            return [
                str(value.get("value") or value.get("name"))
                for value in attr.get("values") or []
                if value.get("orderable")
            ]
    return []


def download_images(pid_slug: str, urls: list[str]) -> list[str]:
    folder = IMG_ROOT / pid_slug
    folder.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    for index, url in enumerate(urls, start=1):
        dest = folder / f"{index}.jpg"
        if not dest.is_file() or dest.stat().st_size < 2048:
            fetch(url, dest, binary=True)
            time.sleep(0.05)
        if dest.stat().st_size < 2048:
            raise RuntimeError(f"tiny image {dest}")
        paths.append(f"/products/hr-pdp/{pid_slug}/{index}.jpg")
    if not paths:
        raise RuntimeError(f"no images for {pid_slug}")
    return paths


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--remaining", action="store_true")
    args = parser.parse_args()
    report = json.loads(STORE_JSON.read_text())
    products_in = report["remainingProducts"] if args.remaining else report["products"]
    expected = 244 if args.remaining else 100
    if len(products_in) != expected:
        raise SystemExit(f"expected {expected} products, got {len(products_in)}")

    existing = []
    if args.remaining:
        existing = json.loads(OUT_JSON.read_text())
        if len(existing) != 100:
            raise SystemExit(f"expected existing catalogue of 100, got {len(existing)}")
        existing_ids = {item["id"] for item in existing}

    registered_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    catalog = []
    failures = []

    for index, row in enumerate(products_in, start=1):
        pid = row["pid"]
        slug = f"hr-{pid.lower()}"
        print(f"[{index}/{expected}] {pid}", flush=True)
        if args.remaining and slug in existing_ids:
            failures.append({"pid": pid, "error": "already in first 100"})
            continue
        try:
            en_html = cached_html(row["hernoUrl"], f"{pid}-en.html")
            ko_html = cached_html(f"https://www.herno.com/ko-kr/{pid}.html", f"{pid}-ko.html")
            en = mobify_product(en_html, pid)
            ko = mobify_product(ko_html, pid)
            english_title = (en.get("name") or row["englishTitle"]).strip()
            name_ko = polish_ko((ko.get("name") or "").strip(), english_title)
            if not name_ko:
                name_ko = row["title"].replace("에르노 여성 ", "").strip()
            colour_en = (en.get("c_colorDescription") or "").strip() or "Colour"
            colour_ko = polish_ko(
                (ko.get("c_colorDescription") or row.get("colour") or "").strip(),
                english_title,
            )
            desc = polish_ko(html_to_text(ko.get("longDescription") or ""), english_title)
            material = polish_material(
                korean_material(ko.get("c_material") or ko.get("c_materialDescription") or ""),
                english_title,
            )
            live_sizes = orderable_sizes(en)
            store_sizes = [str(size) for size in row["sizes"]]
            live_set = set(live_sizes)
            sizes = [size for size in store_sizes if not live_set or size in live_set] or store_sizes or live_sizes
            if not sizes:
                raise RuntimeError("no in-stock sizes")
            urls = image_urls(en)[:10]
            images = download_images(slug, urls)
            selling = int(row["sellingPrice"])
            display = display_price(selling)
            stored = stored_price(display)
            compare = int(row["listPrice"])
            duty_included = float(row["gbpPrice"]) < 300
            duty_line = DUTY_INCLUDED if duty_included else DUTY_EXCLUDED
            name_ko = polish_ko(name_ko, english_title)
            if english_title.upper() == "SOFIA":
                name_ko = "소피아"
            if english_title.upper() == "CLEOFE":
                name_ko = "클레오페"
            name_ko_full = f"{name_ko} {colour_ko}".strip()
            body_parts = [desc] if desc else [name_ko_full]
            body_parts.append(f"색상: {colour_ko}")
            if material:
                body_parts.append("소재:\n" + material)
            body_parts.append("사이즈: " + ", ".join(sizes))
            body_parts.append(duty_line)
            features = [f"색상: {colour_ko}"]
            if material:
                features.append(material.replace("\n", " "))
            features.append("사이즈: " + ", ".join(sizes))
            hover = images[1] if len(images) > 1 else images[0]
            key = color_key(colour_en)
            variants = []
            for size in sizes:
                variants.append(
                    {
                        "id": f"{slug}-{size_slug(size)}",
                        "name": f"{english_title} — {size}",
                        "nameKo": f"{name_ko_full} — {size}",
                        "sku": f"{pid}-{size}",
                        "size": size,
                        "colorKey": key,
                        "colorName": colour_en,
                        "colorNameKo": colour_ko,
                        "gbpPrice": float(row["gbpPrice"]),
                        "price": stored,
                        "compareAtPrice": compare,
                        "image": images[0],
                        "images": images,
                        "hoverImage": hover,
                        "sourceUrl": row["hernoUrl"],
                        "inStock": True,
                    }
                )
            category, subcategory, tags = listing_place(row["hernoUrl"])
            catalog.append(
                {
                    "id": slug,
                    "name": english_title,
                    "nameKo": name_ko_full,
                    "brand": "에르노",
                    "price": stored,
                    "compareAtPrice": compare,
                    "category": category,
                    "subcategory": subcategory,
                    "tags": tags,
                    "descriptionKo": "\n".join(body_parts),
                    "featuresKo": features,
                    "image": images[0],
                    "images": images,
                    "hoverImage": hover,
                    "accent": "#1a1a1a",
                    "badge": "Sale",
                    "gbpPrice": float(row["gbpPrice"]),
                    "gbpListPrice": float(row["listGbp"]),
                    "sku": pid,
                    "productCode": pid,
                    "sourceUrl": row["hernoUrl"],
                    "inStock": True,
                    "registeredAt": registered_at,
                    "color": colour_en,
                    "colorNameKo": colour_ko,
                    "variants": variants,
                }
            )
        except Exception as exc:  # noqa: BLE001
            failures.append({"pid": pid, "error": str(exc)})
            print(f"  FAIL {pid}: {exc}", flush=True)

    if failures:
        fail_path = CACHE / "failures.json"
        fail_path.write_text(json.dumps(failures, ensure_ascii=False, indent=2))
        raise SystemExit(f"{len(failures)} products failed; see {fail_path}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    written = existing + catalog if args.remaining else catalog
    if args.remaining:
        before = json.dumps(existing, ensure_ascii=False, sort_keys=True)
        after_first = json.dumps(written[:100], ensure_ascii=False, sort_keys=True)
        if before != after_first:
            raise SystemExit("refusing to rewrite the first 100 catalogue rows")
    OUT_JSON.write_text(json.dumps(written, ensure_ascii=False, indent=2) + "\n")
    meta = {
        "count": len(catalog),
        "total": len(written),
        "registeredAt": registered_at,
        "ids": [item["id"] for item in catalog],
        "dutyIncluded": sum(1 for row in products_in if float(row["gbpPrice"]) < 300),
        "dutyExcluded": sum(1 for row in products_in if float(row["gbpPrice"]) >= 300),
    }
    meta_name = "remaining-meta.json" if args.remaining else "build-meta.json"
    (CACHE / meta_name).write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print(f"wrote {OUT_JSON} ({len(written)} products, added {len(catalog)}) at {registered_at}")


if __name__ == "__main__":
    main()
