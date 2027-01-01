#!/usr/bin/env python3
"""Publish new/changed PDP photos to the public product Blob store.

`BLOB_READ_WRITE_TOKEN` is the private Q&A/presence store and must never be
used here. Product photos use `PRODUCT_BLOB_READ_WRITE_TOKEN` only.

The shop resolves photos from one origin, not a per-file manifest:
  src/data/product-blob-origin.json  { "origin": "https://<store>.public.blob.vercel-storage.com" }

Object path matches the catalogue path, e.g. products/ps-pdp/<sku>/1.jpg.
Until the public token is set, callers keep publishing to the product-images tag.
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
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
ORIGIN_PATH = ROOT / "src/data/product-blob-origin.json"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif", ".mp4", ".webm"}
TAG = "product-images"


class PrivateBlobStoreError(RuntimeError):
    """The configured store rejects public product-image URLs."""


def blob_token() -> str:
    return (os.environ.get("PRODUCT_BLOB_READ_WRITE_TOKEN") or "").strip()


def blob_enabled() -> bool:
    return bool(blob_token())


def load_origin() -> str:
    env = (os.environ.get("NEXT_PUBLIC_PRODUCT_BLOB_ORIGIN") or "").strip().rstrip("/")
    if env:
        return env
    if not ORIGIN_PATH.is_file():
        return ""
    try:
        data = json.loads(ORIGIN_PATH.read_text(encoding="utf-8"))
    except Exception:
        return ""
    return str(data.get("origin") or "").strip().rstrip("/")


def save_origin(origin: str) -> None:
    origin = origin.strip().rstrip("/")
    if not origin.startswith("https://"):
        return
    current = ""
    if ORIGIN_PATH.is_file():
        try:
            current = str(json.loads(ORIGIN_PATH.read_text(encoding="utf-8")).get("origin") or "")
        except Exception:
            current = ""
    if current.rstrip("/") == origin:
        return
    payload = {
        "origin": origin,
        "updatedAt": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
    }
    ORIGIN_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"product blob origin → {origin}", flush=True)


def origin_from_blob_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        return ""
    return f"https://{parsed.netloc}"


def web_path_for(file: Path) -> str | None:
    try:
        rel = file.resolve().relative_to((ROOT / "public").resolve())
    except ValueError:
        return None
    return "/" + rel.as_posix()


def blob_public_url(web_path: str, origin: str | None = None) -> str:
    base = (origin if origin is not None else load_origin()).rstrip("/")
    if not base or not web_path.startswith("/"):
        return ""
    encoded = "/".join(
        urllib.parse.quote(seg, safe="") if seg else "" for seg in web_path.split("/")
    )
    return base + encoded


def bump_origin_version() -> None:
    origin = load_origin()
    if not origin:
        return
    payload = {
        "origin": origin,
        "updatedAt": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
    }
    ORIGIN_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def blob_has(web_path: str) -> bool:
    url = blob_public_url(web_path)
    if not url:
        return False
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def published_web_paths() -> set[str]:
    """No per-file list. Callers that need existence should use blob_has()."""
    return set()


def _store_id(token: str) -> str:
    parts = token.split("_")
    return parts[3] if len(parts) > 3 else ""


def _put_blob(pathname: str, body: bytes, content_type: str, *, access: str = "public") -> str:
    token = blob_token()
    if not token:
        raise RuntimeError("PRODUCT_BLOB_READ_WRITE_TOKEN is not set")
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
                "PRODUCT_BLOB_READ_WRITE_TOKEN points at a private Blob store. "
                "Product photos need a public store so browsers can load them. "
                f"Detail: {detail}"
            ) from e
        raise RuntimeError(f"Blob upload failed ({e.code}) for {pathname}: {detail}") from e
    url = str(payload.get("url") or "")
    if not url.startswith("https://"):
        raise RuntimeError(f"Blob upload returned no url for {pathname}: {payload!r}")
    save_origin(origin_from_blob_url(url))
    return url


def upload_file(path: Path) -> str | None:
    web = web_path_for(path)
    if not web or path.suffix.lower() not in IMAGE_SUFFIXES:
        return None
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    url = _put_blob(web.lstrip("/"), path.read_bytes(), content_type)
    print(f"blob {web} → {url}", flush=True)
    return url


def git_blob_sha(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tag_blob_shas(brand_dir: str) -> dict[str, str]:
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


def upload_tree(src: Path, *, only: list[str] | None = None) -> int:
    """Upload image files that are new or changed versus the product-images tag."""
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
            if upload_file(file):
                uploaded += 1
    if uploaded:
        bump_origin_version()
    return uploaded
