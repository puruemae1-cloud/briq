#!/usr/bin/env python3
"""Publish new/changed PDP photos to Vercel Blob instead of the git tag.

The live shop already reads `BLOB_READ_WRITE_TOKEN` for Q&A and presence.
Until that secret is also available to GitHub Actions, callers keep using
the `product-images` tag and the shop stays on the current GitHub URLs.

Manifest: src/data/product-blob-manifest.json
  { "updatedAt": "...", "urls": { "/products/ps-pdp/sku/1.jpg": "https://..." } }
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "src/data/product-blob-manifest.json"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif", ".mp4", ".webm"}


def blob_token() -> str:
    return (os.environ.get("BLOB_READ_WRITE_TOKEN") or "").strip()


def blob_enabled() -> bool:
    return bool(blob_token())


def load_manifest() -> dict:
    if not MANIFEST.is_file():
        return {"updatedAt": None, "urls": {}, "sha256": {}}
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    data.setdefault("urls", {})
    data.setdefault("sha256", {})
    return data


def save_manifest(data: dict) -> None:
    data["updatedAt"] = (
        datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )
    MANIFEST.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def web_path_for(file: Path) -> str | None:
    try:
        rel = file.resolve().relative_to((ROOT / "public").resolve())
    except ValueError:
        return None
    return "/" + rel.as_posix()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def blob_urls() -> dict[str, str]:
    urls = load_manifest().get("urls") or {}
    return {str(k): str(v) for k, v in urls.items() if k and v}


def published_web_paths() -> set[str]:
    return set(blob_urls())


class PrivateBlobStoreError(RuntimeError):
    """The configured store rejects public product-image URLs."""


def _store_id(token: str) -> str:
    parts = token.split("_")
    return parts[3] if len(parts) > 3 else ""


def _put_blob(pathname: str, body: bytes, content_type: str, *, access: str = "public") -> str:
    token = blob_token()
    if not token:
        raise RuntimeError("BLOB_READ_WRITE_TOKEN is not set")
    # Match @vercel/blob put(): https://vercel.com/api/blob/?pathname=...
    query = urllib.parse.urlencode({"pathname": pathname.lstrip("/")})
    headers = {
        "Authorization": f"Bearer {token}",
        "x-api-version": "13",
        "x-content-type": content_type,
        "x-add-random-suffix": "0",
        "x-allow-overwrite": "1",
        "x-cache-control-max-age": "31536000",
        "x-vercel-blob-access": access,
    }
    store_id = _store_id(token)
    if store_id:
        headers["x-vercel-blob-store-id"] = store_id
    req = urllib.request.Request(
        f"https://vercel.com/api/blob/?{query}",
        data=body,
        method="PUT",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:400]
        if access == "public" and e.code == 400 and "private store" in detail.lower():
            raise PrivateBlobStoreError(
                "BLOB_READ_WRITE_TOKEN points at a private Blob store. "
                "Product photos need a public store so browsers can load them. "
                f"Detail: {detail}"
            ) from e
        raise RuntimeError(f"Blob upload failed ({e.code}) for {pathname}: {detail}") from e
    url = str(payload.get("url") or "")
    if not url.startswith("https://"):
        raise RuntimeError(f"Blob upload returned no url for {pathname}: {payload!r}")
    return url


def upload_file(path: Path, manifest: dict | None = None) -> str | None:
    web = web_path_for(path)
    if not web or path.suffix.lower() not in IMAGE_SUFFIXES:
        return None
    data = manifest if manifest is not None else load_manifest()
    digest = file_sha256(path)
    if data["sha256"].get(web) == digest and data["urls"].get(web):
        return str(data["urls"][web])
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    url = _put_blob(web.lstrip("/"), path.read_bytes(), content_type)
    data["urls"][web] = url
    data["sha256"][web] = digest
    if manifest is None:
        save_manifest(data)
    print(f"blob {web} → {url}", flush=True)
    return url


def git_blob_sha(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tag_blob_shas(brand_dir: str) -> dict[str, str]:
    """Map `/products/<brand>/...` → git blob sha on the product-images tag."""
    prefix = f"public/products/{brand_dir}"
    proc = subprocess.run(
        ["git", "ls-tree", "-r", TAG, prefix],
        cwd=str(ROOT),
        check=False,
        capture_output=True,
        text=True,
    )
    out: dict[str, str] = {}
    if proc.returncode != 0:
        return out
    for line in proc.stdout.splitlines():
        # 100644 blob <sha>\t<path>
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        meta, repo_path = parts
        bits = meta.split()
        if len(bits) < 3:
            continue
        sha = bits[2]
        web = "/" + repo_path[len("public/") :] if repo_path.startswith("public/") else repo_path
        out[web] = sha
    return out


TAG = "product-images"


def upload_tree(src: Path, *, only: list[str] | None = None) -> int:
    """Upload image files that are new or changed versus the product-images tag."""
    manifest = load_manifest()
    uploaded = 0
    brand = src.name
    on_tag = tag_blob_shas(brand)
    roots: list[Path]
    if only:
        roots = [src / sku for sku in only]
    else:
        roots = [src]
    for root in roots:
        if not root.exists():
            continue
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
        for file in files:
            if file.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            web = web_path_for(file) or ""
            if web and on_tag.get(web) == git_blob_sha(file):
                continue
            before_sha = manifest["sha256"].get(web)
            url = upload_file(file, manifest)
            if url and manifest["sha256"].get(web) != before_sha:
                uploaded += 1
    save_manifest(manifest)
    return uploaded
