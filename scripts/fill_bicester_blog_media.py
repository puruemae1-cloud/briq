#!/usr/bin/env python3
"""Put every europenewlove blog photo on the matching Bicester product.

Official-site stills at the bottom of a post are stored with fileSize 0.
A 4-photo cap used to drop those, and the detail page then showed the short
variant gallery. This keeps every se-image, in blog order, and adds the
size, material, and composition lines to the description.

A size chart (US MEN / UK+EURO / 사이즈 표) is never the thumbnail. It is
stored on sizeChartImages and shown at the bottom of the product page.

The detail body under the buy box reprints descriptionKo and every image in
product.images. Keep sourceUrl on the blog post so that section stays.

Size chips are sellable options only. A note under the size line (배송, 착용,
충전재, 사이즈 확인 안내) stays in the description and is not an option.

Card thumbnails are always 1600×2000 (4:5), the catalog frame. Gallery and
detail-body photos keep the blog file: same pixels, no second JPEG compress.
The product page must not stretch those photos past their own width.

  python3 scripts/fill_bicester_blog_media.py
  python3 scripts/fill_bicester_blog_media.py --sink-only
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

from curl_cffi import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "src/data/bo/bo-catalog.json"
PUBLIC = ROOT / "public/products/bo-pdp"
HTML = Path("/tmp/bo100")


def lines_of(raw: str) -> list[str]:
    body = raw[raw.find("se-main-container") :] if "se-main-container" in raw else raw
    parts = re.findall(
        r'class="se-text-paragraph[^"]*"[^>]*>\s*<span[^>]*>(.*?)</span>',
        body,
    )
    out = []
    for part in parts:
        text = html.unescape(re.sub("<[^>]+>", "", part)).strip()
        if text and text != "\u200b":
            out.append(text)
    return out


def image_urls(raw: str) -> list[str]:
    """Every content photo, using the URL the blog itself displays."""
    body = raw[raw.find("se-main-container") :] if "se-main-container" in raw else raw
    parts = re.split(r'<div class="se-component ', body)
    urls: list[str] = []
    for part in parts[1:]:
        kind = part.split('"', 1)[0]
        if "se-image" not in kind:
            continue
        lazy = re.search(
            r'data-lazy-src="(https://(?:post|blog)files\.pstatic\.net/[^"]+)"',
            part,
        )
        if lazy:
            url = lazy.group(1)
        else:
            match = re.search(r'https://(?:post|blog)files\.pstatic\.net/[^"\\?\s]+', part)
            if not match:
                continue
            url = match.group(0) + "?type=w773"
        if "w80_blur" in url:
            url = url.split("?")[0] + "?type=w773"
        if url not in urls:
            urls.append(url)
    return urls


def story(lines: list[str], duty_excluded: bool) -> tuple[str, list[str]]:
    feats: list[str] = []
    paras: list[str] = []
    for line in lines:
        if line.startswith(("✔", "✔️", "✓")):
            feat = re.sub(r"^[✔✔️✓]\s*", "", line).strip()
            if feat and feat not in feats:
                feats.append(feat)
            continue
        if line.startswith("http") or "스마트스토어" in line:
            continue
        if line.startswith("가격"):
            continue
        compact = re.sub(r"\s+", "", line)
        if re.fullmatch(r"[\d,]+원", compact):
            continue
        if "관부가세" in line or "배송비" in line:
            continue
        cleaned = line.rstrip("✨").strip()
        if len(cleaned) < 2 or cleaned in paras:
            continue
        paras.append(cleaned)
    duty = (
        "관부가세가 미포함된 제품입니다."
        if duty_excluded
        else "관부가세가 포함된 제품입니다."
    )
    return "\n".join([*paras, duty]), feats


def save_jpg(url: str, dest: Path) -> tuple[bool, str]:
    """Keep the blog file. Do not shrink it or recompress a JPEG."""
    candidates = [url]
    bare = url.split("?")[0]
    if "?type=w773" not in url:
        candidates.append(bare + "?type=w773")
    if bare not in candidates:
        candidates.append(bare)
    last = "download failed"
    for attempt in range(2):
        for candidate in candidates:
            try:
                response = requests.get(
                    candidate,
                    impersonate="chrome",
                    timeout=50,
                    headers={"Referer": "https://blog.naver.com/"},
                )
                response.raise_for_status()
                data = response.content
                image = Image.open(BytesIO(data))
                image.load()
                if max(image.size) < 280:
                    return False, "tiny"
                dest.parent.mkdir(parents=True, exist_ok=True)
                if image.format == "JPEG" and image.mode in ("RGB", "L"):
                    dest.write_bytes(data)
                else:
                    image.convert("RGB").save(
                        dest, format="JPEG", quality=95, optimize=True
                    )
                return True, "ok"
            except Exception as exc:
                last = f"{exc.__class__.__name__}"
        if attempt == 0:
            continue
    return False, last


def log_no(product: dict) -> str | None:
    match = re.search(r"(\d+)$", product.get("sourceUrl") or "")
    return match.group(1) if match else None


def main() -> None:
    catalog = json.loads(CAT.read_text())
    jobs: list[tuple[str, Path]] = []
    plan: dict[str, list[str]] = {}
    for product in catalog:
        number = log_no(product)
        if not number:
            print("skip no source", product["id"])
            continue
        html_path = HTML / f"{number}.html"
        if not html_path.exists():
            print("skip no html", product["id"], number)
            continue
        raw = html_path.read_text(errors="replace")
        urls = image_urls(raw)
        if not urls:
            print("skip no images", product["id"])
            continue
        folder = PUBLIC / product["id"]
        paths = []
        for index, url in enumerate(urls, 1):
            dest = folder / f"{index}.jpg"
            rel = f"/products/bo-pdp/{product['id']}/{index}.jpg"
            paths.append(rel)
            jobs.append((url, dest))
        lines = lines_of(raw)
        duty_excluded = "미포함" in (product.get("descriptionKo") or "") or "미포함" in "\n".join(lines)
        description, feats = story(lines, duty_excluded)
        plan[product["id"]] = paths
        product["images"] = paths
        product["image"] = paths[0]
        product["hoverImage"] = paths[1] if len(paths) > 1 else paths[0]
        if description:
            product["descriptionKo"] = description
        if feats:
            product["featuresKo"] = feats
        full = paths
        for variant in product.get("variants") or []:
            variant["images"] = full
            if variant.get("image") not in full:
                variant["image"] = full[0]
            hover = variant.get("hoverImage")
            variant["hoverImage"] = hover if hover in full else (full[1] if len(full) > 1 else full[0])

    print("downloads", len(jobs), "products", len(plan), flush=True)
    failed = 0
    tiny = 0

    def run(job: tuple[str, Path]) -> tuple[Path, bool, str]:
        url, dest = job
        ok, why = save_jpg(url, dest)
        return dest, ok, why

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(run, job) for job in jobs]
        done = 0
        for future in as_completed(futures):
            dest, ok, why = future.result()
            done += 1
            if not ok:
                if why == "tiny":
                    tiny += 1
                else:
                    failed += 1
                    print("FAIL", dest.name, dest.parent.name, why, flush=True)
            if done % 40 == 0:
                print(f"  {done}/{len(jobs)}", flush=True)

    # Drop catalog entries whose file did not land, and remove leftover numbers.
    for product in catalog:
        paths = plan.get(product["id"])
        if not paths:
            continue
        folder = PUBLIC / product["id"]
        kept = []
        for rel in paths:
            dest = folder / Path(rel).name
            if dest.is_file() and dest.stat().st_size > 8000:
                kept.append(rel)
        if not kept:
            print("empty gallery, left previous", product["id"])
            continue
        product["images"] = kept
        product["image"] = kept[0]
        product["hoverImage"] = kept[1] if len(kept) > 1 else kept[0]
        for variant in product.get("variants") or []:
            variant["images"] = kept
            if variant.get("image") not in kept:
                variant["image"] = kept[0]
            if variant.get("hoverImage") not in kept:
                variant["hoverImage"] = kept[1] if len(kept) > 1 else kept[0]
        for extra in folder.glob("*.jpg"):
            number = extra.stem
            if number.isdigit() and int(number) > len(kept):
                extra.unlink()

    sunk = sink_size_charts(catalog)
    print("size charts moved off the thumbnail", sunk)
    print("non-option sizes removed", drop_non_option_sizes(catalog))
    apply_card_thumbs(catalog)
    CAT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    sample = next(p for p in catalog if p["id"] == "bo-montblanc-13207507372")
    print("montblanc images", len(sample["images"]))
    print(sample["descriptionKo"])
    print("tiny", tiny, "failed", failed)
    Path("/tmp/bo-photo-fill-ids.txt").write_text("\n".join(plan) + "\n")
    print("DONE", len(plan))


_NOT_A_SIZE = (
    "모델",
    "데일리",
    "포인트",
    "완성",
    "활용",
    "배송",
    "주문",
    "확인",
    "정확",
    "가지고",
    "착용",
    "충전재",
    "다운",
    "페더",
    "가슴둘레",
    "소요",
    "입니다",
    "하세요",
    "해주세요",
)


# A chip has to look like a size. A sentence under the size heading does not.
_SIZE_SHAPE = re.compile(
    r"^(?:"
    r"ONE\s*SIZE|FREE|프리(?:사이즈)?"
    r"|(?:여성|남성|남녀공용)?\s*(?:IT|UK|EU|US|JP)\s*\d"
    r"|(?:XXS|XS|S|M|L|XL|XXL|[2-5]XL|[34]XS)\b"
    r"|스몰|미듐|미디엄|라지|엑스"
    r"|가로|세로|폭|높이"
    r"|\d"
    r")",
    re.I,
)


def is_sellable_size(text: str) -> bool:
    """True when a blog line is a size the customer can buy."""
    size = (text or "").strip().strip(",").strip()
    if not size or not _SIZE_SHAPE.match(size):
        return False
    if any(mark in size for mark in (":)", ":-)", "^_^", "http")):
        return False
    if any(word in size for word in _NOT_A_SIZE):
        return False
    return True


def drop_non_option_sizes(catalog: list) -> int:
    """Remove sentence chips, and the same size listed twice on one color."""
    removed = 0
    for product in catalog:
        variants = product.get("variants") or []
        kept = []
        seen: set[tuple[str, str]] = set()
        gone: list[str] = []
        for variant in variants:
            size = variant.get("size") or ""
            if not is_sellable_size(size):
                gone.append(size)
                continue
            key = (variant.get("colorKey") or "", size)
            if key in seen:
                gone.append(size)
                continue
            seen.add(key)
            kept.append(variant)
        if not kept or len(kept) == len(variants):
            if gone and not kept:
                print("sizes left untouched", product["id"], gone, flush=True)
            continue
        product["variants"] = kept
        removed += len(gone)
        print("sizes", product["id"], "drop", gone, flush=True)
    return removed


CARD_W, CARD_H = 1600, 2000


def write_card_thumb(src: Path, dest: Path) -> None:
    """Center-crop onto the shared 4:5 card size."""
    with Image.open(src) as image:
        image = image.convert("RGB")
        scale = max(CARD_W / image.width, CARD_H / image.height)
        resized = image.resize(
            (max(CARD_W, round(image.width * scale)), max(CARD_H, round(image.height * scale))),
            Image.Resampling.LANCZOS,
        )
        left = (resized.width - CARD_W) // 2
        top = (resized.height - CARD_H) // 2
        cropped = resized.crop((left, top, left + CARD_W, top + CARD_H))
        dest.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(dest, format="JPEG", quality=86, optimize=True, progressive=True)


def apply_card_thumbs(catalog: list) -> int:
    """Point card image fields at a 4:5 thumb. Leave gallery arrays alone."""
    written = 0
    for product in catalog:
        folder = PUBLIC / product["id"]
        mapping: dict[str, str] = {}

        def ensure(rel: str) -> str:
            nonlocal written
            if not rel or "/bo-pdp/" not in rel:
                return rel
            name = Path(rel).name
            if name.startswith("thumb-"):
                return rel
            if rel in mapping:
                return mapping[rel]
            src = folder / name
            if not src.is_file():
                return rel
            dest_rel = f"/products/bo-pdp/{product['id']}/thumb-{Path(name).stem}.jpg"
            dest = folder / Path(dest_rel).name
            if not dest.is_file() or dest.stat().st_mtime < src.stat().st_mtime:
                write_card_thumb(src, dest)
                written += 1
            mapping[rel] = dest_rel
            return dest_rel

        if product.get("image"):
            product["image"] = ensure(product["image"])
        if product.get("hoverImage"):
            product["hoverImage"] = ensure(product["hoverImage"])
        for variant in product.get("variants") or []:
            if variant.get("image"):
                variant["image"] = ensure(variant["image"])
            if variant.get("hoverImage"):
                variant["hoverImage"] = ensure(variant["hoverImage"])
    print("card thumbs", written, flush=True)
    return written


def is_size_chart_text(text: str) -> bool:
    """True only for a size guide, not a care label or a shop sign."""
    upper = text.upper()
    if "US MEN" in upper or "US WOMEN" in upper:
        return True
    if "SIZE CHART" in upper or "SIZE GUIDE" in upper:
        return True
    if "EURO" in upper and re.search(r"\bUK\b", upper):
        return True
    if "사이즈" in text and ("차트" in text or "사이즈표" in text or "사이즈 표" in text):
        return True
    return False


def size_chart_files() -> set[Path]:
    script = ROOT / "scripts/ocr_gallery.swift"
    proc = subprocess.run(
        ["swift", str(script), str(PUBLIC)],
        capture_output=True,
        text=True,
        check=False,
    )
    found: set[Path] = set()
    for line in proc.stdout.splitlines():
        path, _, text = line.partition("\t")
        if path and is_size_chart_text(text):
            found.add(Path(path).resolve())
    if proc.returncode != 0 and not found:
        print("ocr failed", proc.returncode, proc.stderr[-400:], flush=True)
    return found


def sink_size_charts(catalog: list) -> int:
    """Move size-chart stills off image / images and onto sizeChartImages."""
    charts = size_chart_files()
    print("size chart files", len(charts), flush=True)
    moved = 0
    for product in catalog:
        folder = PUBLIC / product["id"]

        def chart_path(rel: str) -> bool:
            return (folder / Path(rel).name).resolve() in charts

        images = [p for p in (product.get("images") or []) if p]
        already = [p for p in (product.get("sizeChartImages") or []) if p]
        tail = [p for p in images if chart_path(p)]
        kept_tail: list[str] = []
        seen: set[str] = set()
        for rel in tail + already:
            if rel in seen:
                continue
            if chart_path(rel):
                seen.add(rel)
                kept_tail.append(rel)
        head = [p for p in images if p not in seen]
        if not head or not kept_tail:
            continue
        product["images"] = head
        product["image"] = head[0]
        product["hoverImage"] = head[1] if len(head) > 1 else head[0]
        product["sizeChartImages"] = kept_tail
        for variant in product.get("variants") or []:
            variant["images"] = head
            if not variant.get("image") or chart_path(variant.get("image") or ""):
                variant["image"] = head[0]
            hover = variant.get("hoverImage") or ""
            variant["hoverImage"] = head[1] if (not hover or chart_path(hover)) and len(head) > 1 else (
                head[0] if not hover or chart_path(hover) else hover
            )
        moved += 1
        print("chart to bottom", product["id"], "->", Path(head[0]).name, flush=True)
    return moved


if __name__ == "__main__":
    if "--thumbs" in sys.argv:
        catalog = json.loads(CAT.read_text())
        apply_card_thumbs(catalog)
        CAT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
        print("DONE thumbs")
    elif "--sizes-only" in sys.argv:
        catalog = json.loads(CAT.read_text())
        removed = drop_non_option_sizes(catalog)
        CAT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
        print("DONE removed", removed)
    elif "--sink-only" in sys.argv:
        catalog = json.loads(CAT.read_text())
        sunk = sink_size_charts(catalog)
        CAT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
        print("DONE sunk", sunk)
    else:
        main()
