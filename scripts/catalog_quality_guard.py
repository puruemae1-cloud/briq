#!/usr/bin/env python3
"""Keep scraped page controls and placeholder photos out of built catalogues.

Scrapers that fall back to a listing card's full text pick up labels such as
"Previous images Next images". Rules live in catalog-quality-rules.json and are
shared with build-catalog-dist.mjs.

  python3 scripts/catalog_quality_guard.py            # check every catalogue
  python3 scripts/catalog_quality_guard.py --fix src/data/ce/ce-catalog.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = json.loads((ROOT / "scripts/catalog-quality-rules.json").read_text(encoding="utf-8"))
STRIP = re.compile("|".join(f"(?:{p})" for p in RULES["stripFromName"]), re.I)
REJECT = re.compile("|".join(f"(?:{p})" for p in RULES["rejectName"]), re.I)
PLACEHOLDER = re.compile(RULES["placeholderImage"], re.I)


def has_ui_noise(text: str | None) -> bool:
    return bool(text and STRIP.search(text))


def strip_ui_noise(text: str | None) -> str:
    if not has_ui_noise(text):
        return text or ""
    return re.sub(r"\s+", " ", STRIP.sub(" ", text)).strip(" ;,|-")


def is_rejected_name(text: str | None) -> bool:
    return bool(text and REJECT.search(text))


def is_placeholder(src) -> bool:
    return isinstance(src, str) and bool(PLACEHOLDER.search(src))


def catalogue_files() -> list[Path]:
    rels: set[str] = set()
    for path in (ROOT / "src").rglob("*.ts*"):
        rels.update(re.findall(r'readCatalogJson\(\s*"([^"]+\.json)"', path.read_text(encoding="utf-8")))
    return [ROOT / "src/data" / rel for rel in sorted(rels)]


def _clean_photos(item: dict) -> None:
    if isinstance(item.get("images"), list):
        item["images"] = [x for x in item["images"] if not is_placeholder(x)]
    if is_placeholder(item.get("hoverImage")):
        item.pop("hoverImage")
    if is_placeholder(item.get("image")):
        item["image"] = (item.get("images") or [""])[0]


def clean_products(products: list[dict]) -> tuple[list[dict], list[str]]:
    kept, problems = [], []
    for p in products:
        pid = p.get("id")
        rows = [p, *[v for v in (p.get("variants") or []) if isinstance(v, dict)]]
        for row in rows:
            for key in ("name", "nameKo"):
                if isinstance(row.get(key), str) and has_ui_noise(row[key]):
                    problems.append(f"{pid}: page control text in {key}: {row[key]}")
                    row[key] = strip_ui_noise(row[key])
        if is_rejected_name(p.get("name")) or is_rejected_name(p.get("nameKo")):
            problems.append(f"{pid}: error page scraped as name: {p.get('name')}")
            continue
        if any(is_placeholder(row.get("image")) for row in rows):
            problems.append(f"{pid}: placeholder photo")
            for row in rows:
                _clean_photos(row)
            if not p.get("image"):
                continue
            for row in rows[1:]:
                if "image" in row and not row["image"]:
                    row["image"] = p["image"]
        kept.append(p)
    return kept, problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--fix", action="store_true", help="Rewrite catalogues without the bad rows")
    args = ap.parse_args()
    total = 0
    for path in args.files or catalogue_files():
        raw = path.read_text(encoding="utf-8")
        products = json.loads(raw)
        if not isinstance(products, list):
            continue
        kept, problems = clean_products(products)
        if not problems:
            continue
        total += len(problems)
        print(f"{path}: {len(problems)} problem(s)")
        for line in problems[:20]:
            print("  ", line)
        if args.fix:
            if len(products) - len(kept) > max(20, len(products) * 0.05):
                print(f"FAIL: {path} would lose {len(products) - len(kept)} products")
                return 1
            if raw.startswith("[\n"):
                out = json.dumps(kept, indent=2, ensure_ascii=False) + "\n"
            else:
                out = json.dumps(kept, ensure_ascii=False, separators=(",", ":"))
            path.write_text(out, encoding="utf-8")
    print(f"catalog quality: {total} problem(s)")
    return 1 if total and not args.fix else 0


if __name__ == "__main__":
    sys.exit(main())
