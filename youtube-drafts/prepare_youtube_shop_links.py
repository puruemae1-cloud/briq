#!/usr/bin/env python3
"""Prepare YouTube description updates that add missing Briq shopping links.

Does **not** publish or overwrite live descriptions. Default is a dry-run
report. Live writes need YouTube OAuth *and* an explicit --apply, which this
project should only use after owner review.

Usage:
  python3 prepare_youtube_shop_links.py --inventory inventory.json --out drafts.json
  python3 prepare_youtube_shop_links.py --inventory inventory.json --catalogue-root ../../src/data
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from yt_copy import (
    description_has_product_link,
    description_product_ids,
    ensure_shop_links,
    featured_products,
    product_page_url,
    shop_here_line,
)

HERE = Path(__file__).resolve().parent
ID_RE = re.compile(r"""(?:["']id["']\s*:\s*["']|id:\s*["'])([^"']+)["']""")
NAME_RE = re.compile(r"""(?:["']nameKo["']\s*:\s*["']|nameKo:\s*["'])([^"']*)["']""")
NAME_EN_RE = re.compile(r"""(?:["']name["']\s*:\s*["']|(?<![A-Za-z])name:\s*["'])([^"']*)["']""")


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", (s or "").lower())


def load_catalogue(root: Path) -> list[dict]:
    products: list[dict] = []
    seen: set[str] = set()
    files = list(root.rglob("*catalog*.json")) + list(root.rglob("*catalog*.ts")) + list(root.rglob("*products*.ts"))
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if path.suffix == ".json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = None
            rows = data if isinstance(data, list) else []
            if isinstance(data, dict):
                for key in ("products", "items", "catalog"):
                    if isinstance(data.get(key), list):
                        rows = data[key]
                        break
            for row in rows:
                if not isinstance(row, dict):
                    continue
                pid = str(row.get("id") or "").strip()
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                products.append(
                    {
                        "id": pid,
                        "nameKo": str(row.get("nameKo") or ""),
                        "name": str(row.get("name") or ""),
                    }
                )
            continue
        ids = ID_RE.findall(text)
        names_ko = NAME_RE.findall(text)
        names_en = NAME_EN_RE.findall(text)
        for i, pid in enumerate(ids):
            if pid in seen or pid.startswith("http"):
                continue
            seen.add(pid)
            products.append(
                {
                    "id": pid,
                    "nameKo": names_ko[i] if i < len(names_ko) else "",
                    "name": names_en[i] if i < len(names_en) else "",
                }
            )
    return products


def match_catalogue(title: str, description: str, catalogue: list[dict]) -> dict | None:
    search = ""
    m = re.search(r"검색어:\s*(.+)", description or "")
    if m:
        search = m.group(1).strip()
    title_tail = title.split("|", 1)[-1]
    title_tail = re.sub(r"#Shorts", "", title_tail, flags=re.I).strip()
    needles = [_norm(x) for x in (search, title_tail) if _norm(x)]
    if not needles:
        return None
    hits: list[dict] = []
    for p in catalogue:
        hay = _norm(p.get("nameKo") or "") + " " + _norm(p.get("name") or "")
        if any(n and n in hay for n in needles):
            hits.append(p)
    if len(hits) == 1:
        return hits[0]
    exact = [
        p
        for p in hits
        if _norm(p.get("nameKo") or "") in needles or _norm(p.get("name") or "") in needles
    ]
    if len(exact) == 1:
        return exact[0]
    return None


def plan_row(item: dict, catalogue: list[dict]) -> dict:
    video_id = item.get("youtubeId") or item.get("id") or ""
    title = item.get("title") or ""
    description = item.get("description") or ""
    existing_ids = description_product_ids(description)
    meta = {
        "id": item.get("productId") or (existing_ids[0] if existing_ids else ""),
        "nameKo": item.get("nameKo") or item.get("search") or "",
        "search": item.get("search") or "",
        "productUrl": item.get("productUrl") or "",
        "products": item.get("products") or [],
    }
    matched = None
    if not featured_products(meta) and catalogue:
        matched = match_catalogue(title, description, catalogue)
        if matched:
            meta["id"] = matched["id"]
            meta["nameKo"] = matched.get("nameKo") or matched.get("name") or meta["nameKo"]
    products = featured_products(meta)
    missing = [
        p
        for p in products
        if not description_has_product_link(description, product_id=p.get("id"), url=p.get("url"))
    ]
    needs_update = bool(missing) or (not existing_ids and bool(products))
    proposed = description
    if needs_update and products:
        if not meta.get("nameKo") and products[0].get("name"):
            meta["nameKo"] = products[0]["name"]
        proposed = ensure_shop_links(description, meta)
    status = "ok"
    if not description:
        status = "missing-description"
    elif existing_ids and not missing:
        status = "has-product-link"
        needs_update = False
        proposed = description
    elif needs_update and products:
        status = "needs-shop-link"
    elif not existing_ids:
        status = "unmatched-no-product-link"
        needs_update = True
    return {
        "youtubeId": video_id,
        "youtubeUrl": item.get("youtubeUrl")
        or (f"https://www.youtube.com/shorts/{video_id}" if video_id else ""),
        "title": title,
        "status": status,
        "needsUpdate": needs_update,
        "existingProductIds": existing_ids,
        "matchedProductId": (matched or {}).get("id") or (products[0]["id"] if products else ""),
        "productUrl": product_page_url(products[0]["id"]) if products and products[0].get("id") else "",
        "shopLine": (
            shop_here_line(
                meta.get("nameKo") or (products[0].get("name") if products else "") or "",
                products[0]["url"],
            )
            if products
            else ""
        ),
        "descriptionBefore": description,
        "descriptionAfter": proposed if needs_update else description,
        "matchedFromCatalogue": bool(matched),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inventory", required=True, help="JSON list of {youtubeId,title,description}")
    p.add_argument("--out", default="", help="Write plan JSON here")
    p.add_argument(
        "--catalogue-root",
        default=str(HERE.parent / "src" / "data"),
        help="Catalogue root used only when a description has no /product/ URL",
    )
    p.add_argument(
        "--apply",
        action="store_true",
        help="Overwrite live YouTube descriptions. Off by default; owner review first.",
    )
    args = p.parse_args()
    if args.apply:
        raise SystemExit(
            "Refusing --apply. Prepare drafts for owner review; do not overwrite live descriptions from this script."
        )

    inventory = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
    if isinstance(inventory, dict):
        inventory = inventory.get("videos") or inventory.get("items") or []
    catalogue = []
    cat_root = Path(args.catalogue_root)
    if cat_root.is_dir():
        catalogue = load_catalogue(cat_root)

    plan = [plan_row(item, catalogue) for item in inventory]
    summary = {
        "checked": len(plan),
        "hasProductLink": sum(1 for r in plan if r["status"] == "has-product-link"),
        "needsUpdate": sum(1 for r in plan if r["needsUpdate"]),
        "unmatched": sum(1 for r in plan if r["status"] == "unmatched-no-product-link"),
        "missingDescription": sum(1 for r in plan if r["status"] == "missing-description"),
        "videos": plan,
    }
    text = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"WROTE {args.out}")
    print(
        f"checked={summary['checked']} hasProductLink={summary['hasProductLink']} "
        f"needsUpdate={summary['needsUpdate']} unmatched={summary['unmatched']} "
        f"missingDescription={summary['missingDescription']}"
    )


if __name__ == "__main__":
    main()
