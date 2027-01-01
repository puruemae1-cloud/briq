#!/usr/bin/env python3
"""Fail when a Bicester photo lock is missing from the catalogue.

  python3 scripts/check_blog_photo_overrides.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from blog_photo_overrides import filter_blog_photo_urls, load_overrides

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "src/data/bo/bo-catalog.json"


def photo_fields(item: dict) -> tuple[str | None, str | None, list[str]]:
    return item.get("image"), item.get("hoverImage"), list(item.get("images") or [])


def main() -> None:
    overrides = load_overrides()
    catalog = {product["id"]: product for product in json.loads(CAT.read_text())}
    problems = 0

    sample = filter_blog_photo_urls(
        "bo-polo-ralph-lauren-13978566204",
        [
            "https://example.test/MDAxNzk4MzE3NjkxOTI2.hood.jpg",
            "https://example.test/keep-a.jpg",
            "https://example.test/keep-b.jpg",
        ],
    )
    if sample != [
        "https://example.test/keep-a.jpg",
        "https://example.test/keep-b.jpg",
    ]:
        print("FAIL filter did not drop the locked hood photo")
        problems += 1

    if not overrides:
        print("FAIL no blog photo overrides")
        problems += 1

    for product_id, lock in overrides.items():
        product = catalog.get(product_id)
        if not product:
            print("MISSING product", product_id)
            problems += 1
            continue
        expected_images = list(lock.get("images") or [])
        expected_image = lock.get("image")
        expected_hover = lock.get("hoverImage") or expected_image
        excluded = set(lock.get("excludeFiles") or [])
        rows = [("product", product), *[
            (variant.get("id") or "variant", variant)
            for variant in product.get("variants") or []
        ]]
        for label, item in rows:
            image, hover, images = photo_fields(item)
            if image != expected_image or hover != expected_hover or images != expected_images:
                print("LOCK", product_id, label)
                print("  image", image)
                print("  hover", hover)
                print("  images", images)
                problems += 1
            names = {Path(path).name for path in [image, hover, *images] if path}
            bad = sorted(names & excluded)
            if bad:
                print("EXCLUDED", product_id, label, ",".join(bad))
                problems += 1
        if expected_images and len(expected_images) < 1:
            print("EMPTY", product_id)
            problems += 1

    print("overrides", len(overrides), "problems", problems)
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
