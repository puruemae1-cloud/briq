#!/usr/bin/env python3
"""Offline Instagram reel validation and normalize. Never publishes."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ig_reel_media import inspect, prepare_instagram_reel  # noqa: E402


def append_log(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"at": datetime.now(timezone.utc).isoformat(), **row}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("videos", nargs="+")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    out_dir = Path(args.out_dir) if args.out_dir else None
    log_path = Path(args.log) if args.log else Path("ig-reel-preflight.jsonl")
    failed = False
    for item in args.videos:
        src = Path(item)
        if out_dir is None:
            report = inspect(src)
            row = {"source": report, "prepared": report, "normalized": False}
        else:
            dest = out_dir / (src.stem + "-ig.mp4")
            row = prepare_instagram_reel(src, dest)
        append_log(log_path, {"event": "offline_check", **row})
        prepared = row["prepared"]
        print(
            json.dumps(
                {
                    "file": str(src),
                    "sourceOk": row["source"]["ok"],
                    "sourceIssues": row["source"]["issues"],
                    "prepared": row.get("path") or str(src),
                    "preparedOk": prepared["ok"],
                    "preparedIssues": prepared["issues"],
                    "audio": prepared.get("audio"),
                    "video": prepared.get("video"),
                    "normalized": row["normalized"],
                },
                ensure_ascii=False,
            )
        )
        if not prepared["ok"]:
            failed = True
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
