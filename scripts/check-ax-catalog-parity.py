#!/usr/bin/env python3
"""Fail when Arc'teryx bags listings and PDP catalogues disagree.

Bags PLPs load ax-bags-catalog.json. Product pages load the TS catalogues.
A bags id missing from those TS catalogues renders as 상품을 찾을 수 없습니다.

  python3 scripts/check-ax-catalog-parity.py --fail
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "data" / "ax"

PDP_TS = [
    DATA / "ax-catalog.ts",
    DATA / "ax-apparel-catalog.ts",
    DATA / "ax-outlet-catalog.ts",
    DATA / "ax-gear-catalog.ts",
]
# Bags listings are extracted from gear JSON, so that snapshot must match the
# gear TS catalogue product pages load. Other AX JSON files are not on the
# bags PLP path.
JSON_FROM_TS = {
    DATA / "ax-gear-catalog.ts": DATA / "ax-gear-catalog.json",
}


def ts_product_ids(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return set(re.findall(r'\n    id: "([^"]+)"', text))


def json_product_ids(path: Path) -> set[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(p.get("id")) for p in data if p.get("id")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fail", action="store_true")
    args = ap.parse_args()

    problems: list[str] = []
    pdp_ids: set[str] = set()
    for path in PDP_TS:
        pdp_ids |= ts_product_ids(path)

    for ts_path, json_path in JSON_FROM_TS.items():
        ts_ids = ts_product_ids(ts_path)
        json_ids = json_product_ids(json_path)
        missing_json = sorted(ts_ids - json_ids)
        extra_json = sorted(json_ids - ts_ids)
        if missing_json or extra_json:
            problems.append(
                f"{json_path.name} drifted from {ts_path.name}: "
                f"missing {missing_json[:8]} extra {extra_json[:8]}"
            )

    bags = json.loads((DATA / "ax-bags-catalog.json").read_text(encoding="utf-8"))
    missing_pdp = sorted(
        str(p.get("id")) for p in bags if p.get("id") and p.get("id") not in pdp_ids
    )
    if missing_pdp:
        problems.append(
            "bags listings link to product pages that cannot open: "
            + ", ".join(missing_pdp)
        )

    if problems:
        print("Arc'teryx catalogue parity failed:")
        for row in problems:
            print(f"  - {row}")
        return 1 if args.fail else 0

    print(
        f"Arc'teryx catalogue parity ok: {len(pdp_ids)} PDP ids, "
        f"{len(bags)} bags listings"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
