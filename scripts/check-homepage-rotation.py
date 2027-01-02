#!/usr/bin/env python3
"""Fail if homepage product rails are not wired to flip at 04:00 KST.

The live homepage seeds lookbook rails from the Seoul rotation day. This guard
checks the source contract: 04:00 KST flip, 19:00 UTC cron, watches included,
signature clothing still excludes Bicester and Flannels.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAILS = (ROOT / "src/lib/homepage-rails.ts").read_text(encoding="utf-8")
FEED = (ROOT / "src/lib/homepage-feed.ts").read_text(encoding="utf-8")
DATA = (ROOT / "src/lib/homepage-data.ts").read_text(encoding="utf-8")
ROTATE = (ROOT / "src/app/api/home-rotate/route.ts").read_text(encoding="utf-8")
REFRESH = (ROOT / "src/app/api/home-data/refresh/route.ts").read_text(encoding="utf-8")
PAGE = (ROOT / "src/app/page.tsx").read_text(encoding="utf-8")
VERCEL = (ROOT / "vercel.json").read_text(encoding="utf-8")


def main() -> int:
    errors: list[str] = []

    if "SEOUL_ROTATION_HOUR = 4" not in RAILS:
        errors.append("homepage-rails.ts must flip at 04:00 KST")
    if "SEOUL_ROTATION_HOUR * 60 * 60 * 1000" not in RAILS:
        errors.append("seoulRotationDay must shift by the 04:00 KST hour")
    if "Date.UTC(y, m - 1, d, 19, 0, 0)" not in RAILS:
        errors.append("secondsUntilNextSeoulRotation must target 19:00 UTC (04:00 KST)")
    if '"watches"' not in RAILS or "DAILY_ROTATE_RAILS" not in RAILS:
        errors.append("watches rail must be in the daily rotation set")
    if "isExcludedFromSignatureRail" not in RAILS or 'rail.railId === "luxury"' not in RAILS:
        errors.append("signature clothing rail must still exclude Bicester and Flannels")
    if "22:00" in RAILS or "22 * 60 * 60" in RAILS:
        errors.append("homepage-rails.ts still mentions the old 22:00 KST flip")

    if '"schedule": "0 19 * * *"' not in VERCEL:
        errors.append("vercel.json cron must run /api/home-rotate at 19:00 UTC")
    if '"path": "/api/home-rotate"' not in VERCEL:
        errors.append("vercel.json must keep the /api/home-rotate cron")

    if "04:00 KST" not in FEED:
        errors.append("homepage-feed.ts must key cache by the 04:00 KST rotation day")
    if "rotateHomepageSection" not in DATA:
        errors.append("homepage-data.ts must rotate Bicester and Flannels rows")
    if '"ssense"' not in DATA:
        errors.append("homepage-data.ts must rotate the SSENSE row")
    if "featuredCap" not in RAILS:
        errors.append("HOME_FEATURED must not freeze an entire homepage rail")
    if "04:00 KST" not in ROTATE:
        errors.append("home-rotate route must document the 04:00 KST flip")
    if "data-rotation-day" not in PAGE:
        errors.append("homepage HTML must expose data-rotation-day")
    if "data-rotation-day" not in REFRESH or "seoulRotationDay" not in REFRESH:
        errors.append("home-data refresh must rebuild when the rotation day changes")

    if errors:
        print("homepage rotation guard failed:")
        for err in errors:
            print(f"- {err}")
        return 1
    print("homepage rotation guard ok — rails flip at 04:00 KST")
    return 0


if __name__ == "__main__":
    sys.exit(main())
