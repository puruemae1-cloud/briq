#!/usr/bin/env python3
"""Replace Bicester detail photos with the same files the blog shows.

The blog serves each photo at its own display size (often ?type=w773).
Saving a recompressed copy, or stretching that file past its pixel width
on the product page, makes the detail photos look soft. Card thumbnails
stay on the 4:5 thumb files and are not rewritten here.

  python3 scripts/refresh_bicester_blog_photos.py
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

from curl_cffi import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "src/data/bo/bo-catalog.json"
PUBLIC = ROOT / "public/products/bo-pdp"


def log_no(product: dict) -> str | None:
    match = re.search(r"(\d+)$", product.get("sourceUrl") or "")
    return match.group(1) if match else None


def blog_photo_urls(raw: str) -> list[str]:
    """Photos in blog order, using the URL the post actually displays."""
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
            match = re.search(
                r'https://(?:post|blog)files\.pstatic\.net/[^"\\?\s]+',
                part,
            )
            if not match:
                continue
            url = match.group(0) + "?type=w773"
        if "w80_blur" in url:
            url = url.split("?")[0] + "?type=w773"
        if url not in urls:
            urls.append(url)
    return urls


def fetch_post(log: str) -> str:
    url = f"https://blog.naver.com/PostView.naver?blogId=europenewlove&logNo={log}"
    response = requests.get(
        url,
        impersonate="chrome",
        timeout=40,
        headers={"Referer": "https://blog.naver.com/"},
    )
    response.raise_for_status()
    return response.text


def download(url: str) -> bytes:
    last = None
    candidates = [url]
    bare = url.split("?")[0]
    if bare + "?type=w773" not in candidates:
        candidates.append(bare + "?type=w773")
    # Some blogfiles originals 404 on ?type=w773 and only open as the bare file.
    if bare not in candidates:
        candidates.append(bare)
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
            if max(image.size) < 80:
                raise RuntimeError("tiny")
            return data
        except Exception as exc:
            last = exc
    raise RuntimeError(str(last))


def save_blog_bytes(data: bytes, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    image = Image.open(BytesIO(data))
    if image.format == "JPEG" and image.mode in ("RGB", "L"):
        dest.write_bytes(data)
        return
    image.convert("RGB").save(dest, format="JPEG", quality=95, optimize=True)


def main() -> None:
    catalog = json.loads(CAT.read_text())
    jobs: list[tuple[str, Path]] = []
    missing_html = 0
    for product in catalog:
        number = log_no(product)
        if not number:
            print("skip no source", product["id"])
            continue
        try:
            raw = fetch_post(number)
        except Exception as exc:
            missing_html += 1
            print("FAIL post", product["id"], exc.__class__.__name__, flush=True)
            continue
        urls = blog_photo_urls(raw)
        folder = PUBLIC / product["id"]
        # Keep catalog order. Blog order matches the numbered gallery files.
        names = []
        for rel in [*(product.get("images") or []), *(product.get("sizeChartImages") or [])]:
            name = Path(rel).name
            if name.startswith("thumb-"):
                continue
            if name not in names:
                names.append(name)
        if len(urls) < len(names):
            print("fewer blog photos", product["id"], len(urls), len(names), flush=True)
        for index, name in enumerate(names):
            if index >= len(urls):
                break
            jobs.append((urls[index], folder / name))

    print("downloads", len(jobs), "post-fail", missing_html, flush=True)
    failed = 0
    wrote = 0

    def run(job: tuple[str, Path]) -> tuple[Path, bool, str]:
        url, dest = job
        try:
            data = download(url)
            save_blog_bytes(data, dest)
            return dest, True, "ok"
        except Exception as exc:
            return dest, False, exc.__class__.__name__

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(run, job) for job in jobs]
        done = 0
        for future in as_completed(futures):
            dest, ok, why = future.result()
            done += 1
            if ok:
                wrote += 1
            else:
                failed += 1
                print("FAIL", dest.parent.name, dest.name, why, flush=True)
            if done % 40 == 0:
                print(f"  {done}/{len(jobs)}", flush=True)
    print("wrote", wrote, "failed", failed)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
