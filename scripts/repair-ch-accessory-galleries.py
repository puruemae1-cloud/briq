#!/usr/bin/env python3
"""Repair Chanel accessory galleries from verified official image filenames.

Uses the official PDP gallery when it was fetched, keeps existing CDN files
whose bytes match an official frame, and appends verified Chanel CDN URLs for
missing frames. Duplicate gallery bytes are dropped. Does not download images
into the git repo.

  python3 scripts/repair-ch-accessory-galleries.py --audit /tmp/ch-accessory-gallery-audit.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from curl_cffi import requests

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "src/data/ch/ch-catalog.json"
MANIFEST = ROOT / "src/data/ch/ch-accessory-gallery-manifest.json"
MEDIA_REV = "86e3ea9b7494"


def official_url(filename: str) -> str:
    return (
        "https://www.chanel.com/images/t_one/q_auto:good,f_auto,fl_lossy,dpr_1.1/"
        f"w_1240/{filename}"
    )


def fetch_bytes(session: requests.Session, url: str) -> bytes | None:
    try:
        r = session.get(url, impersonate="chrome124", timeout=40)
    except Exception:
        return None
    if r.status_code != 200 or len(r.content) < 800:
        return None
    return r.content


def cdn_bytes(session: requests.Session, path: str) -> bytes | None:
    if path.startswith("http"):
        return fetch_bytes(session, path)
    url = (
        "https://raw.githubusercontent.com/puruemae1-cloud/briq/"
        f"{MEDIA_REV}/public{path.split('?')[0]}"
    )
    return fetch_bytes(session, url)


def apply_gallery(product: dict, gallery: list[str]) -> None:
    if not gallery:
        return
    product["image"] = gallery[0]
    product["images"] = gallery
    if len(gallery) > 1:
        product["hoverImage"] = gallery[1]
    for variant in product.get("variants") or []:
        variant["image"] = gallery[0]
        variant["images"] = gallery
        if len(gallery) > 1:
            variant["hoverImage"] = gallery[1]
    for i, section in enumerate(product.get("storySections") or []):
        section["image"] = gallery[i % len(gallery)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", required=True)
    args = ap.parse_args()
    audit = {row["id"]: row for row in json.loads(Path(args.audit).read_text())}
    products = json.loads(CATALOG.read_text())
    session = requests.Session()
    manifest: dict[str, dict] = {}
    fixed = 0
    checked = 0

    for product in products:
        if product.get("category") != "accessories":
            continue
        checked += 1
        row = audit.get(product["id"]) or {}
        current = [p for p in (product.get("images") or []) if p]
        hashes: list[tuple[str, str]] = []
        seen: set[str] = set()
        for path in current:
            data = cdn_bytes(session, path)
            digest = hashlib.sha1(data).hexdigest() if data else f"missing:{path}"
            if digest in seen:
                continue
            seen.add(digest)
            hashes.append((path, digest))

        official_files = list(row.get("officialFiles") or []) if row.get("fetch") == "ok" else []
        gallery = [path for path, _ in hashes]
        if official_files:
            # Local CDN files are often recompressed, so byte hashes do not
            # match the official asset. Use the verified official gallery.
            rebuilt: list[str] = []
            seen_official: set[str] = set()
            for filename in official_files:
                data = fetch_bytes(session, official_url(filename))
                if not data:
                    continue
                digest = hashlib.sha1(data).hexdigest()
                if digest in seen_official:
                    continue
                seen_official.add(digest)
                rebuilt.append(official_url(filename))
            if rebuilt:
                gallery = rebuilt
            manifest[product["id"]] = {
                "sku": product.get("sku"),
                "officialUrl": row.get("officialUrl"),
                "officialFiles": official_files,
                "minDistinct": len(rebuilt) or len(gallery),
            }

        if gallery != current:
            apply_gallery(product, gallery)
            fixed += 1
            print(f"fixed {product['id']} {len(current)} -> {len(gallery)}", flush=True)

    CATALOG.write_text(json.dumps(products, ensure_ascii=False, indent=2) + "\n")
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(f"checked {checked} accessories, fixed {fixed}, manifest {len(manifest)}")


if __name__ == "__main__":
    main()
