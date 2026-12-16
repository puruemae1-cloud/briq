#!/usr/bin/env python3
"""Put every europenewlove blog photo on the matching Bicester product.

Official-site stills at the bottom of a post are stored with fileSize 0.
A 4-photo cap used to drop those, and the detail page then showed the short
variant gallery. This keeps every se-image, in blog order, and adds the
size, material, and composition lines to the description.

  python3 scripts/fill_bicester_blog_media.py
"""
from __future__ import annotations

import html
import json
import re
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
    """Every content photo, including fileSize 0 official-site stills."""
    body = raw[raw.find("se-main-container") :] if "se-main-container" in raw else raw
    parts = re.split(r'<div class="se-component ', body)
    urls: list[str] = []
    for part in parts[1:]:
        kind = part.split('"', 1)[0]
        if "se-image" not in kind:
            continue
        match = re.search(r'https://(?:post|blog)files\.pstatic\.net/[^"\\?]+', part)
        if not match:
            continue
        url = match.group(0)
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
        "블로그 기준 관부가세 미포함 가격입니다."
        if duty_excluded
        else "배송비 및 관부가세 모두 포함 상품입니다."
    )
    return "\n".join([*paras, duty]), feats


def save_jpg(url: str, dest: Path) -> tuple[bool, str]:
    big = url.split("?")[0] + "?type=w2000"
    last = "download failed"
    for attempt in range(2):
        try:
            response = requests.get(
                big,
                impersonate="chrome",
                timeout=50,
                headers={"Referer": "https://blog.naver.com/"},
            )
            response.raise_for_status()
            image = Image.open(BytesIO(response.content)).convert("RGB")
            if max(image.size) < 280:
                return False, "tiny"
            dest.parent.mkdir(parents=True, exist_ok=True)
            image.save(dest, format="JPEG", quality=82, optimize=True, progressive=True)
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

    CAT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    sample = next(p for p in catalog if p["id"] == "bo-montblanc-13207507372")
    print("montblanc images", len(sample["images"]))
    print(sample["descriptionKo"])
    print("tiny", tiny, "failed", failed)
    Path("/tmp/bo-photo-fill-ids.txt").write_text("\n".join(plan) + "\n")
    print("DONE", len(plan))


if __name__ == "__main__":
    main()
