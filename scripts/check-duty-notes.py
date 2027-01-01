#!/usr/bin/env python3
"""Fail when a non-blog catalogue product is marked 관부가세 미포함.

Blog products (sourceUrl on blog.naver.com) may be 포함 or 미포함.
Missing 포함 on non-blog source files is allowed: the shop stamps 포함 at
catalogue load and in catalog-dist. Use --require-included to also fail
when a non-blog product has no duty line.

  python3 scripts/check-duty-notes.py --fail
  python3 scripts/check-duty-notes.py --brand bb --fail
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from duty_note import DUTY_EXCLUDED, DUTY_INCLUDED, is_blog_product  # noqa: E402

DATA = ROOT / "src" / "data"

JSON_CATALOGS: dict[str, list[Path]] = {}
for path in sorted(DATA.rglob("*catalog.json")):
    if path.name.endswith("-raw.json") or "leaves" in path.name:
        continue
    JSON_CATALOGS.setdefault(path.parent.name, []).append(path)

TS_CATALOGS: dict[str, list[Path]] = {
    "ax": [
        DATA / "ax/ax-catalog.ts",
        DATA / "ax/ax-apparel-catalog.ts",
        DATA / "ax/ax-gear-catalog.ts",
        DATA / "ax/ax-outlet-catalog.ts",
    ],
    "cw": [DATA / "cw/cw-catalog.ts", DATA / "cw/cw-straps-catalog.ts"],
    "gg": [DATA / "gg/gg-catalog.ts"],
    "lu": [DATA / "lu/lu-catalog.ts", DATA / "lu/lu-lifestyle-catalog.ts"],
    "nq": [DATA / "nq/nq-catalog.ts"],
}

STRING_RE = r'"((?:\\.|[^"\\])*)"'


def decode_ts_string(raw: str) -> str:
    return json.loads(f'"{raw}"')


def duty_kind(description: str | None) -> str:
    text = description or ""
    if DUTY_EXCLUDED in text:
        return "excl"
    if DUTY_INCLUDED in text:
        return "incl"
    return "none"


def load_json_products(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def scan_ts_products(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    products: list[dict] = []
    for match in re.finditer(
        r'\n    id: "([^"]+)"([\s\S]*?)(?=\n    id: "|\n  \];)',
        text,
    ):
        block = match.group(2)
        source_match = re.search(rf"\n    sourceUrl: {STRING_RE}", block)
        desc_match = re.search(rf"\n    descriptionKo: {STRING_RE}", block)
        products.append(
            {
                "id": match.group(1),
                "sourceUrl": decode_ts_string(source_match.group(1)) if source_match else "",
                "descriptionKo": decode_ts_string(desc_match.group(1)) if desc_match else "",
            }
        )
    return products


def check_products(
    products: list[dict],
    *,
    require_included: bool,
) -> tuple[dict[str, int], list[str]]:
    counts = {
        "nonblog_incl": 0,
        "nonblog_excl": 0,
        "nonblog_none": 0,
        "blog_incl": 0,
        "blog_excl": 0,
        "blog_none": 0,
    }
    problems: list[str] = []
    seen: set[str] = set()
    for product in products:
        pid = str(product.get("id") or "")
        if pid and pid in seen:
            continue
        if pid:
            seen.add(pid)
        desc = product.get("descriptionKo")
        kind = duty_kind(desc if isinstance(desc, str) else None)
        blog = is_blog_product(product)
        counts[f"{'blog' if blog else 'nonblog'}_{kind}"] += 1
        if blog:
            continue
        if kind == "excl":
            problems.append(f"{pid}: non-blog product is marked 미포함")
        elif require_included and kind != "incl":
            problems.append(f"{pid}: non-blog product is missing 포함")
    return counts, problems


def brands_to_scan(brand: str) -> list[str]:
    known = sorted(set(JSON_CATALOGS) | set(TS_CATALOGS))
    if brand == "all":
        return known
    if brand not in known:
        raise KeyError(f"unknown brand {brand!r}; known={known}")
    return [brand]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--brand", default="all")
    ap.add_argument("--fail", action="store_true")
    ap.add_argument(
        "--require-included",
        action="store_true",
        help="Also fail when a non-blog product has no 포함 line",
    )
    ap.add_argument("--limit", type=int, default=40)
    args = ap.parse_args()

    try:
        brands = brands_to_scan(args.brand)
    except KeyError as exc:
        print(f"error: {exc}", flush=True)
        return 2

    totals = {
        "nonblog_incl": 0,
        "nonblog_excl": 0,
        "nonblog_none": 0,
        "blog_incl": 0,
        "blog_excl": 0,
        "blog_none": 0,
    }
    problems: list[str] = []
    for brand in brands:
        rows: list[dict] = []
        # Prefer the TS catalogue when the shop loads that brand from TS.
        ts_paths = [path for path in TS_CATALOGS.get(brand, []) if path.is_file()]
        if ts_paths:
            for path in ts_paths:
                rows.extend(scan_ts_products(path))
            # Still scan JSON slices (bags/shoes) for a stray 미포함 line.
            for path in JSON_CATALOGS.get(brand, []):
                if path.is_file() and path.name != f"{brand}-catalog.json":
                    rows.extend(load_json_products(path))
        else:
            for path in JSON_CATALOGS.get(brand, []):
                if path.is_file():
                    rows.extend(load_json_products(path))
        counts, brand_problems = check_products(
            rows, require_included=args.require_included
        )
        for key, value in counts.items():
            totals[key] += value
        problems.extend(f"{brand}: {line}" for line in brand_problems)
        print(
            f"{brand}: nonblog incl={counts['nonblog_incl']} "
            f"excl={counts['nonblog_excl']} none={counts['nonblog_none']} "
            f"blog incl={counts['blog_incl']} excl={counts['blog_excl']} "
            f"none={counts['blog_none']}",
            flush=True,
        )

    print(
        "total: "
        f"nonblog incl={totals['nonblog_incl']} excl={totals['nonblog_excl']} "
        f"none={totals['nonblog_none']} "
        f"blog incl={totals['blog_incl']} excl={totals['blog_excl']} "
        f"none={totals['blog_none']}",
        flush=True,
    )
    if problems:
        print(f"{len(problems)} duty-note problem(s)", flush=True)
        for line in problems[: args.limit]:
            print(f"  {line}", flush=True)
        return 1 if args.fail else 0
    print("duty notes ok", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
