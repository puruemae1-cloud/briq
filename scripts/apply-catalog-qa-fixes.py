#!/usr/bin/env python3
"""Apply the daily-QA catalogue repairs, then rebuild bags/shoes slices."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from catalog_copy import apply_name_repairs, is_error_name  # noqa: E402
from di_common import gbp_to_krw  # noqa: E402

PRICE_FIXES = {
    "di-683j606a3282-c560": 540.0,
    "di-s2605puqa-m51y": 730.0,
    "di-00x0082hosno-c580": 5900.0,
    "vw-8103014f-w01mn-light-blue": 195.0,
    "vw-8201008mw-w01ja-fraser-pink": 264.0,
}
HIDE_IDS = {
    "mb-we-re-sorry-we-were-unable-to-complete-that-requ",
    # Official UK price is blocked (403) and no sibling colourway exists.
    "di-641l50a6427-x9000",
}
AL_BAG_MARKERS = {
    "all-saints-bags",
    "al-men-bags",
    "al-men-bags-group",
    "al-women-bags",
    "al-women-handbags",
}
DI_BAG_COLS = {
    "dior-bags",
    "di-bags-mens",
    "di-bags-womens",
    "di-men-travel-bags",
}


def load(path: Path):
    raw = path.read_text(encoding="utf-8")
    return raw, json.loads(raw)


def dump(path: Path, raw: str, data) -> None:
    if raw.startswith("[\n"):
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def set_price(product: dict, gbp: float) -> None:
    price = gbp_to_krw(gbp)
    product["gbpPrice"] = gbp
    product["price"] = price
    for variant in product.get("variants") or []:
        if isinstance(variant, dict):
            variant["gbpPrice"] = gbp
            variant["price"] = price


def recategorize(product: dict) -> None:
    pid = str(product.get("id") or "")
    cols = list(product.get("alCollections") or [])
    if pid.startswith("al-") and (
        any(c in AL_BAG_MARKERS for c in cols)
        or str(product.get("subcategory") or "") in AL_BAG_MARKERS
    ):
        product["category"] = "bags"
        leaf = next((c for c in reversed(cols) if c in AL_BAG_MARKERS and c != "all-saints-bags"), None)
        if leaf:
            product["subcategory"] = leaf
        tags = list(product.get("tags") or [])
        if "bags" not in tags:
            tags.append("bags")
        product["tags"] = tags
    di_cols = list(product.get("diCollections") or [])
    sub = str(product.get("subcategory") or "")
    name = str(product.get("name") or "")
    if pid.startswith("di-") and ("sneaker" in sub or "sneaker" in name.lower()):
        product["category"] = "shoes"
        product["diCollections"] = [c for c in di_cols if c not in DI_BAG_COLS]
        tags = [t for t in (product.get("tags") or []) if t not in {"bags", "가방", "핸드백"}]
        if "shoes" not in tags:
            tags.append("shoes")
        product["tags"] = tags


def repair_images(product: dict, on_tag: set[str] | None) -> None:
    if not on_tag:
        return

    def keep(src: str | None) -> bool:
        if not src or not str(src).startswith("/products/"):
            return True
        return str(src).split("?")[0] in on_tag

    rows = [product, *[v for v in (product.get("variants") or []) if isinstance(v, dict)]]
    for row in rows:
        images = [src for src in (row.get("images") or []) if keep(src)]
        if images:
            row["images"] = images
        if row.get("image") and not keep(row.get("image")):
            row["image"] = images[0] if images else row.get("image")
        hover = row.get("hoverImage")
        if not hover:
            primary = str(row.get("image") or "")
            if primary.endswith("/2.jpg"):
                candidate = primary[: -len("2.jpg")] + "3.jpg"
                if keep(candidate):
                    row["hoverImage"] = candidate
                    hover = candidate
                    if candidate not in images:
                        images.append(candidate)
                        row["images"] = images
        if hover and not keep(hover):
            fallback = next((src for src in reversed(images) if src != row.get("image")), None)
            if not fallback:
                # Outlet shoes often list 2.jpg + missing 6.jpg; 3.jpg is usually on the tag.
                primary = str(row.get("image") or "")
                if primary.endswith("/2.jpg"):
                    candidate = primary[: -len("2.jpg")] + "3.jpg"
                    if keep(candidate):
                        fallback = candidate
                        if candidate not in images:
                            images.append(candidate)
                            row["images"] = images
            if fallback:
                row["hoverImage"] = fallback
            else:
                row.pop("hoverImage", None)


def tag_paths() -> set[str] | None:
    try:
        listed = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", "product-images", "public/products/"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        fetch = subprocess.run(
            [
                "git",
                "fetch",
                "-q",
                "--depth=1",
                "--filter=blob:none",
                "origin",
                "+refs/tags/product-images:refs/tags/product-images",
            ],
            cwd=ROOT,
        )
        if fetch.returncode != 0:
            return None
        listed = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", "product-images", "public/products/"],
            cwd=ROOT,
            text=True,
        )
    return {"/" + p[len("public/") :] for p in listed.splitlines() if p.startswith("public/")}


def patch_file(path: Path, on_tag: set[str] | None) -> int:
    raw, data = load(path)
    if not isinstance(data, list):
        return 0
    changed = 0
    kept = []
    for product in data:
        if not isinstance(product, dict):
            kept.append(product)
            continue
        pid = str(product.get("id") or "")
        if pid in HIDE_IDS or is_error_name(product.get("name")) or is_error_name(product.get("nameKo")):
            changed += 1
            continue
        before = json.dumps(product, sort_keys=True, ensure_ascii=False)
        apply_name_repairs(product)
        recategorize(product)
        if pid in PRICE_FIXES:
            set_price(product, PRICE_FIXES[pid])
        repair_images(product, on_tag)
        if json.dumps(product, sort_keys=True, ensure_ascii=False) != before:
            changed += 1
        kept.append(product)
    if changed:
        dump(path, raw, kept)
    return changed


def main() -> int:
    on_tag = tag_paths()
    print(f"product-images paths: {0 if on_tag is None else len(on_tag)}")
    files = sorted((ROOT / "src/data").glob("*/*catalog.json"))
    total = 0
    for path in files:
        n = patch_file(path, on_tag)
        if n:
            print(f"{path.relative_to(ROOT)}: {n} product(s) updated")
            total += n
    subprocess.check_call([sys.executable, str(ROOT / "scripts/extract-bags-catalogs.py"), "al", "di", "mb"])
    subprocess.check_call([sys.executable, str(ROOT / "scripts/extract-shoes-catalogs.py"), "di"])
    print(f"updated {total} product rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
