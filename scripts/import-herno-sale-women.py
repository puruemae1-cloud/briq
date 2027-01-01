#!/usr/bin/env python3
"""Build the Herno women sale catalogue from the London Newlove upload report.

Reads the store JSON, fetches official Herno GB/KR PDPs, downloads gallery
photos, and writes src/data/hr/hr-catalog.json.

  python3 scripts/import-herno-sale-women.py
"""
from __future__ import annotations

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


def polish_ko(text: str, english_title: str) -> str:
    out = text or ""
    if re.search(r"lynx", english_title or "", re.I) or "링스" in out or "린스" in out or "란스" in out:
        out = out.replace("린스 이펙트", "링스 이펙트")
        out = out.replace("란스 모피", "링스 모피")
        out = out.replace("린스 모피", "링스 모피")
    out = out.replace("트리밍 2", "장식 2").replace("트리밍", "장식")
    return out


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
    report = json.loads(STORE_JSON.read_text())
    products_in = report["products"]
    if len(products_in) != 100:
        raise SystemExit(f"expected 100 products, got {len(products_in)}")

    registered_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    catalog = []
    failures = []

    for index, row in enumerate(products_in, start=1):
        pid = row["pid"]
        slug = f"hr-{pid.lower()}"
        print(f"[{index}/100] {pid}", flush=True)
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
            material = polish_ko(
                korean_material(ko.get("c_material") or ko.get("c_materialDescription") or ""),
                english_title,
            )
            live_sizes = orderable_sizes(en)
            store_sizes = [str(size) for size in row["sizes"]]
            sizes = [size for size in live_sizes if size in store_sizes] or live_sizes or store_sizes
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
                size_slug = re.sub(r"[^a-z0-9]+", "-", size.lower()).strip("-")
                variants.append(
                    {
                        "id": f"{slug}-{size_slug}",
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
            catalog.append(
                {
                    "id": slug,
                    "name": english_title,
                    "nameKo": name_ko_full,
                    "brand": "에르노",
                    "price": stored,
                    "compareAtPrice": compare,
                    "category": "luxury",
                    "subcategory": "hr-women",
                    "tags": ["herno", "hr-women", "women", "sale"],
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
    OUT_JSON.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    meta = {
        "count": len(catalog),
        "registeredAt": registered_at,
        "ids": [item["id"] for item in catalog],
        "dutyIncluded": sum(1 for row in products_in if float(row["gbpPrice"]) < 300),
        "dutyExcluded": sum(1 for row in products_in if float(row["gbpPrice"]) >= 300),
    }
    (CACHE / "build-meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print(f"wrote {OUT_JSON} ({len(catalog)} products) at {registered_at}")


if __name__ == "__main__":
    main()
