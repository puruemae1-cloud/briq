#!/usr/bin/env python3
"""Keep oversized scrape dumps out of GitHub's 100 MB file limit.

Paul Smith `ps-catalog-raw.json` is ~98 MB uncompressed and already crossed
100 MB once (GH001). The shop never reads these raw files — only the built
`*-catalog.json`. Weekly jobs still need the previous raw dump to merge PDPs,
so the committed form is gzip (~12 MB for Paul Smith).

  python3 scripts/catalog_raw_pack.py unpack src/data/ps/ps-catalog-raw.json
  python3 scripts/catalog_raw_pack.py pack   src/data/ps/ps-catalog-raw.json
  python3 scripts/catalog_raw_pack.py pack-large   # every raw JSON ≥ 40 MB
"""
from __future__ import annotations

import argparse
import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LARGE_BYTES = 40 * 1024 * 1024


def gz_path(raw: Path) -> Path:
    return raw.with_suffix(raw.suffix + ".gz")


def unpack(raw: Path) -> bool:
    packed = gz_path(raw)
    if raw.is_file():
        return False
    if not packed.is_file():
        return False
    raw.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(packed, "rb") as src, raw.open("wb") as dest:
        dest.write(src.read())
    print(f"unpacked {packed.relative_to(ROOT)} → {raw.relative_to(ROOT)}", flush=True)
    return True


def pack(raw: Path) -> bool:
    if not raw.is_file():
        return False
    packed = gz_path(raw)
    packed.parent.mkdir(parents=True, exist_ok=True)
    with raw.open("rb") as src, gzip.open(packed, "wb", compresslevel=9) as dest:
        dest.write(src.read())
    print(
        f"packed {raw.relative_to(ROOT)} ({raw.stat().st_size} bytes) → "
        f"{packed.relative_to(ROOT)} ({packed.stat().st_size} bytes)",
        flush=True,
    )
    return True


def pack_large() -> int:
    n = 0
    for raw in sorted((ROOT / "src" / "data").rglob("*catalog-raw*.json")):
        if raw.stat().st_size >= LARGE_BYTES:
            if pack(raw):
                n += 1
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("pack", "unpack", "pack-large"))
    ap.add_argument("paths", nargs="*", type=Path)
    args = ap.parse_args()
    if args.action == "pack-large":
        pack_large()
        return 0
    if not args.paths:
        print("path required", file=sys.stderr)
        return 2
    for raw in args.paths:
        path = raw if raw.is_absolute() else ROOT / raw
        if args.action == "unpack":
            unpack(path)
        else:
            pack(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
