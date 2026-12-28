"""Download the photo the Naver blog actually shows.

The post displays ``?type=w773``. The bare file URL is often a 75px
placeholder, and saving that, or recompressing the display JPEG, makes the
Briq detail photo softer than the blog. A few posts also show a non-Naver
file (for example barbour.com); keep that displayed URL as-is.
"""
from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

from curl_cffi import requests
from PIL import Image

MIN_SIDE = 280

# Blog photos that must stay off Briq product pages.
EXCLUDED_BLOG_PHOTOS = (
    # Polo Ralph Lauren 13978566204: styling shot shows a hood the jacket does not have.
    "MDAxNzk4MzE3NjkxOTI2.",
)


def displayed_photo_url(part: str) -> str | None:
    """URL the post displays for one se-image component."""
    url = _displayed_photo_url(part)
    if url and any(key in url for key in EXCLUDED_BLOG_PHOTOS):
        return None
    return url


def _displayed_photo_url(part: str) -> str | None:
    lazy = re.search(r'data-lazy-src="(https://[^"]+)"', part)
    if lazy:
        url = lazy.group(1)
    else:
        match = re.search(
            r'(?:data-src|src)="(https://[^"]+)"',
            part,
        )
        if not match:
            match = re.search(
                r'https://(?:post|blog)files\.pstatic\.net/[^"\\?\s]+',
                part,
            )
            if not match:
                return None
            url = match.group(0) + "?type=w773"
        else:
            url = match.group(1)
    if "pstatic.net" in url and ("w80_blur" in url or "?type=" not in url):
        url = url.split("?")[0] + "?type=w773"
    return url


def candidate_urls(url: str) -> list[str]:
    if "pstatic.net" not in url:
        return [url]
    bare = url.split("?")[0]
    ordered = [url]
    display = bare + "?type=w773"
    if display not in ordered:
        ordered.append(display)
    # Some blogfiles hosts 404 on ?type=w773 and only open as the bare file.
    # Keep it last, and reject it when it is the tiny placeholder.
    if bare not in ordered:
        ordered.append(bare)
    return ordered


def download_blog_photo(url: str) -> bytes:
    last = "download failed"
    for _attempt in range(2):
        for candidate in candidate_urls(url):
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
                if max(image.size) < MIN_SIDE:
                    last = "tiny"
                    continue
                return data
            except Exception as exc:
                last = exc.__class__.__name__
    raise RuntimeError(last)


def blog_photo_suffix(data: bytes) -> str:
    """File suffix for the bytes the blog actually displays."""
    image = Image.open(BytesIO(data))
    image.load()
    if image.format == "PNG":
        return ".png"
    if image.format == "WEBP":
        return ".webp"
    if image.format == "AVIF":
        return ".avif"
    return ".jpg"


def save_blog_photo(data: bytes, dest: Path) -> None:
    """Keep a blog JPEG or PNG byte-for-byte. Other formats become a high-quality JPEG."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    image = Image.open(BytesIO(data))
    image.load()
    if max(image.size) < MIN_SIDE:
        raise RuntimeError("tiny")
    if image.format == "JPEG" and image.mode in ("RGB", "L"):
        dest.write_bytes(data)
        return
    if image.format == "PNG":
        dest.write_bytes(data)
        return
    if image.format in {"WEBP", "AVIF"}:
        dest.write_bytes(data)
        return
    image.convert("RGB").save(dest, format="JPEG", quality=95, optimize=True)
