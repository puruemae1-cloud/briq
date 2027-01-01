"""Manual photo locks for Bicester blog products.

Blog refreshes copy every photo the post shows. A lock keeps a wrong photo
(for example a hood the jacket does not have) off the product after the next
fill, refresh, or import.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ROOT / "src/data/bo/blog-photo-overrides.json"


def load_overrides() -> dict[str, dict]:
    if not OVERRIDES.is_file():
        return {}
    data = json.loads(OVERRIDES.read_text())
    if not isinstance(data, dict):
        raise ValueError("blog-photo-overrides.json must be an object")
    return data


def override_for(product_id: str | None) -> dict | None:
    if not product_id:
        return None
    lock = load_overrides().get(product_id)
    return lock if isinstance(lock, dict) else None


def filter_blog_photo_urls(product_id: str | None, urls: list[str]) -> list[str]:
    """Drop blog photos listed on the product lock, keeping the rest in order."""
    lock = override_for(product_id)
    if not lock:
        return urls
    needles = [str(item) for item in (lock.get("excludeBlogUrlContains") or []) if item]
    if not needles:
        return urls
    kept: list[str] = []
    for url in urls:
        if any(needle in url for needle in needles):
            continue
        kept.append(url)
    return kept


def locked_gallery_names(product_id: str | None) -> list[str] | None:
    lock = override_for(product_id)
    if not lock or not lock.get("images"):
        return None
    return [Path(rel).name for rel in lock["images"]]


def apply_blog_photo_override(product: dict) -> bool:
    """Rewrite card and gallery fields from the lock. Returns True when applied."""
    lock = override_for(product.get("id"))
    if not lock or not lock.get("images") or not lock.get("image"):
        return False
    images = list(lock["images"])
    image = lock["image"]
    hover = lock.get("hoverImage") or image
    product["images"] = images
    product["image"] = image
    product["hoverImage"] = hover
    for variant in product.get("variants") or []:
        variant["images"] = list(images)
        variant["image"] = image
        variant["hoverImage"] = hover
    return True


def apply_blog_photo_overrides(catalog: list) -> int:
    changed = 0
    for product in catalog:
        if apply_blog_photo_override(product):
            changed += 1
    return changed
