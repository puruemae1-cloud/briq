#!/usr/bin/env python3
"""Duplicate and single-product guards for Briq Instagram / YouTube publishing.

The live @briq.kr feed must not receive a second post for a product or keyword
that is already recorded, unless the owner deleted the post and asked to replace
it. Each publish invocation handles one product.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LEDGER = ROOT / "youtube-drafts" / "ig-publish-ledger.json"


class PublishGuardError(RuntimeError):
    pass


def load_ledger(path: Path) -> dict:
    if not path.exists():
        return {"instagram": [], "youtube": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("instagram", [])
    data.setdefault("youtube", [])
    return data


def save_ledger(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _norm(value: str | None) -> str:
    return (value or "").strip().lower()


def find_duplicate(
    ledger: dict,
    *,
    platform: str,
    product_id: str,
    keyword: str = "",
) -> dict | None:
    rows = ledger.get(platform) or []
    pid = _norm(product_id)
    key = _norm(keyword)
    for row in rows:
        if pid and _norm(row.get("id") or row.get("productId")) == pid:
            return row
        if key and _norm(row.get("keyword")) == key:
            return row
    return None


def check_publish(
    *,
    product_ids: list[str],
    keyword: str = "",
    platform: str = "instagram",
    ledger_path: Path = DEFAULT_LEDGER,
    allow_replace: bool = False,
) -> dict:
    ids = [item.strip() for item in product_ids if item and item.strip()]
    if len(ids) != 1:
        raise PublishGuardError(
            "single-product guard: publish one product per run "
            f"(got {len(ids)} product ids)"
        )
    product_id = ids[0]
    ledger = load_ledger(ledger_path)
    duplicate = find_duplicate(
        ledger, platform=platform, product_id=product_id, keyword=keyword
    )
    if duplicate and not allow_replace:
        raise PublishGuardError(
            "duplicate guard: "
            f"{platform} already has product {product_id}"
            + (f" / keyword {keyword}" if keyword else "")
            + ". Leave the existing post unchanged unless the owner deleted it "
            "and asked to replace it."
        )
    return {
        "ok": True,
        "productId": product_id,
        "keyword": keyword,
        "platform": platform,
        "duplicate": duplicate,
        "ledger": str(ledger_path),
    }


def record_publish(
    *,
    product_id: str,
    platform: str,
    ledger_path: Path = DEFAULT_LEDGER,
    keyword: str = "",
    media_id: str = "",
    permalink: str = "",
    extra: dict | None = None,
) -> dict:
    ledger = load_ledger(ledger_path)
    row = {
        "id": product_id,
        "keyword": keyword,
        "mediaId": media_id,
        "permalink": permalink,
        "recordedAt": datetime.now(timezone.utc).isoformat(),
    }
    if extra:
        row.update(extra)
    ledger.setdefault(platform, []).append(row)
    save_ledger(ledger_path, ledger)
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    check = sub.add_parser("check", help="Refuse duplicates and multi-product runs")
    check.add_argument("--product-id", action="append", required=True)
    check.add_argument("--keyword", default="")
    check.add_argument("--platform", choices=("instagram", "youtube"), default="instagram")
    check.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    check.add_argument("--allow-replace", action="store_true")

    record = sub.add_parser("record", help="Record a successful publish")
    record.add_argument("--product-id", required=True)
    record.add_argument("--keyword", default="")
    record.add_argument("--platform", choices=("instagram", "youtube"), default="instagram")
    record.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    record.add_argument("--media-id", default="")
    record.add_argument("--permalink", default="")

    args = parser.parse_args(argv)
    ledger_path = Path(args.ledger)
    try:
        if args.cmd == "check":
            result = check_publish(
                product_ids=args.product_id,
                keyword=args.keyword,
                platform=args.platform,
                ledger_path=ledger_path,
                allow_replace=args.allow_replace,
            )
            print(json.dumps(result, ensure_ascii=False))
            return 0
        row = record_publish(
            product_id=args.product_id,
            platform=args.platform,
            ledger_path=ledger_path,
            keyword=args.keyword,
            media_id=args.media_id,
            permalink=args.permalink,
        )
        print(json.dumps(row, ensure_ascii=False))
        return 0
    except PublishGuardError as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
