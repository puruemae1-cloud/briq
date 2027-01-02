#!/usr/bin/env python3
"""Reject hardcoded admin passwords and browser-exposed admin secrets."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".next",
    "catalog-dist",
    "mobile/node_modules",
    "public",
}

SKIP_FILES = {
    "scripts/check-admin-secret.py",
    "tests/admin-secret.test.ts",
}

TEXT_SUFFIXES = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".json",
    ".md",
    ".mdc",
    ".py",
    ".yml",
    ".yaml",
    ".example",
    ".txt",
    ".html",
    ".css",
    ".sh",
}

CLIENT_MARKERS = ('"use client"', "'use client'")

FORBIDDEN_PATTERNS = [
    (
        re.compile(r"NEXT_PUBLIC_ADMIN_PASSWORD"),
        "NEXT_PUBLIC_ADMIN_PASSWORD must not appear; admin secrets stay server-only",
    ),
    (
        re.compile(r"export\s+const\s+ADMIN_PASSWORD\b"),
        "ADMIN_PASSWORD must not be exported into application modules",
    ),
    (
        re.compile(
            r"""(?:ADMIN_PASSWORD|adminPassword)\s*=\s*(?:\([^)]*\)\s*)?(?:\|\|\s*)?['"][^'"]+['"]"""
        ),
        "ADMIN_PASSWORD must not have a hardcoded fallback value",
    ),
    (
        re.compile(
            r"""process\.env\.(?:NEXT_PUBLIC_)?ADMIN_PASSWORD\?\.trim\(\)\s*\|\|\s*['"][^'"]+['"]"""
        ),
        "admin password env reads must not fall back to a source literal",
    ),
]


def iter_files(root: Path):
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if str(rel) in SKIP_FILES:
            continue
        if any(part in SKIP_DIRS or part == "node_modules" for part in rel.parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name != ".env.example":
            continue
        yield path, rel


def check_env_example(path: Path, rel: Path, problems: list[str]) -> None:
    if path.name != ".env.example":
        return
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#") or not stripped:
            continue
        if stripped.startswith("NEXT_PUBLIC_ADMIN_PASSWORD="):
            problems.append(f"{rel}:{i}: NEXT_PUBLIC_ADMIN_PASSWORD is not allowed")
        if stripped.startswith("ADMIN_PASSWORD="):
            value = stripped.split("=", 1)[1].strip().strip('"').strip("'")
            if value:
                problems.append(f"{rel}:{i}: ADMIN_PASSWORD must be empty in .env.example")


def check_client_secret_use(path: Path, rel: Path, text: str, problems: list[str]) -> None:
    if path.suffix.lower() not in {".ts", ".tsx", ".js", ".jsx"}:
        return
    if not any(marker in text[:200] for marker in CLIENT_MARKERS):
        return
    if "process.env.ADMIN_PASSWORD" in text or "process.env.NEXT_PUBLIC_ADMIN_PASSWORD" in text:
        problems.append(f"{rel}: client modules must not read the admin password env var")
    if "x-briq-staff" in text:
        problems.append(f"{rel}: client modules must not send x-briq-staff")
    if "admin-secret" in text:
        problems.append(f"{rel}: client modules must not import admin-secret")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fail", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.root.resolve()

    problems: list[str] = []
    for path, rel in iter_files(root):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        check_env_example(path, rel, problems)
        check_client_secret_use(path, rel, text, problems)
        for pattern, message in FORBIDDEN_PATTERNS:
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                problems.append(f"{rel}:{line}: {message}")

    if problems:
        print("Admin secret guard failed:")
        for item in problems:
            print(f"  {item}")
        return 1 if args.fail else 0

    print("Admin secret guard passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
