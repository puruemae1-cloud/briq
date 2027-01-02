#!/usr/bin/env python3
"""Fail when the storefront still depends on next/font/google.

Google Fonts sometimes answers css2 with extensionless /l/font?kit=&skey=
URLs. Next.js 16.2 Turbopack then splits the query at '&' and the build or
dev render dies with:

  next/font/google queries have exactly one entry
  Can't resolve '@vercel/turbopack-next/internal/font/google/font'

Self-hosted OFL files in src/fonts keep Fraunces, Nanum Myeongjo, and Outfit
without that network lookup.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / "src" / "app" / "layout.tsx"
FONT_DIR = ROOT / "src" / "fonts"

REQUIRED_FONTS = (
    "fraunces-latin.woff2",
    "outfit-latin.woff2",
    "nanum-myeongjo-400.woff2",
    "nanum-myeongjo-700.woff2",
    "nanum-myeongjo-800.woff2",
)
REQUIRED_LICENSES = (
    "OFL-Fraunces.txt",
    "OFL-Outfit.txt",
    "OFL-NanumMyeongjo.txt",
)
SKIP_DIRS = {
    ".git",
    "node_modules",
    ".next",
    "catalog-dist",
    "mobile/node_modules",
    "public",
}
TEXT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}


def iter_source_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(rel == skip or rel.startswith(f"{skip}/") for skip in SKIP_DIRS):
            continue
        files.append(path)
    return files


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fail", action="store_true")
    args = parser.parse_args()
    errors: list[str] = []

    if not LAYOUT.is_file():
        errors.append("src/app/layout.tsx is missing")
    else:
        layout = LAYOUT.read_text(encoding="utf-8")
        if 'from "next/font/google"' in layout or "from 'next/font/google'" in layout:
            errors.append("src/app/layout.tsx still imports next/font/google")
        if "next/font/local" not in layout:
            errors.append("src/app/layout.tsx must load fonts with next/font/local")
        for needle in (
            "--font-display",
            "--font-classic",
            "--font-body",
            "fraunces-latin.woff2",
            "outfit-latin.woff2",
            "nanum-myeongjo-400.woff2",
            "nanum-myeongjo-700.woff2",
            "nanum-myeongjo-800.woff2",
            "preload: false",
        ):
            if needle not in layout:
                errors.append(f"src/app/layout.tsx is missing {needle}")

    for path in iter_source_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        if 'from "next/font/google"' in text or "from 'next/font/google'" in text:
            errors.append(f"{path.relative_to(ROOT).as_posix()} imports next/font/google")

    for name in REQUIRED_FONTS:
        path = FONT_DIR / name
        if not path.is_file():
            errors.append(f"missing self-hosted font {path.relative_to(ROOT).as_posix()}")
            continue
        header = path.read_bytes()[:4]
        if header != b"wOF2":
            errors.append(f"{path.relative_to(ROOT).as_posix()} is not a WOFF2 file")
        if path.stat().st_size < 10_000:
            errors.append(f"{path.relative_to(ROOT).as_posix()} is too small to be a real font")

    for name in REQUIRED_LICENSES:
        path = FONT_DIR / name
        if not path.is_file():
            errors.append(f"missing OFL license {path.relative_to(ROOT).as_posix()}")
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "SIL OPEN FONT LICENSE" not in text.upper() and "SIL Open Font License" not in text:
            errors.append(f"{path.relative_to(ROOT).as_posix()} is not an OFL license")

    if errors:
        print("local font guard failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1 if args.fail else 0

    print("ok: Fraunces, Nanum Myeongjo, and Outfit are self-hosted; next/font/google is unused")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
