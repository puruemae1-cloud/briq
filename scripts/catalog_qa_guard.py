#!/usr/bin/env python3
"""Fail CI when catalogue names, prices, or category mapping regress.

  python3 scripts/catalog_qa_guard.py
  python3 scripts/catalog_qa_guard.py --fix
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from catalog_copy import apply_name_repairs, name_problems  # noqa: E402

BAG_LEAF_MARKERS = (
    "all-saints-bags",
    "al-men-bags",
    "al-women-bags",
    "al-women-handbags",
    "al-men-bags-group",
)
SHOE_LEAF_MARKERS = ("sneaker", "di-men-sneakers", "di-women-sneakers", "shoes")


def catalogue_files() -> list[Path]:
    rels: set[str] = set()
    for path in (ROOT / "src").rglob("*.ts*"):
        text = path.read_text(encoding="utf-8")
        for token in re_read_catalog(text):
            rels.add(token)
    files = [ROOT / "src/data" / rel for rel in sorted(rels)]
    # Also scan shoes/bags slices that the shop actually loads.
    files.extend(sorted((ROOT / "src/data").glob("*/*-bags-catalog.json")))
    files.extend(sorted((ROOT / "src/data").glob("*/*-shoes-catalog.json")))
    out: list[Path] = []
    seen: set[Path] = set()
    for path in files:
        if path in seen or not path.exists():
            continue
        seen.add(path)
        out.append(path)
    return out


def re_read_catalog(text: str) -> list[str]:
    import re

    return re.findall(r'readCatalogJson\(\s*"([^"]+\.json)"', text)


def has_positive_price(product: dict) -> bool:
    price = product.get("price")
    try:
        if price is not None and float(price) > 0:
            return True
    except (TypeError, ValueError):
        pass
    for variant in product.get("variants") or []:
        if not isinstance(variant, dict):
            continue
        try:
            if variant.get("price") is not None and float(variant.get("price")) > 0:
                return True
        except (TypeError, ValueError):
            continue
    return False


def category_problems(product: dict) -> list[str]:
    pid = str(product.get("id") or "")
    cat = product.get("category")
    sub = str(product.get("subcategory") or "")
    cols = [str(c) for c in (product.get("alCollections") or product.get("diCollections") or [])]
    problems: list[str] = []
    if pid.startswith("al-") and (
        any(m in cols for m in BAG_LEAF_MARKERS) or any(m in sub for m in BAG_LEAF_MARKERS)
    ):
        if cat != "bags":
            problems.append(f"{pid}: AllSaints bag filed as {cat}/{sub}")
    if pid.startswith("di-") and ("sneaker" in sub or "sneaker" in str(product.get("name") or "").lower()):
        if cat != "shoes":
            problems.append(f"{pid}: Dior sneaker filed as {cat}/{sub}")
    if cat == "bags" and any(m in sub for m in SHOE_LEAF_MARKERS):
        problems.append(f"{pid}: shoe leaf {sub} filed as bags")
    ba_cols = [str(c) for c in (product.get("baCollections") or [])]
    name = str(product.get("name") or "").lower()
    if pid.startswith("ba-") and "sunglass" in name and cat != "accessories":
        problems.append(f"{pid}: Barbour sunglasses filed as {cat}/{sub}")
    if pid.startswith("ba-") and "sunglass" in name and "ba-acc-women-sunglasses" not in ba_cols and "ba-women" in ba_cols:
        problems.append(f"{pid}: Barbour women's sunglasses missing ba-acc-women-sunglasses")
    bag_name = any(token in name for token in (" bag", "backpack", "holdall", "tote", "luggage"))
    is_dog = "ba-dogs" in ba_cols or sub == "ba-dogs" or sub.startswith("ba-dogs-")
    if pid.startswith("ba-") and bag_name and cat != "bags" and not is_dog:
        problems.append(f"{pid}: Barbour bag filed as {cat}/{sub}")
    if pid.startswith("ba-") and is_dog and cat != "accessories":
        problems.append(f"{pid}: Barbour dog product filed as {cat}/{sub}")
    ba_tags = [str(c) for c in (product.get("tags") or [])]
    ba_variant_cols = [
        str(c)
        for variant in (product.get("variants") or [])
        if isinstance(variant, dict)
        for c in (variant.get("baCollections") or [])
    ]
    ba_leaves = set(ba_cols) | set(ba_tags) | set(ba_variant_cols) | ({sub} if sub else set())
    fragrance_name = any(
        token in name
        for token in ("fragrance", "parfum", "cologne", "perfume", "eau de")
    ) or "-mlf" in pid or "-llf" in pid or (
        ("for him" in name or "for her" in name or " her " in name)
        and any(token in name for token in ("ml", "100", "50"))
    )
    if pid.startswith("ba-") and fragrance_name:
        if "ba-acc-men-hats" in ba_leaves or "ba-acc-women-hats" in ba_leaves:
            problems.append(f"{pid}: Barbour fragrance filed under hats")
        if "gift" not in name and not any(
            leaf.endswith("-fragrance") for leaf in ba_leaves
        ):
            problems.append(f"{pid}: Barbour fragrance missing fragrance leaf")
    headwear_or_hood = any(
        token in name
        for token in (
            " cap",
            "cap ",
            " hat",
            "hat ",
            "beanie",
            "hood",
            "beret",
            "fedora",
            "trapper",
        )
    ) or name.endswith(" cap") or name.endswith(" hat")
    if pid.startswith("ba-") and headwear_or_hood and "ba-acc-wax-care" in ba_leaves:
        problems.append(f"{pid}: Barbour headwear/hood filed as wax care")
    wax_care_name = any(
        token in name
        for token in ("dressing", "care kit", "reproof", "thornproof dressing")
    )
    if pid.startswith("ba-") and wax_care_name and "ba-acc-wax-care" not in ba_leaves:
        problems.append(f"{pid}: Barbour wax care missing ba-acc-wax-care")
    if (
        pid.startswith("ba-")
        and (
            sub in {"ba-acc-men-hats", "ba-acc-women-hats"}
            or "ba-acc-men-hats" in ba_leaves
            or "ba-acc-women-hats" in ba_leaves
        )
        and not re.search(
            r"\b(hat|beanie|cap|beret|fedora|trapper|glove|mitt|mitten)s?\b",
            name,
        )
    ):
        problems.append(f"{pid}: Barbour non-hat accessory filed as hats")
    return problems


def slice_problems() -> list[str]:
    problems: list[str] = []
    al_bags = ROOT / "src/data/al/al-bags-catalog.json"
    al_full = ROOT / "src/data/al/al-catalog.json"
    if al_bags.exists() and al_full.exists():
        bags = json.loads(al_bags.read_text(encoding="utf-8"))
        full = json.loads(al_full.read_text(encoding="utf-8"))
        expected = [p for p in full if isinstance(p, dict) and p.get("category") == "bags"]
        if expected and not bags:
            problems.append("al-bags-catalog.json is empty while al-catalog.json has bags")
    ba_catalog = ROOT / "src/data/ba/ba-catalog.json"
    if ba_catalog.exists():
        products = json.loads(ba_catalog.read_text(encoding="utf-8"))
        dogs = [
            p
            for p in products
            if isinstance(p, dict)
            and (
                "ba-dogs" in (p.get("baCollections") or p.get("tags") or [])
                or str(p.get("subcategory") or "").startswith("ba-dogs")
            )
        ]
        if not dogs:
            problems.append("ba-catalog.json has an empty Barbour dog range")
        elif not any(p.get("inStock") is not False for p in dogs):
            problems.append("ba-catalog.json Barbour dog range has no in-stock products")
    return problems


def scan_file(path: Path, *, fix: bool) -> tuple[int, list[str]]:
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, list):
        return 0, []
    problems: list[str] = []
    changed = False
    kept: list[dict] = []
    for product in data:
        if not isinstance(product, dict):
            kept.append(product)
            continue
        problems.extend(name_problems(product))
        problems.extend(category_problems(product))
        if not has_positive_price(product):
            problems.append(f"{product.get('id')}: missing or zero price")
        image = str(product.get("image") or "")
        if not image:
            problems.append(f"{product.get('id')}: missing image URL")
        if fix:
            if apply_name_repairs(product):
                changed = True
        kept.append(product)
    if fix and changed:
        if raw.startswith("[\n"):
            path.write_text(json.dumps(kept, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            path.write_text(json.dumps(kept, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(problems), problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", action="store_true")
    args = ap.parse_args()
    total = 0
    shown = 0
    for path in catalogue_files():
        count, problems = scan_file(path, fix=args.fix)
        if not count:
            continue
        total += count
        print(f"{path.relative_to(ROOT)}: {count} problem(s)")
        for line in problems[:12]:
            print("  ", line)
            shown += 1
        if len(problems) > 12:
            print(f"   … {len(problems) - 12} more")
    extra = slice_problems()
    for line in extra:
        print(line)
        total += 1
    print(f"catalog qa: {total} problem(s)")
    return 1 if total and not args.fix else 0


if __name__ == "__main__":
    sys.exit(main())
