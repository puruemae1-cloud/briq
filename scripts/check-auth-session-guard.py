#!/usr/bin/env python3
"""Fail if admin product pages can re-enter the session restore loop."""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fail", action="store_true")
    args = parser.parse_args()
    errors: list[str] = []

    product_qa = read("src/components/ProductQA.tsx")
    if re.search(r"},\s*\[[^\]]*(?<![\w$])user(?![\w$])[^\]]*\]\s*\)", product_qa):
        errors.append("ProductQA effect must not depend on the user object")
    if "useCurrentUser" not in product_qa:
        errors.append("ProductQA must read the current user through useCurrentUser")
    if "s.currentUser()" in product_qa:
        errors.append("ProductQA must not select currentUser() from the store")

    auth = read("src/lib/auth-store.ts")
    seed = read("src/lib/auth-admin-seed.ts")
    if "skipHydration: true" not in auth:
        errors.append("auth persist must skip hydration to avoid SSR mismatch")
    if "if (cleaned !== user) changed = true" not in seed:
        errors.append("admin sanitizing must keep object identity when already clean")
    if "restoreInFlight" not in auth:
        errors.append("restoreAdminSession must collapse overlapping calls")
    if "ADMIN_PASSWORD" in auth:
        errors.append("auth-store must not mention the admin password")
    if "ADMIN_PASSWORD" in seed:
        errors.append("auth seed must not mention the admin password")

    boot = read("src/components/AdminSessionBoot.tsx")
    if "rehydrate" not in boot:
        errors.append("AdminSessionBoot must rehydrate persisted auth after mount")

    for rel in (
        "src/app/error.tsx",
        "src/app/global-error.tsx",
        "src/components/ErrorFallback.tsx",
        "src/components/StaleJsRecovery.tsx",
    ):
        if not (ROOT / rel).exists():
            errors.append(f"missing {rel}")

    fallback = read("src/components/ErrorFallback.tsx")
    if "페이지를 불러오지 못했습니다" not in fallback:
        errors.append("error fallback must use Korean copy")

    recovery = read("src/components/StaleJsRecovery.tsx")
    if "sessionStorage" not in recovery or "location.reload" not in recovery:
        errors.append("stale JS recovery must reload at most once per deployment")
    if "briq-stale-js:" not in recovery:
        errors.append("stale JS recovery must key reloads by deployment")

    layout = read("src/app/layout.tsx")
    if "StaleJsRecovery" not in layout:
        errors.append("root layout must mount StaleJsRecovery")

    if errors:
        for item in errors:
            print(f"auth-session-guard: {item}", file=sys.stderr)
        return 1 if args.fail else 0

    print("auth-session-guard: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
