"""Download the photo the Naver blog actually shows.

The post displays ``?type=w773``. The bare file URL is often a 75px
placeholder, and saving that, or recompressing the display JPEG, makes the
Briq detail photo softer than the blog.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from curl_cffi import requests
from PIL import Image

MIN_SIDE = 280


def candidate_urls(url: str) -> list[str]:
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


def save_blog_photo(data: bytes, dest: Path) -> None:
    """Keep a blog JPEG byte-for-byte. Other formats become a high-quality JPEG."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    image = Image.open(BytesIO(data))
    image.load()
    if max(image.size) < MIN_SIDE:
        raise RuntimeError("tiny")
    if image.format == "JPEG" and image.mode in ("RGB", "L"):
        dest.write_bytes(data)
        return
    image.convert("RGB").save(dest, format="JPEG", quality=95, optimize=True)
