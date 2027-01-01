#!/usr/bin/env python3
"""Fail when a verified Chanel accessory gallery is shorter than the official one.

The manifest is written by repair-ch-accessory-galleries.py from matched
official PDP galleries. Unverified SKUs are listed but do not fail the check.

  python3 scripts/check-ch-accessory-galleries.py --fail
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "src/data/ch/ch-catalog.json"
MANIFEST = ROOT / "src/data/ch/ch-accessory-gallery-manifest.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fail", action="store_true")
    args = ap.parse_args()
    products = {
        p["id"]: p
        for p in json.loads(CATALOG.read_text())
        if p.get("category") == "accessories"
    }
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    problems: list[str] = []
    for pid, row in manifest.items():
        product = products.get(pid)
        if not product:
            problems.append(f"{pid}: missing from catalogue")
            continue
        images = product.get("images") or []
        if len(images) != len(set(images)):
            problems.append(f"{pid}: duplicate gallery paths")
        need = int(row.get("minDistinct") or 0)
        if need and len(images) < need:
            problems.append(
                f"{pid}: gallery has {len(images)} frames, official has {need}"
            )
    # ch-101249 is the reported case and must stay verified.
    if "ch-101249" not in manifest:
        problems.append("ch-101249: official gallery was not verified")
    if problems:
        print("Chanel accessory gallery check failed:")
        for row in problems[:40]:
            print(f"  - {row}")
        if len(problems) > 40:
            print(f"  … {len(problems) - 40} more")
        return 1 if args.fail else 0
    print(
        f"Chanel accessory gallery check ok: {len(products)} accessories, "
        f"{len(manifest)} official galleries verified"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
