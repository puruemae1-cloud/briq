#!/usr/bin/env python3
"""YouTube Shorts title and description helpers.

YouTube descriptions keep a clickable Briq product link. Instagram captions
must not include https:// URLs.
"""
from __future__ import annotations

import argparse
import json

SITE = "https://www.briq.kr"


def product_url(product_id: str) -> str:
    pid = product_id.strip().strip("/")
    if not pid:
        raise ValueError("product id is required")
    return f"{SITE}/product/{pid}"


def youtube_shorts_title(brand: str, name_ko: str) -> str:
    brand = (brand or "").strip()
    name_ko = (name_ko or "").strip()
    if brand and name_ko:
        title = f"{brand} | {name_ko} #Shorts"
    else:
        title = f"{name_ko or brand} #Shorts"
    return title[:100]


def youtube_shorts_description(
    *,
    product_id: str,
    name_ko: str = "",
    name_en: str = "",
    extra: str = "",
) -> str:
    url = product_url(product_id)
    lines = []
    if name_ko:
        lines.append(name_ko)
    if name_en and name_en != name_ko:
        lines.append(name_en)
    lines.append("")
    lines.append(f"브릭에서 보기: {url}")
    lines.append(url)
    if extra.strip():
        lines.append("")
        lines.append(extra.strip())
    text = "\n".join(lines).strip() + "\n"
    if url not in text:
        raise RuntimeError("YouTube description lost the Briq product link")
    if "https://" not in text:
        raise RuntimeError("YouTube description must keep the https product link")
    return text


def instagram_caption_ok(caption: str) -> bool:
    lowered = caption.lower()
    return "https://" not in lowered and "http://" not in lowered


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product-id", required=True)
    parser.add_argument("--brand", default="")
    parser.add_argument("--name-ko", default="")
    parser.add_argument("--name-en", default="")
    parser.add_argument("--extra", default="")
    args = parser.parse_args()
    payload = {
        "title": youtube_shorts_title(args.brand, args.name_ko or args.name_en),
        "description": youtube_shorts_description(
            product_id=args.product_id,
            name_ko=args.name_ko,
            name_en=args.name_en,
            extra=args.extra,
        ),
        "productUrl": product_url(args.product_id),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
