#!/usr/bin/env python3
"""Fixed-IP Naver Pay order/review proxy. Secrets stay in /root/briq-npay."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import bcrypt

ROOT = Path("/root/briq-npay")
KST = timezone(timedelta(hours=9))
COUNTED = {"PAYED", "DELIVERING", "DELIVERED", "PURCHASE_DECIDED", "EXCHANGED"}
CACHE_SEC = 8 * 60
HOST = os.environ.get("NPAY_API_HOST", "https://sandbox-api.pay.naver.com/npay/partner").rstrip("/")
# Sandbox orders are inspection tests, not shopper purchases.
PUBLIC_COUNTS = "sandbox-api.pay.naver.com" not in HOST
SCAN_FROM = os.environ.get("NPAY_SCAN_FROM", "2024-01-01T00:00:00.000+09:00")
LISTEN = os.environ.get("NPAY_PROXY_LISTEN", "127.0.0.1")
PORT = int(os.environ.get("NPAY_PROXY_PORT", "8787"))

_lock = threading.Lock()
_token = {"value": "", "exp": 0.0}
_buyers: dict[str, set[str]] = {}
_reviews: dict[str, list[dict]] = {}
_ready = False
_scan_error = ""


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    env_file = ROOT / "production.env" if (ROOT / "production.env").exists() else ROOT / "sandbox.env"
    for line in env_file.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    secret = (ROOT / "proxy.secret").read_text().strip()
    env["PROXY_SECRET"] = secret
    return env


ENV = load_env()


def kst_now() -> datetime:
    return datetime.now(KST)


def parse_kst(value: str) -> datetime:
    return datetime.fromisoformat(value)


def fmt(dt: datetime) -> str:
    return dt.astimezone(KST).strftime("%Y-%m-%dT%H:%M:%S.000+09:00")


def scan_end() -> datetime:
    # Naver rejects a window whose formatted start and end fall in the same second.
    return kst_now() - timedelta(seconds=2)


def window_too_short(start: datetime, end: datetime) -> bool:
    return end <= start or fmt(start) == fmt(end)


def sign(timestamp: str) -> str:
    raw = f"{ENV['NAVERPAY_APP_ID']}_{timestamp}".encode()
    hashed = bcrypt.hashpw(raw, ENV["NAVERPAY_APP_SECRET"].encode())
    return base64.b64encode(hashed).decode()


def request_json(method: str, url: str, headers: dict[str, str], body: bytes | None = None) -> tuple[int, dict, dict]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = json.loads(resp.read().decode() or "{}")
            return resp.status, payload, dict(resp.headers)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"message": "upstream error"}
        return err.code, payload, dict(err.headers)


def access_token(force: bool = False) -> str:
    now = time.time()
    with _lock:
        if not force and _token["value"] and _token["exp"] - now > 30 * 60:
            return _token["value"]
    timestamp = str(int(now * 1000))
    body = urllib.parse.urlencode(
        {
            "client_id": ENV["NAVERPAY_APP_ID"],
            "timestamp": timestamp,
            "grant_type": "client_credentials",
            "client_secret_sign": sign(timestamp),
            "type": "SELF",
        }
    ).encode()
    status, payload, _ = request_json(
        "POST",
        f"{HOST}/v1/oauth2/token",
        {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        body,
    )
    token = str(payload.get("access_token") or "")
    if status != 200 or not token:
        raise RuntimeError(f"token status {status}")
    expires = int(payload.get("expires_in") or 10800)
    with _lock:
        _token["value"] = token
        _token["exp"] = time.time() + expires
    return token


def naver_get(path: str, query: dict[str, str]) -> dict:
    url = f"{HOST}{path}?{urllib.parse.urlencode(query)}"
    for attempt in range(2):
        token = access_token(force=attempt == 1)
        status, payload, headers = request_json(
            "GET",
            url,
            {"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        if status == 401 and attempt == 0:
            continue
        if status == 429:
            time.sleep(1.2)
            continue
        if status != 200:
            raise RuntimeError(f"{path} status {status}")
        remaining = headers.get("GNCP-GW-RateLimit-Remaining") or headers.get("gncp-gw-ratelimit-remaining")
        if remaining is not None:
            try:
                if int(remaining) <= 1:
                    time.sleep(0.4)
            except ValueError:
                pass
        return payload
    raise RuntimeError(f"{path} failed")


def buyer_key(order: dict) -> str:
    raw = str(order.get("ordererNo") or order.get("ordererId") or "").strip()
    if not raw:
        return ""
    return hashlib.sha256(raw.encode()).hexdigest()


def mask_writer(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return "구매자"
    return text[0] + "**"


def https_url(value: str) -> str:
    url = (value or "").strip()
    return url if url.startswith("https://") else ""


def scan_orders(start: datetime | None = None) -> dict[str, set[str]]:
    buyers: dict[str, set[str]] = {}
    start = start or parse_kst(SCAN_FROM)
    end = scan_end()
    cursor = start
    while cursor < end:
        window_end = min(cursor + timedelta(hours=24), end)
        if window_too_short(cursor, window_end):
            break
        page = 1
        while True:
            payload = naver_get(
                "/v1/pay-order/mall/product-orders",
                {
                    "from": fmt(cursor),
                    "to": fmt(window_end),
                    "rangeType": "PAYED_DATETIME",
                    "pageSize": "100",
                    "page": str(page),
                },
            )
            data = payload.get("data") or {}
            for row in data.get("contents") or []:
                content = row.get("content") or {}
                product_order = content.get("productOrder") or {}
                order = content.get("order") or {}
                status = str(product_order.get("productOrderStatus") or "")
                product_id = str(product_order.get("productId") or "")
                key = buyer_key(order)
                if status in COUNTED and product_id and key:
                    buyers.setdefault(product_id, set()).add(key)
            pagination = data.get("pagination") or {}
            if not pagination.get("hasNext"):
                break
            page += 1
            time.sleep(0.15)
        cursor = window_end
        time.sleep(0.12)
    return buyers


def scan_reviews(start: datetime | None = None) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    start = start or parse_kst(SCAN_FROM)
    end = scan_end()
    for review_type in ("TEXT", "PHOTOVIDEO"):
        cursor = start
        while cursor < end:
            window_end = min(cursor + timedelta(hours=24), end)
            if window_too_short(cursor, window_end):
                break
            query = {
                "from": fmt(cursor),
                "to": fmt(window_end),
                "reviewClassType": review_type,
                "limitCount": "1000",
            }
            while True:
                payload = naver_get("/v1/pay-order/mall/reviews", query)
                data = payload.get("data") or {}
                for row in data.get("reviews") or []:
                    product_id = str(row.get("productId") or "")
                    if not product_id:
                        continue
                    photos = []
                    for photo in row.get("photoResponseContents") or []:
                        url = https_url(str(photo.get("photoUrl") or ""))
                        if url:
                            photos.append(url)
                    grouped.setdefault(product_id, []).append(
                        {
                            "id": str(row.get("purchaseReviewId") or ""),
                            "score": int(row.get("purchaseReviewScore") or 0),
                            "content": str(row.get("reviewContent") or ""),
                            "createdAt": str(row.get("createYmdt") or ""),
                            "option": str(row.get("productOption") or ""),
                            "writer": mask_writer(str(row.get("writerId") or "")),
                            "photos": photos,
                        }
                    )
                more = data.get("more") or {}
                if not more.get("moreFrom") or not more.get("moreSequence"):
                    break
                query = {
                    "from": str(more["moreFrom"]),
                    "to": fmt(window_end),
                    "reviewClassType": review_type,
                    "limitCount": "1000",
                    "moreSequence": str(more["moreSequence"]),
                }
                time.sleep(0.12)
            cursor = window_end
            time.sleep(0.12)
    for product_id, rows in grouped.items():
        rows.sort(key=lambda item: item.get("createdAt") or "", reverse=True)
        grouped[product_id] = rows[:30]
    return grouped


def merge_reviews(base: dict[str, list[dict]], extra: dict[str, list[dict]]) -> dict[str, list[dict]]:
    merged = {key: list(rows) for key, rows in base.items()}
    for product_id, rows in extra.items():
        seen = {row.get("id") for row in merged.get(product_id, [])}
        bucket = merged.setdefault(product_id, [])
        for row in rows:
            if row.get("id") in seen:
                continue
            bucket.append(row)
            seen.add(row.get("id"))
        bucket.sort(key=lambda item: item.get("createdAt") or "", reverse=True)
        merged[product_id] = bucket[:30]
    return merged


def refresh_loop() -> None:
    global _buyers, _reviews, _ready, _scan_error
    last_full = 0.0
    while True:
        try:
            full = last_full == 0 or time.time() - last_full > 24 * 60 * 60
            start = None if full else kst_now() - timedelta(hours=48)
            buyers = scan_orders(start)
            reviews = scan_reviews(start)
            with _lock:
                if full:
                    _buyers = buyers
                    _reviews = reviews
                    last_full = time.time()
                else:
                    for product_id, keys in buyers.items():
                        _buyers.setdefault(product_id, set()).update(keys)
                    _reviews = merge_reviews(_reviews, reviews)
                _ready = True
                _scan_error = ""
        except Exception as err:
            with _lock:
                _scan_error = type(err).__name__
        time.sleep(CACHE_SEC)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/health":
            with _lock:
                self._send(200, {"ok": True, "ready": _ready, "error": _scan_error})
            return
        if parsed.path not in ("/product", "/summary"):
            self._send(404, {"error": "not found"})
            return
        auth = self.headers.get("Authorization") or ""
        if auth != f"Bearer {ENV['PROXY_SECRET']}":
            self._send(401, {"error": "unauthorized"})
            return
        if parsed.path == "/summary":
            self._send(200, self._summary_payload())
            return
        query = urllib.parse.parse_qs(parsed.query)
        product_id = (query.get("productId") or [""])[0].strip()
        naver_id = (query.get("naverProductId") or [""])[0].strip()
        if not product_id and not naver_id:
            self._send(400, {"error": "productId required"})
            return
        keys = [key for key in (naver_id, product_id) if key]
        with _lock:
            buyers: set[str] = set()
            reviews: list[dict] = []
            for key in keys:
                buyers |= _buyers.get(key, set())
                reviews.extend(_reviews.get(key, []))
            seen = set()
            unique_reviews = []
            for row in reviews:
                rid = row.get("id")
                if rid in seen:
                    continue
                seen.add(rid)
                unique_reviews.append(row)
            unique_reviews.sort(key=lambda item: item.get("createdAt") or "", reverse=True)
            self._send(
                200,
                {
                    "ready": _ready,
                    "buyerCount": len(buyers) if PUBLIC_COUNTS else 0,
                    "reviewCount": len(unique_reviews) if PUBLIC_COUNTS else 0,
                    "reviews": unique_reviews[:20] if PUBLIC_COUNTS else [],
                },
            )

    def _summary_payload(self) -> dict:
        with _lock:
            keys = set(_buyers) | set(_reviews)
            products = {}
            if PUBLIC_COUNTS:
                for key in keys:
                    buyer_count = len(_buyers.get(key, set()))
                    review_count = len(_reviews.get(key, []))
                    if buyer_count or review_count:
                        products[key] = {
                            "buyerCount": buyer_count,
                            "reviewCount": review_count,
                        }
            return {"ready": _ready, "products": products}


def main() -> None:
    thread = threading.Thread(target=refresh_loop, daemon=True)
    thread.start()
    server = ThreadingHTTPServer((LISTEN, PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
