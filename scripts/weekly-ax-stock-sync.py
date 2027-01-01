#!/usr/bin/env python3
"""Weekly Arc'teryx sync for Briq — outdoor apparel, footwear, accessories/bags.

Designed for cron / GitHub Actions:
  AX_REFRESH_STOCK=1 python3 scripts/weekly-ax-stock-sync.py

Steps:
  1) Refresh PLP feeds (new + removed styles)
  2) Playwright-enrich PDPs with stock refresh (sold-out / restock)
  3) Prune PDP caches + image dirs for styles gone from feed
  4) Rebuild catalogues

Outlet (outlet.arcteryx.com) is not included — separate market.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(script: str, extra: list[str] | None = None) -> None:
    cmd = [sys.executable, "-u", str(ROOT / "scripts" / script), *(extra or [])]
    print(f"→ {' '.join(cmd)}", flush=True)
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["AX_REFRESH_STOCK"] = "1"
    site = Path.home() / "Library/Python/3.9/lib/python/site-packages"
    if site.exists():
        env["PYTHONPATH"] = f"{site}:{env.get('PYTHONPATH', '')}"
    subprocess.check_call(cmd, cwd=str(ROOT), env=env)


def raw_ids(raw_path: Path) -> set[str]:
    if not raw_path.exists():
        return set()
    data = json.loads(raw_path.read_text())
    return {str(p["id"]) for p in data.get("products") or [] if p.get("id")}


def prune_pdp_cache(cache_path: Path, keep: set[str]) -> int:
    if not cache_path.exists():
        return 0
    cache = json.loads(cache_path.read_text())
    before = len(cache)
    pruned = {k: v for k, v in cache.items() if k in keep}
    removed = before - len(pruned)
    if removed:
        cache_path.write_text(json.dumps(pruned, indent=2, ensure_ascii=False) + "\n")
        print(f"  pruned {removed} from {cache_path.name}", flush=True)
    return removed


def prune_image_dirs(img_root: Path, keep: set[str]) -> int:
    if not img_root.exists():
        return 0
    removed = 0
    for d in list(img_root.iterdir()):
        if not d.is_dir():
            continue
        if d.name not in keep:
            shutil.rmtree(d, ignore_errors=True)
            removed += 1
    if removed:
        print(f"  pruned {removed} image dirs under {img_root.name}", flush=True)
    return removed


def prune_line(raw_name: str, cache_name: str, img_name: str) -> None:
    keep = raw_ids(ROOT / "src/data/ax" / raw_name)
    print(f"prune {raw_name}: keep {len(keep)} skus", flush=True)
    prune_pdp_cache(ROOT / "src/data/ax" / cache_name, keep)
    prune_image_dirs(ROOT / "public/products" / img_name, keep)


def main() -> None:
    from weekly_korean_gate import check_new_korean, utc_now_iso

    os.environ["AX_REFRESH_STOCK"] = "1"
    print("AX_REFRESH_STOCK=1 (re-fetch colour×size availability)", flush=True)
    since = utc_now_iso()

    # 1) Feeds — discover new styles / drop discontinued
    for feed in ("scrape-ax-outdoor-apparel.py", "scrape-ax-footwear.py", "scrape-ax-gear.py"):
        try:
            run(feed)
        except subprocess.CalledProcessError:
            # Bloomreach 403s GitHub runner IPs; keep the committed feed so the
            # PDP stock refresh below still runs for existing styles.
            print(f"WARN {feed} unavailable — reusing the committed raw feed", flush=True)

    # 2) PDP enrich — stock + galleries for new; refresh stock for existing
    run("enrich-ax-apparel-playwright.py")
    run("enrich-ax-gear-playwright.py")
    run(
        "enrich-ax-apparel-playwright.py",
        [
            "--raw",
            "src/data/ax/ax-catalog-raw.json",
            "--out",
            "src/data/ax/ax-pdp-cache.json",
            "--img",
            "public/products/ax-pdp",
        ],
    )

    # 3) Prune artefacts for SKUs removed from feed
    prune_line("ax-apparel-raw.json", "ax-apparel-pdp-cache.json", "axa-pdp")
    prune_line("ax-catalog-raw.json", "ax-pdp-cache.json", "ax-pdp")
    prune_line("ax-gear-raw.json", "ax-gear-pdp-cache.json", "axg-pdp")

    # 3b) Backfill colourways present in PDP cache but missing on disk
    # (e.g. Ultima/Mongoose when only Black was downloaded).
    run("repair-ax-missing-colour-images.py")

    # 4) Translate EN→KO then rebuild catalogues
    # Footwear curated seed (covers PDP when gtx is rate-limited / flaky)
    run("seed-ax-footwear-ko.py")
    run("translate-ax-catalog.py")
    run("build-ax-apparel-catalog.py")
    run("build-ax-catalog.py")
    run("build-ax-gear-catalog.py")
    # Ensure gear size charts survive rebuilds / partial image skips.
    run("patch-ax-gear-size-charts.py")
    # Bags PLPs read JSON extracted from the gear catalogue the PDP loads.
    subprocess.check_call(
        ["node", str(ROOT / "scripts" / "export-ax-catalog-json.mjs"), "axGearCatalogProducts"],
        cwd=str(ROOT),
    )
    run("extract-bags-catalogs.py", ["ax"])
    subprocess.check_call(
        [sys.executable, str(ROOT / "scripts" / "check-ax-catalog-parity.py"), "--fail"],
        cwd=str(ROOT),
    )
    # Hard-fail on leftover English in all Arc'teryx PDP copy (apparel, footwear, gear).
    print("Checking Korean copy for all Arc'teryx catalogues…", flush=True)
    subprocess.check_call(
        [
            sys.executable,
            str(ROOT / "scripts" / "check-catalog-korean.py"),
            "--brand",
            "ax",
            "--strict",
            "--fail",
            "--max-ratio",
            "0.40",
        ],
        cwd=str(ROOT),
    )
    check_new_korean("ax", since)

    # 5) Publish any nested colour folders missing from the product-images CDN tag.
    print("Checking Arc'teryx PDP folders on product-images CDN…", flush=True)
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "list-missing-pdp-on-cdn.py"),
            "--dirs",
            "axa-pdp",
            "ax-pdp",
            "axg-pdp",
            "axo-pdp",
            "--nested",
            "--fetch",
            "--write",
            "tmp/ax-missing-on-cdn.txt",
        ],
        cwd=str(ROOT),
        check=False,
    )
    missing = ROOT / "tmp/ax-missing-on-cdn.txt"
    if missing.exists() and missing.stat().st_size > 0:
        subprocess.check_call(
            [
                sys.executable,
                "-u",
                str(ROOT / "scripts" / "push-product-images-tag.py"),
                "--dirs",
                "axa-pdp",
                "ax-pdp",
                "axg-pdp",
                "axo-pdp",
                "--skip-whiten",
                "--merge",
                "--skip-purge",
                "--only-file",
                str(missing),
            ],
            cwd=str(ROOT),
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "verify-catalog-images.py"),
            "--brand",
            "ax",
            "--check-cdn",
        ],
        cwd=str(ROOT),
        check=False,
    )

    # Homepage rails: one brand per category (시그니처 vs 슈즈/악세서리 …).
    subprocess.check_call(
        [
            sys.executable,
            str(ROOT / "scripts" / "refresh-homepage-rail-picks.py"),
            "--fail",
        ],
        cwd=str(ROOT),
    )

    print("Arc'teryx weekly sync complete.", flush=True)


if __name__ == "__main__":
    main()
