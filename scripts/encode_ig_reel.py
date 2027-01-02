#!/usr/bin/env python3
"""Encode a draft Shorts/Reels file to Instagram-compatible settings."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ig_reel_media import inspect, prepare_instagram_reel  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src")
    parser.add_argument("-o", "--out", required=True)
    args = parser.parse_args()
    result = prepare_instagram_reel(Path(args.src), Path(args.out))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    after = inspect(Path(args.out))
    return 0 if after["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
