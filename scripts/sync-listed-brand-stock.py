#!/usr/bin/env python3
"""Refresh stock, option stock, and GBP/KRW for Briq brands that had no weekly sync.

Blog-sourced Bicester (`bo`) is excluded. Copy is left unchanged; only stock,
sizes already on the PDP, and prices move.

  python3 scripts/sync-listed-brand-stock.py
  python3 scripts/sync-listed-brand-stock.py --brand bm --limit 3 --dry-run
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from curl_cffi import requests as cffi_requests

ROOT = Path(__file__).resolve().parents[1]

JSON_BRANDS = {
    "lv": ROOT / "src/data/lv/lv-catalog.json",
    "ms": ROOT / "src/data/ms/ms-catalog.json",
    "mc": ROOT / "src/data/mc/mc-catalog.json",
    "bm": ROOT / "src/data/bm/bm-catalog.json",
    "ba": ROOT / "src/data/ba/ba-catalog.json",
    "hb": ROOT / "src/data/hb/hb-catalog.json",
    "fm": ROOT / "src/data/fm/fm-catalog.json",
    "of": ROOT / "src/data/of/of-catalog.json",
    "om": ROOT / "src/data/om/om-catalog.json",
    "th": ROOT / "src/data/th/th-catalog.json",
    "td": ROOT / "src/data/td/td-catalog.json",
    "iw": ROOT / "src/data/iw/iw-catalog.json",
    "rx": ROOT / "src/data/rx/rx-catalog.json",
    "pp": ROOT / "src/data/pp/pp-catalog.json",
}
NQ_TS = ROOT / "src/data/nq/nq-catalog.ts"
ALL_BRANDS = [*JSON_BRANDS, "nq"]

SHOPIFY = {"ms", "bm", "nq", "om", "th", "td", "iw", "rx", "pp"}


def session_for(brand: str) -> cffi_requests.Session:
    impersonate = "safari17_0" if brand in {"of", "lv"} else "chrome"
    return cffi_requests.Session(impersonate=impersonate)


def shopify_js_url(source: str) -> str | None:
    src = (source or "").split("?")[0].rstrip("/")
    if "/products/" not in src:
        return None
    return src + ".js"


def fetch_shopify(session: cffi_requests.Session, source: str) -> dict:
    url = shopify_js_url(source)
    if not url:
        raise RuntimeError("no shopify url")
    r = session.get(url, timeout=30)
    if r.status_code == 404:
        raise RuntimeError("http 404")
    if r.status_code != 200:
        raise RuntimeError(f"http {r.status_code}")
    data = r.json()
    variants = []
    for row in data.get("variants") or []:
        price = row.get("price")
        gbp = round(float(price) / 100.0, 2) if price is not None else None
        variants.append(
            {
                "sku": str(row.get("sku") or ""),
                "size": str(row.get("option1") or row.get("title") or ""),
                "inStock": bool(row.get("available")),
                "gbp": gbp,
            }
        )
    gbp = None
    if data.get("price") is not None:
        gbp = round(float(data["price"]) / 100.0, 2)
    elif variants and variants[0].get("gbp") is not None:
        gbp = variants[0]["gbp"]
    return {
        "inStock": bool(data.get("available")),
        "gbp": gbp,
        "variants": variants,
    }


_MC_URLS: dict[str, str] | None = None


def moncler_urls(session: cffi_requests.Session) -> dict[str, str]:
    global _MC_URLS
    if _MC_URLS is not None:
        return _MC_URLS
    xml = session.get("https://www.moncler.com/en-gb/sitemap_0-product.xml", timeout=40).text
    found: dict[str, str] = {}
    for loc in re.findall(r"<loc>(.*?)</loc>", xml):
        code = loc.rstrip("/").rsplit("-", 1)[-1].removesuffix(".html").upper()
        if code:
            found[code] = loc
    _MC_URLS = found
    return found


def moncler_url_for(product: dict, urls: dict[str, str]) -> str | None:
    src = product.get("sourceUrl") or ""
    query = ""
    if "q=" in src:
        query = src.split("q=", 1)[1].split("&", 1)[0].upper()
    for variant in product.get("variants") or []:
        sku = str(variant.get("sku") or "").upper().rstrip("-")
        stem = re.sub(r"UNI$", "", sku)
        if stem in urls:
            return urls[stem]
        if query and stem.startswith(query) and stem in urls:
            return urls[stem]
    if query:
        for code, url in urls.items():
            if code.startswith(query) or query.startswith(code) or query in code:
                return url
    code = str(product.get("productCode") or "").upper()
    if code:
        for key, url in urls.items():
            if key.startswith(code):
                return url
    return None


def parse_schema_offer(html: str) -> tuple[float | None, bool | None]:
    gbp = None
    stock = None
    prices = re.findall(r'"price"\s*:\s*"?([0-9]+(?:\.[0-9]+)?)"?', html)
    if prices:
        gbp = float(prices[0])
    if re.search(r"schema.org/InStock", html):
        stock = True
    elif re.search(r"schema.org/OutOfStock", html):
        stock = False
    return gbp, stock


def fetch_html_offer(session: cffi_requests.Session, url: str) -> dict:
    r = session.get(url, timeout=35, headers={"Accept-Language": "en-GB,en;q=0.9"})
    if r.status_code == 404:
        raise RuntimeError("http 404")
    if r.status_code != 200 or len(r.text) < 2000:
        raise RuntimeError(f"http {r.status_code}")
    gbp, stock = parse_schema_offer(r.text)
    variants = []
    # Hugo Boss / Office expose one schema offer per size when the markup includes sku.
    for block in re.findall(r"\{[^{}]*schema.org/(?:InStock|OutOfStock)[^{}]*\}", r.text):
        sku_m = re.search(r'"sku"\s*:\s*"([^"]+)"', block)
        size_m = re.search(r'"size"\s*:\s*"([^"]+)"', block)
        price_m = re.search(r'"price"\s*:\s*"?([0-9]+(?:\.[0-9]+)?)"?', block)
        variants.append(
            {
                "sku": sku_m.group(1) if sku_m else "",
                "size": size_m.group(1) if size_m else "",
                "inStock": "InStock" in block,
                "gbp": float(price_m.group(1)) if price_m else gbp,
            }
        )
    if stock is None and variants:
        stock = any(v["inStock"] for v in variants)
    if gbp is None and variants:
        gbp = next((v["gbp"] for v in variants if v.get("gbp")), None)
    if gbp is None or stock is None:
        raise RuntimeError("no price/stock")
    return {"inStock": stock, "gbp": gbp, "variants": variants}


def fetch_barbour(session: cffi_requests.Session, product: dict) -> dict:
    sku = str(product.get("sku") or product.get("productCode") or "")
    url = (
        "https://www.barbour.com/on/demandware.store/Sites-barbour-gb-Site/en_GB/"
        f"Product-Variation?pid={sku}&quantity=1"
    )
    r = session.get(
        url,
        timeout=35,
        headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"},
    )
    if r.status_code != 200:
        raise RuntimeError(f"http {r.status_code}")
    raw = r.json().get("product") or {}
    sales = ((raw.get("price") or {}).get("sales") or {})
    gbp = sales.get("value")
    if gbp is None:
        raise RuntimeError("missing price")
    variants = []
    for attr in raw.get("variationAttributes") or []:
        if attr.get("attributeId") != "size":
            continue
        for val in attr.get("values") or []:
            label = str(val.get("displayValue") or val.get("id") or "").strip()
            if label:
                variants.append(
                    {
                        "sku": "",
                        "size": label,
                        "inStock": bool(val.get("selectable")),
                        "gbp": float(gbp),
                    }
                )
    stock = bool(raw.get("available"))
    if variants:
        stock = any(v["inStock"] for v in variants)
    return {"inStock": stock, "gbp": float(gbp), "variants": variants}


def fetch_fortnum(session: cffi_requests.Session, product: dict) -> dict:
    src = product.get("sourceUrl") or ""
    key = urlparse(src).path.rstrip("/").rsplit("/", 1)[-1]
    if not key:
        raise RuntimeError("no url key")
    query = """
    query($url_keys:[String], $pageSize:Int!){
      products(filter:{url_key:{in:$url_keys}}, pageSize:$pageSize){
        items{ sku sold_out stock{ is_in_stock }
          price_range{ maximum_price{ final_price{ value } } } }
      }
    }
    """
    r = session.post(
        "https://www.fortnumandmason.com/graphql",
        json={"query": query, "variables": {"url_keys": [key], "pageSize": 3}},
        timeout=30,
        headers={"Content-Type": "application/json"},
    )
    if r.status_code != 200:
        raise RuntimeError(f"http {r.status_code}")
    items = (((r.json().get("data") or {}).get("products") or {}).get("items") or [])
    if not items:
        raise RuntimeError("http 404")
    item = items[0]
    gbp = (
        (((item.get("price_range") or {}).get("maximum_price") or {}).get("final_price") or {}).get(
            "value"
        )
    )
    stock = bool((item.get("stock") or {}).get("is_in_stock")) and not item.get("sold_out")
    if gbp is None:
        raise RuntimeError("missing price")
    return {"inStock": stock, "gbp": float(gbp), "variants": []}


def fetch_lv(product: dict) -> dict:
    from playwright.sync_api import sync_playwright

    url = product.get("sourceUrl") or ""
    if not url:
        raise RuntimeError("no-url")
    with sync_playwright() as p:
        browser = p.webkit.launch(headless=True)
        try:
            page = browser.new_page(locale="en-GB")
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
            status = resp.status if resp else 0
            try:
                page.wait_for_selector("text=£", timeout=15000)
            except Exception:
                page.wait_for_timeout(4000)
            html = page.content()
        finally:
            browser.close()
    if status == 404:
        raise RuntimeError("http 404")
    gbp, stock = parse_schema_offer(html)
    if gbp is None:
        prices = re.findall(r"£\s*([0-9][0-9,]*(?:\.[0-9]{2})?)", html)
        if prices:
            gbp = float(prices[0].replace(",", ""))
    if stock is None:
        stock = "Out of stock" not in html and gbp is not None
    if gbp is None:
        raise RuntimeError(f"lv http {status}")
    return {"inStock": bool(stock), "gbp": float(gbp), "variants": []}


def apply_live(product: dict, live: dict) -> dict[str, int]:
    stats = {"price": 0, "stock": 0, "size": 0}
    gbp = live.get("gbp")
    old = float(product.get("gbpPrice") or 0)
    if isinstance(gbp, (int, float)) and gbp > 0 and (old <= 0 or abs(old - float(gbp)) >= 0.009):
        ratio = (float(gbp) / old) if old > 0 else None
        product["gbpPrice"] = float(gbp)
        if ratio and product.get("price"):
            product["price"] = int(round(float(product["price"]) * ratio / 1000.0) * 1000)
        for variant in product.get("variants") or []:
            variant["gbpPrice"] = float(gbp)
            if ratio and variant.get("price"):
                variant["price"] = int(round(float(variant["price"]) * ratio / 1000.0) * 1000)
        stats["price"] = 1

    live_vars = live.get("variants") or []
    by_sku = {str(v.get("sku") or ""): v for v in live_vars if v.get("sku")}
    by_size = {str(v.get("size") or "").strip().lower(): v for v in live_vars if v.get("size")}
    changed_size = False
    for variant in product.get("variants") or []:
        hit = by_sku.get(str(variant.get("sku") or ""))
        if not hit:
            hit = by_size.get(str(variant.get("size") or "").strip().lower())
        if not hit and len(live_vars) == 1 and len(product.get("variants") or []) == 1:
            hit = live_vars[0]
        if not hit:
            continue
        want = bool(hit.get("inStock"))
        if bool(variant.get("inStock")) != want:
            variant["inStock"] = want
            changed_size = True
    if changed_size:
        stats["size"] = 1

    if product.get("variants"):
        want_product = any(bool(v.get("inStock")) for v in product["variants"])
    else:
        want_product = bool(live.get("inStock"))
    if bool(product.get("inStock", True)) != want_product:
        stats["stock"] = 1
    product["inStock"] = want_product
    return stats


def mark_oos(product: dict) -> None:
    product["inStock"] = False
    for variant in product.get("variants") or []:
        variant["inStock"] = False


def load_nq() -> list[dict]:
    """Read the fields the stock sync needs from the hand-authored TS catalogue."""
    text = NQ_TS.read_text()
    products: list[dict] = []
    starts = [m.start() for m in re.finditer(r'\n  \{\n    id: "nq-', text)]
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else text.find("\n];", start)
        block = text[start:end]
        pid = re.search(r'id: "(nq-[^"]+)"', block)
        src = re.search(r'\n    sourceUrl: "([^"]+)"', block)
        price = re.search(r"\n    price: ([0-9]+)", block)
        gbp = re.search(r"\n    gbpPrice: ([0-9.]+)", block)
        stock = re.search(r"\n    inStock: (true|false)", block)
        variants = []
        for vm in re.finditer(
            r'sku: "([^"]+)"[\s\S]{0,240}?gbpPrice: ([0-9.]+)[\s\S]{0,80}?price: ([0-9]+)[\s\S]{0,1200}?inStock: (true|false)',
            block,
        ):
            variants.append(
                {
                    "sku": vm.group(1),
                    "gbpPrice": float(vm.group(2)),
                    "price": int(vm.group(3)),
                    "inStock": vm.group(4) == "true",
                    "size": "",
                }
            )
        if not pid or not src:
            continue
        products.append(
            {
                "id": pid.group(1),
                "sourceUrl": src.group(1),
                "price": int(price.group(1)) if price else 0,
                "gbpPrice": float(gbp.group(1)) if gbp else 0,
                "inStock": (stock.group(1) == "true") if stock else True,
                "variants": variants,
            }
        )
    if not products:
        raise RuntimeError("nq catalogue products not found")
    return products


def write_nq(products: list[dict], original: str) -> None:
    """Patch price/stock fields in the hand-authored TS catalogue."""
    text = original
    for product in products:
        pid = product["id"]
        marker = f'id: "{pid}"'
        at = text.find(marker)
        if at < 0:
            continue
        nxt = text.find('\n    id: "', at + len(marker))
        block = text[at:] if nxt < 0 else text[at:nxt]
        updated = block
        if "price" in product:
            updated = re.sub(r"\n    price: [0-9]+", f"\n    price: {int(product['price'])}", updated, count=1)
        if product.get("gbpPrice") is not None:
            updated = re.sub(
                r"\n    gbpPrice: [0-9.]+",
                f"\n    gbpPrice: {float(product['gbpPrice'])}",
                updated,
                count=1,
            )
        if "inStock" in product:
            flag = "true" if product.get("inStock") else "false"
            updated = re.sub(r"\n    inStock: (true|false)", f"\n    inStock: {flag}", updated, count=1)
        # Variant stock, matched by sku inside this product block.
        for variant in product.get("variants") or []:
            sku = str(variant.get("sku") or "")
            if not sku:
                continue
            flag = "true" if variant.get("inStock") else "false"
            updated = re.sub(
                rf'(sku: "{re.escape(sku)}"[\s\S]{{0,240}}?gbpPrice: )[0-9.]+',
                rf"\g<1>{float(variant.get('gbpPrice') or 0)}",
                updated,
                count=1,
            )
            updated = re.sub(
                rf'(sku: "{re.escape(sku)}"[\s\S]{{0,320}}?price: )[0-9]+',
                rf"\g<1>{int(variant.get('price') or 0)}",
                updated,
                count=1,
            )
            updated = re.sub(
                rf'(sku: "{re.escape(sku)}"[\s\S]{{0,1200}}?inStock: )(true|false)',
                rf"\g<1>{flag}",
                updated,
                count=1,
            )
        text = text[:at] + updated + ("" if nxt < 0 else text[nxt:])
    NQ_TS.write_text(text)


def sync_brand(brand: str, *, limit: int, dry: bool) -> int:
    if brand == "nq":
        original = NQ_TS.read_text()
        products = load_nq()
        path = NQ_TS
    else:
        path = JSON_BRANDS[brand]
        products = json.loads(path.read_text())
        original = ""
    targets = products[:limit] if limit else products
    session = session_for(brand)
    mc_urls = moncler_urls(session) if brand == "mc" else {}
    ok = fail = 0
    changed = 0
    for i, product in enumerate(targets, start=1):
        try:
            if brand in SHOPIFY:
                live = fetch_shopify(session, product.get("sourceUrl") or "")
            elif brand == "ba":
                live = fetch_barbour(session, product)
            elif brand == "fm":
                live = fetch_fortnum(session, product)
            elif brand == "mc":
                url = moncler_url_for(product, mc_urls)
                if not url:
                    raise RuntimeError("no moncler url")
                live = fetch_html_offer(session, url)
            elif brand == "lv":
                live = fetch_lv(product)
            else:
                url = product.get("sourceUrl") or ""
                if not url:
                    raise RuntimeError("no-url")
                live = fetch_html_offer(session, url)
            stats = apply_live(product, live)
            ok += 1
            if any(stats.values()):
                changed += 1
                print(
                    f"UPD {product.get('id')}: price={stats['price']} "
                    f"stock={stats['stock']} size={stats['size']} gbp={live.get('gbp')}",
                    flush=True,
                )
        except Exception as exc:
            fail += 1
            msg = f"{type(exc).__name__}: {exc}"
            print(f"FAIL {product.get('id')}: {msg}", flush=True)
            if "404" in msg:
                mark_oos(product)
                changed += 1
        if i % 25 == 0 or i == len(targets):
            print(f"{brand} … {i}/{len(targets)} ok={ok} fail={fail}", flush=True)
        time.sleep(0.05)
    print(f"{brand} done ok={ok} fail={fail} changed={changed}", flush=True)
    if dry:
        return 0 if fail < max(3, len(targets) * 0.25) else 2
    if brand == "nq":
        write_nq(products, original)
    else:
        path.write_text(json.dumps(products, ensure_ascii=False, indent=2) + "\n")
    return 0 if fail < max(3, len(targets) * 0.25) else 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand", action="append", choices=ALL_BRANDS)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    brands = args.brand or ALL_BRANDS
    rc = 0
    for brand in brands:
        print(f"== {brand} ==", flush=True)
        rc = max(rc, sync_brand(brand, limit=args.limit, dry=args.dry_run))
    return rc


if __name__ == "__main__":
    sys.exit(main())
