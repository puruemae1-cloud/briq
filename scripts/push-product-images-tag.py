#!/usr/bin/env python3
"""Push local PDP image trees onto the `product-images` git tag.

Used by weekly brand syncs so Vercel (raw.githubusercontent.com rewrite)
serves new / updated product photos without bloating `main`.

  python3 scripts/push-product-images-tag.py --dirs bs-pdp ps-pdp lu-pdp

Commits and force-pushes one brand directory at a time so large multi-brand
updates do not trip GitHub HTTP 500 limits.

Exits 0 when there is nothing to do. Never leaves a dirty worktree behind.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = "product-images"


def run(
    cmd: list[str],
    cwd: Path | None = None,
    check: bool = True,
    timeout: int | None = None,
) -> subprocess.CompletedProcess:
    print("+", " ".join(cmd), flush=True)
    try:
        return subprocess.run(
            cmd, cwd=str(cwd or ROOT), check=check, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        print(f"ERROR: timed out after {timeout}s: {' '.join(cmd)}", flush=True)
        return subprocess.CompletedProcess(cmd, returncode=124)


def ensure_git_identity(cwd: Path) -> None:
    run(
        ["git", "config", "user.name", "briq-bot"],
        cwd=cwd,
        check=False,
    )
    run(
        ["git", "config", "user.email", "briq-bot@users.noreply.github.com"],
        cwd=cwd,
        check=False,
    )


def add_worktree(tmp: Path, *, sparse_paths: list[str] | None = None) -> bool:
    """Check out the product-images tag into a temp worktree.

    When ``sparse_paths`` is set (e.g. ``["public/banners"]``), only those
    trees are materialized — ~600 files instead of 128k+ product PDP paths.
    """
    if sparse_paths:
        added = run(
            ["git", "worktree", "add", "--detach", "--no-checkout", str(tmp), TAG],
            check=False,
        )
        if added.returncode != 0:
            return False
        # --no-cone is much faster for many specific SKU folders
        run(["git", "sparse-checkout", "init", "--no-cone"], cwd=tmp, check=False)
        run(["git", "sparse-checkout", "set", *sparse_paths], cwd=tmp, check=False)
        # Tag tip grows as we push; sparse checkout alone can still exceed 3m.
        checkout = run(["git", "checkout", TAG], cwd=tmp, check=False, timeout=600)
        return checkout.returncode == 0

    added = run(["git", "worktree", "add", "--detach", str(tmp), TAG], check=False)
    return added.returncode == 0


def sync_banners(tmp: Path, src: Path) -> bool:
    """Merge the local banner tree onto the tag.

    A replace (`rmtree` + copy) dropped live Flannels/Bicester files whenever
    main's `public/banners` lagged the tag. Overlay local files and keep any
    tag-only assets that main has not restored yet.
    """
    dest = tmp / "public" / "banners"
    dest.mkdir(parents=True, exist_ok=True)

    def _ignore(dirpath: str, names: list[str]) -> set[str]:
        # Source download cache — not needed on CDN
        if Path(dirpath).name == "banners" and "_cache" in names:
            return {"_cache"}
        return set()

    for root, dirs, files in os.walk(src):
        ignored = _ignore(root, dirs + files)
        dirs[:] = [name for name in dirs if name not in ignored]
        rel = Path(root).relative_to(src)
        target_dir = dest / rel
        target_dir.mkdir(parents=True, exist_ok=True)
        for name in files:
            if name in ignored:
                continue
            shutil.copy2(Path(root) / name, target_dir / name)
    run(["git", "add", "-f", "public/banners"], cwd=tmp)
    status = subprocess.run(
        ["git", "status", "--porcelain", "--", "public/banners"],
        cwd=str(tmp),
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return bool(status)


def sync_brand(
    tmp: Path,
    name: str,
    src: Path,
    *,
    merge: bool = False,
    only: list[str] | None = None,
) -> bool:
    """Copy one brand tree into the worktree and stage it. Returns True if dirty.

    merge=True replaces only colour (or SKU) subfolders present locally, so
    sibling colourways already on the tag are preserved. Use this when the
    local tree is a partial redownload (e.g. pale Arc'teryx colourways only).
    only= limits the copy to those product-id folder names (flat SKU trees
    like ch-pdp/<sku>/1.jpg).
    """
    dest = tmp / "public" / "products" / name
    dest.mkdir(parents=True, exist_ok=True)
    if only:
        copied = 0
        for sku in only:
            child = src / sku
            if not child.is_dir():
                print(f"skip missing {child}", flush=True)
                continue
            target = dest / sku
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(child, target)
            copied += 1
            run(["git", "add", "-f", f"public/products/{name}/{sku}"], cwd=tmp)
        print(f"copied {copied}/{len(only)} ids → public/products/{name}", flush=True)
        status = subprocess.run(
            ["git", "status", "--porcelain", "--", f"public/products/{name}"],
            cwd=str(tmp),
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        return bool(status)
    if merge:
        for pid_dir in src.iterdir():
            if not pid_dir.is_dir():
                continue
            for colour_dir in pid_dir.iterdir():
                if not colour_dir.is_dir():
                    continue
                target = dest / pid_dir.name / colour_dir.name
                if target.exists():
                    shutil.rmtree(target)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(colour_dir, target)
    else:
        for child in src.iterdir():
            target = dest / child.name
            if child.is_dir():
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(child, target)
            elif child.is_file() and child.suffix.lower() in {
                ".jpg",
                ".jpeg",
                ".png",
                ".webp",
                ".avif",
            }:
                # Flat listing thumbs (e.g. public/products/cw/*.jpg)
                shutil.copy2(child, target)
    run(["git", "add", "-f", f"public/products/{name}"], cwd=tmp)
    status = subprocess.run(
        ["git", "status", "--porcelain", "--", f"public/products/{name}"],
        cwd=str(tmp),
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return bool(status)


def commit_head(tmp: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(tmp),
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def sync_local_tag() -> bool:
    """Point the local tag at the remote tip, fetching only objects it lacks."""
    tip = subprocess.run(
        ["git", "ls-remote", "origin", f"refs/tags/{TAG}"],
        cwd=str(ROOT),
        check=False,
        capture_output=True,
        text=True,
    ).stdout.split()
    if not tip:
        return False
    have = subprocess.run(
        ["git", "cat-file", "-e", f"{tip[0]}^{{commit}}"],
        cwd=str(ROOT),
        capture_output=True,
    )
    if have.returncode != 0:
        has_local = subprocess.run(
            ["git", "rev-parse", "--verify", "-q", TAG],
            cwd=str(ROOT),
            capture_output=True,
        ).returncode == 0
        # A first fetch downloads the whole image tree (~30 min on CI runners);
        # later ones only bring what other brand syncs pushed since. Only a
        # first fetch on a slow local link gets capped.
        timeout = None if has_local or os.environ.get("CI") else 120
        fetched = run(
            ["git", "fetch", "--no-tags", "origin", f"refs/tags/{TAG}"],
            check=False,
            timeout=timeout,
        )
        if fetched.returncode != 0:
            return False
    run(["git", "update-ref", f"refs/tags/{TAG}", tip[0]])
    return True


def remote_tag_rev() -> str:
    sync_local_tag()
    show = subprocess.run(
        ["git", "rev-parse", TAG],
        cwd=str(ROOT),
        check=False,
        capture_output=True,
        text=True,
    )
    return show.stdout.strip() if show.returncode == 0 else ""


def reset_worktree_to_remote_tag(tmp: Path) -> None:
    """Re-base the tag worktree on the latest remote tag after a concurrent push."""
    rev = remote_tag_rev()
    if rev:
        run(["git", "reset", "--hard", rev], cwd=tmp)


def squash_tag(rev: str, cwd: Path = ROOT) -> str:
    """Point the tag at a parentless commit holding ``rev``'s tree.

    Chained image commits made every full-history checkout download all past
    image versions (checkout went from seconds to over an hour). Nothing reads
    the tag's history, and the push still only sends blobs the remote tip lacks.
    """
    tree = subprocess.run(
        ["git", "rev-parse", f"{rev}^{{tree}}"],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    env = os.environ.copy()
    for role in ("AUTHOR", "COMMITTER"):
        env.setdefault(f"GIT_{role}_NAME", "briq-bot")
        env.setdefault(f"GIT_{role}_EMAIL", "briq-bot@users.noreply.github.com")
    snap = subprocess.run(
        ["git", "commit-tree", tree, "-m", "chore: product-images snapshot"],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout.strip()
    run(["git", "update-ref", f"refs/tags/{TAG}", snap], cwd=cwd)
    return snap


def lease_flag(expect: str | None) -> str:
    # Snapshots are parentless, so every tag push is a force push; the lease
    # stops one brand's push from dropping images another brand pushed after
    # our fetch. A bare -f here wiped ~7,500 images on 2026-09-29.
    if not expect:
        raise SystemExit(f"refusing to force-push {TAG} without a lease")
    return f"--force-with-lease=refs/tags/{TAG}:{expect}"


def push_tag_ref(expect: str | None = None) -> bool:
    """Force-push the local product-images tag from the main repo."""
    pushed = run(
        [
            "git",
            "-c",
            "http.postBuffer=1048576000",
            "-c",
            "http.version=HTTP/1.1",
            "push",
            lease_flag(expect),
            "origin",
            f"refs/tags/{TAG}",
        ],
        check=False,
        timeout=1800,
    )
    return pushed.returncode == 0


def push_only_ids_fast_import(
    src_roots: list[tuple[str, Path]],
    only_ids: list[str],
    *,
    skip_purge: bool,
) -> int:
    """Update product-images via git fast-import — no worktree checkout.

    Full sparse checkouts of this tag now hang (tree is huge). fast-import
    applies file adds on top of the current tag tip without materializing it.
    """
    import time

    # Collect (repo_path, file on disk)
    files: list[tuple[str, Path]] = []
    brands: list[str] = []
    for name, src in src_roots:
        if name == "banners":
            continue
        brands.append(name)
        for sku in only_ids:
            sku_dir = src / sku
            if not sku_dir.is_dir():
                print(f"skip missing {sku_dir}", flush=True)
                continue
            for f in sorted(sku_dir.rglob("*")):
                if not f.is_file():
                    continue
                if f.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".avif", ".mp4", ".webm"}:
                    continue
                rel = f"public/products/{name}/{sku}/{f.relative_to(sku_dir).as_posix()}"
                files.append((rel, f))

    if not files:
        print("No image changes on product-images tag.", flush=True)
        return 0

    brand_label = ",".join(brands) or "products"
    for attempt in range(5):
        parent = subprocess.run(
            ["git", "rev-parse", TAG],
            cwd=str(ROOT),
            check=False,
            capture_output=True,
            text=True,
        )
        if parent.returncode != 0 or not parent.stdout.strip():
            print(f"ERROR: local tag {TAG} missing — cannot fast-import.", flush=True)
            return 1
        parent_rev = parent.stdout.strip()
        rc = fast_import_onto(parent_rev, files, brand_label, int(time.time()))
        if rc != 0:
            return rc
        if push_tag_ref(expect=parent_rev):
            break
        print(
            f"WARN: product-images tag moved or push failed "
            f"(attempt {attempt + 1}/5) — rebuilding on the remote tip",
            flush=True,
        )
        if not sync_local_tag():
            print("ERROR: could not re-sync the product-images tag.", flush=True)
            return 1
        time.sleep(10 * (attempt + 1))
    else:
        print("ERROR: failed to push product-images tag.", flush=True)
        return 1
    print(f"product-images tag updated ({brand_label}).", flush=True)
    update_product_images_manifest()
    if not skip_purge:
        # Only the pushed files can be stale; a whole-brand purge outlasts CI.
        purge_jsdelivr(brands, paths=[rel for rel, _path in files])
    return 0


def fast_import_onto(
    parent_rev: str, files: list[tuple[str, Path]], brand_label: str, ts: int
) -> int:
    """Commit ``files`` onto ``parent_rev`` as a new snapshot of the local tag."""
    msg = f"chore: sync PDP images ({brand_label})\n"
    print(
        f"fast-import {len(files)} file(s) onto {TAG} ({parent_rev[:12]})…",
        flush=True,
    )

    # Stream from disk: whole-brand republishes are GBs and buffering them in
    # memory killed CI runners.
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(
            ["git", "fast-import", "--quiet", "--date-format=raw"],
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stderr=err,
        )
        assert proc.stdin is not None
        out = proc.stdin

        def emit(s: str) -> None:
            out.write(s.encode("utf-8"))

        try:
            emit(f"commit refs/tags/{TAG}\n")
            emit(f"committer briq-bot <briq-bot@users.noreply.github.com> {ts} +0000\n")
            msg_b = msg.encode("utf-8")
            emit(f"data {len(msg_b)}\n")
            out.write(msg_b)
            emit(f"from {parent_rev}\n")
            # Replace each SKU folder wholesale so removed frames disappear.
            seen_sku_dirs: set[str] = set()
            for rel, _path in files:
                # public/products/<brand>/<sku>/...
                parts = rel.split("/")
                if len(parts) >= 4:
                    sku_prefix = "/".join(parts[:4])
                    if sku_prefix not in seen_sku_dirs:
                        seen_sku_dirs.add(sku_prefix)
                        emit(f"D {sku_prefix}\n")
            for rel, path in files:
                data = path.read_bytes()
                emit(f"M 100644 inline {rel}\n")
                emit(f"data {len(data)}\n")
                out.write(data)
                emit("\n")
            emit("done\n")
            out.close()
            rc = proc.wait(timeout=1800)
        except (BrokenPipeError, subprocess.TimeoutExpired) as e:
            proc.kill()
            proc.wait()
            rc = proc.returncode or 1
            print(f"ERROR: fast-import aborted: {e}", flush=True)
        if rc != 0:
            err.seek(0)
            print(
                f"ERROR: fast-import failed ({rc}): "
                f"{err.read().decode('utf-8', errors='replace')[:800]}",
                flush=True,
            )
            return 1

    # Keep the parented commit for --only / fast-import pushes. Squashing to a
    # parentless snapshot made GitHub HTTP 500 on thin-pack negotiation even
    # for a handful of new files (repo is near size quota). Full worktree
    # publishes still call squash_tag() separately where needed.
    new_rev = subprocess.run(
        ["git", "rev-parse", f"refs/tags/{TAG}"],
        cwd=str(ROOT),
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    print(f"local tag {TAG} → {new_rev[:12]}", flush=True)
    return 0


def push_tag(tmp: Path) -> bool:
    """Force-push the product-images tag. True only when remote matches our HEAD."""
    base = subprocess.run(
        ["git", "rev-parse", "--verify", "-q", "HEAD^"],
        cwd=str(tmp),
        capture_output=True,
        text=True,
    ).stdout.strip()
    head = squash_tag(commit_head(tmp), cwd=tmp)
    pushed = run(
        [
            "git",
            "-c",
            "http.postBuffer=524288000",
            "-c",
            "http.version=HTTP/1.1",
            "push",
            lease_flag(base or None),
            "origin",
            f"refs/tags/{TAG}",
        ],
        cwd=tmp,
        check=False,
    )
    if pushed.returncode != 0:
        return False
    return remote_tag_rev() == head


def update_product_images_manifest() -> None:
    """Bump cache-bust token on main after a successful tag push."""
    rev = subprocess.run(
        ["git", "rev-parse", TAG],
        cwd=str(ROOT),
        check=False,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if not rev:
        print("WARN: could not read product-images tag rev — skip manifest", flush=True)
        return
    from datetime import datetime, timezone

    manifest = {
        "publishedAt": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "tagRev": rev[:12],
    }
    path = ROOT / "src/data/product-images-manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {path.name} tagRev={manifest['tagRev']}", flush=True)


def purge_jsdelivr(dirs: list[str], paths: list[str] | None = None) -> None:
    """Invalidate jsDelivr so same-path updates show on the live shop."""
    script = ROOT / "scripts" / "purge-jsdelivr-media.py"
    if not script.is_file():
        print("WARN: purge-jsdelivr-media.py missing — skip CDN purge", flush=True)
        return
    if paths is not None:
        listing = Path(tempfile.mkstemp(prefix="briq-purge-", suffix=".txt")[1])
        listing.write_text("".join(f"{p}\n" for p in paths))
        cmd = [sys.executable, str(script), "--paths-file", str(listing)]
    else:
        cmd = [sys.executable, str(script), "--dirs", *dirs]
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=str(ROOT), check=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--dirs",
        nargs="+",
        required=True,
        help=(
            "Image folder names under public/products (e.g. bs-pdp), "
            "or 'banners' for public/banners"
        ),
    )
    ap.add_argument(
        "--skip-whiten",
        action="store_true",
        help="Skip studio-background whitening before push",
    )
    ap.add_argument(
        "--merge",
        action="store_true",
        help=(
            "Merge colour/SKU subfolders into the tag without replacing "
            "sibling folders under each product id (for partial redownloads)."
        ),
    )
    ap.add_argument(
        "--only",
        nargs="+",
        help="Only copy these product-id folder names under each --dirs tree",
    )
    ap.add_argument(
        "--only-file",
        help="Newline-separated product-id folder names (same as --only)",
    )
    ap.add_argument(
        "--skip-purge",
        action="store_true",
        help="Skip jsDelivr purge (use for batched pushes; purge once at end)",
    )
    args = ap.parse_args()
    only_ids: list[str] = list(args.only or [])
    if args.only_file:
        only_ids.extend(
            line.strip()
            for line in Path(args.only_file).read_text().splitlines()
            if line.strip() and not line.startswith("#")
        )

    src_roots: list[tuple[str, Path]] = []
    for name in args.dirs:
        if name == "banners":
            src = ROOT / "public" / "banners"
        else:
            src = ROOT / "public" / "products" / name
        if src.is_dir() and any(src.iterdir()):
            src_roots.append((name, src))
        else:
            print(f"skip missing/empty {src}", flush=True)

    if not src_roots:
        print("No local image dirs to push.", flush=True)
        return 0

    # Always map light studio mats to Gucci DarkGray before publishing so pale
    # garments stay visible. Required for newly scraped products — do not skip
    # in weekly CI (use --skip-whiten only when images were already greymatted).
    # Banner trees are lifestyle photos — never greymat them.
    # Burberry Scene7 and Gucci DarkGray packshots must stay official bytes.
    skip_greymat = {
        "banners",
        "bb-pdp",
        "gc-pdp",
        "ax-pdp",
        "axa-pdp",
        "axg-pdp",
        "axo-pdp",
        # Lifestyle / story photography — never studio-mat
        "cw-editorial",
        # Bicester blog photos include models and store interiors
        "bo-pdp",
        # Official Barbour UK packshots — keep source bytes
        "ba-pdp",
        # Official Hugo Boss UK packshots — keep source bytes
        "hb-pdp",
        # Prepared Fortnum & Mason JPEGs — keep source bytes
        "fm-pdp",
        # Official Office UK packshots — keep source bytes
        "of-pdp",
        # Official Vivienne Westwood UK sale packshots — keep source bytes
        "vws-pdp",
    }
    product_dirs = [n for n, _ in src_roots if n not in skip_greymat]
    if not args.skip_whiten and product_dirs:
        print(f"Greymatting studio backgrounds → DarkGray: {product_dirs}", flush=True)
        scripts_dir = str(ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        try:
            from studio_greymat import greymat_dirs  # type: ignore
        except ImportError as e:
            print(
                "ERROR: studio greymat requires pillow + numpy + rembg "
                f"(`pip install -r scripts/requirements-images.txt`). "
                f"Import failed: {e}",
                flush=True,
            )
            return 1
        try:
            greymat_dirs(
                product_dirs,
                workers=max(2, min(6, (os.cpu_count() or 4) // 2)),
            )
        except Exception as e:
            print(f"ERROR: studio greymat failed: {e}", flush=True)
            return 1

    if os.environ.get("SKIP_TAG_FETCH", "").strip() in {"1", "true", "yes"}:
        print("SKIP_TAG_FETCH=1 — using local product-images tag", flush=True)
        fetched = True
    else:
        fetched = sync_local_tag()
    if not fetched:
        show = run(["git", "rev-parse", "--verify", TAG], check=False)
        if show.returncode != 0:
            print(
                f"ERROR: tag {TAG} not available — refusing to skip image "
                "publish (catalogue must not go live without PDP files).",
                flush=True,
            )
            return 1

    # New/changed product photos go to Vercel Blob when the token is present so
    # the git tag (already ~99 GB) stops growing. Existing tag URLs keep working.
    # Banners stay on the tag. Without the token, fall back to the tag publish.
    scripts_dir = str(ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from product_blob_store import PrivateBlobStoreError, blob_enabled, upload_tree  # noqa: E402

    product_roots = [(n, s) for n, s in src_roots if n != "banners"]
    banner_roots = [(n, s) for n, s in src_roots if n == "banners"]
    if blob_enabled() and product_roots:
        print(
            "BLOB_READ_WRITE_TOKEN set — publishing new/changed PDP photos to "
            "Vercel Blob (product-images tag left unchanged).",
            flush=True,
        )
        try:
            uploaded = 0
            for name, src in product_roots:
                n = upload_tree(src, only=only_ids or None)
                print(f"blob publish {name}: {n} new/changed file(s)", flush=True)
                uploaded += n
        except PrivateBlobStoreError as e:
            print(f"WARN: {e}", flush=True)
            print(
                "WARN: falling back to the product-images git tag so the shop "
                "keeps serving photos. Create a public Blob store to stop repo growth.",
                flush=True,
            )
        else:
            if banner_roots:
                src_roots = banner_roots
            else:
                if uploaded:
                    print(f"Blob publish complete ({uploaded} file(s)).", flush=True)
                else:
                    print("No new/changed PDP photos to upload.", flush=True)
                return 0
    elif product_roots:
        print(
            "WARN: BLOB_READ_WRITE_TOKEN is not set — publishing PDP photos to "
            "the product-images git tag. Add the secret to GitHub Actions to "
            "stop repository growth.",
            flush=True,
        )

    # SKU-batched pushes: avoid worktree checkout (hangs on huge tag tip).
    banner_only = {n for n, _ in src_roots} == {"banners"}
    if only_ids and not banner_only:
        return push_only_ids_fast_import(
            src_roots, only_ids, skip_purge=args.skip_purge
        )

    tmp = Path(tempfile.mkdtemp(prefix="briq-product-images-"))
    try:
        sparse = ["public/banners"] if banner_only else None
        if sparse is None and src_roots:
            # Partial brand pushes only need that tree on the tag (~hundreds of
            # folders), not the full 128k+ product-images checkout.
            # Anchor with public/banners (tiny, always on the tag) — NOT a full
            # brand tree like mb-pdp, which makes `git checkout` time out.
            # Listing SKU paths in sparse-checkout lets `git add -f` of new
            # brand folders show up even when the brand is new on the tag.
            sparse = ["public/banners"]
            if only_ids:
                # Only materialize the SKU folders we are updating — full
                # al-pdp / gc-pdp checkouts hang for tens of minutes locally.
                for name, _ in src_roots:
                    if name == "banners":
                        continue
                    for oid in only_ids:
                        sparse.append(f"public/products/{name}/{oid}")
            else:
                sparse.extend(
                    f"public/products/{name}" for name, _ in src_roots
                )
        if sparse:
            print(f"Using sparse checkout ({len(sparse)} path(s)).", flush=True)
        if not add_worktree(tmp, sparse_paths=sparse):
            print(
                f"ERROR: could not check out tag {TAG} — abort image tag update.",
                flush=True,
            )
            return 1

        ensure_git_identity(tmp)

        any_pushed = False
        for name, src in src_roots:
            mode = "merge" if args.merge else "replace"
            print(f"=== sync {name} ({mode}) ===", flush=True)
            pushed_dir = False
            for attempt in range(5):
                if name == "banners":
                    changed = sync_banners(tmp, src)
                else:
                    changed = sync_brand(
                        tmp, name, src, merge=args.merge, only=only_ids or None
                    )
                if not changed:
                    print(f"No image changes for {name}.", flush=True)
                    pushed_dir = True
                    break

                run(
                    [
                        "git",
                        "commit",
                        "-m",
                        f"chore: sync PDP images ({name})\n",
                    ],
                    cwd=tmp,
                )
                if push_tag(tmp):
                    any_pushed = True
                    pushed_dir = True
                    print(f"product-images tag updated ({name}).", flush=True)
                    if name == "banners":
                        verify = subprocess.run(
                            [sys.executable, str(ROOT / "scripts" / "verify-banner-cdn.py")],
                            cwd=str(ROOT),
                            check=False,
                        )
                        if verify.returncode != 0:
                            print(
                                "ERROR: banner CDN verify failed after tag push.",
                                flush=True,
                            )
                            return 1
                    break

                print(
                    f"WARN: product-images tag race on {name} "
                    f"(attempt {attempt + 1}/5) — rebasing worktree",
                    flush=True,
                )
                reset_worktree_to_remote_tag(tmp)

            if not pushed_dir:
                print(
                    "ERROR: failed to push product-images tag after retries "
                    "(concurrent weekly sync or tag protection).",
                    flush=True,
                )
                return 1

        if any_pushed:
            update_product_images_manifest()

        if not any_pushed:
            print("No image changes on product-images tag.", flush=True)
            # Still purge when banners were requested — jsDelivr can stay stale
            # even if the tag tree already matched local files.
            if any(name == "banners" for name, _ in src_roots):
                purge_jsdelivr(["banners"])
            return 0

        # Same path on @product-images keeps a stale jsDelivr HIT otherwise
        # (homepage banners looked unchanged after refresh).
        if not args.skip_purge:
            purge_jsdelivr([name for name, _ in src_roots])
        return 0
    finally:
        run(["git", "worktree", "remove", "--force", str(tmp)], check=False)
        run(["git", "worktree", "prune"], check=False)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
