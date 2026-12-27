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
import unicodedata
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
    r = None
    for attempt in range(5):
        r = session.get(url, timeout=30)
        if r.status_code != 429:
            break
        time.sleep(1.5 * (attempt + 1))
    if r is None or r.status_code == 404:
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


def moncler_codes(product: dict) -> list[str]:
    codes: list[str] = []
    src = product.get("sourceUrl") or ""
    if "q=" in src:
        codes.append(src.split("q=", 1)[1].split("&", 1)[0].upper())
    for variant in product.get("variants") or []:
        sku = str(variant.get("sku") or "").upper().rstrip("-")
        stem = re.sub(r"UNI$", "", sku).rstrip("-")
        if stem:
            codes.append(stem)
    code = str(product.get("productCode") or "").upper()
    if code:
        codes.append(code)
        if not code.endswith("999"):
            codes.append(code + "999")
    seen: set[str] = set()
    out: list[str] = []
    for code in codes:
        if code and code not in seen:
            seen.add(code)
            out.append(code)
    return out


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
    # Season prefixes change. A unique name slug is safer than selling the row out.
    key = moncler_match_key(product)
    hits = [url for url in urls.values() if key and key in moncler_compact(url)]
    colour = ""
    variants = product.get("variants") or []
    if variants:
        colour = str(variants[0].get("colorKey") or "").strip().lower().replace(" ", "-")
    if colour:
        coloured = [url for url in hits if colour in url.lower()]
        if len(coloured) == 1:
            return coloured[0]
    if len(hits) == 1:
        return hits[0]
    # Last try: Moncler redirects a still-live old code to the current PDP.
    for code in moncler_codes(product):
        return f"https://www.moncler.com/en-gb/product/{code}.html"
    return None


def moncler_name_slug(product: dict) -> str:
    pid = str(product.get("id") or "")
    body = pid[3:] if pid.startswith("mc-") else pid
    return re.sub(r"-[0-9a-z]{4,}$", "", body)


def moncler_compact(text: str) -> str:
    """Fold accents and punctuation so 'La Cordée 100 ml' matches 'la-cordee-100ml'."""
    text = (text or "").replace("&", " and ")
    norm = unicodedata.normalize("NFKD", text)
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", norm.lower())


def moncler_match_key(product: dict) -> str:
    name = moncler_compact(str(product.get("name") or ""))
    if len(name) >= 8:
        return name
    slug = moncler_name_slug(product)
    slug = re.sub(r"^(w|m)-", "", slug)
    return moncler_compact(slug)


def moncler_pdp_matches(product: dict, final_url: str) -> bool:
    path = urlparse(final_url).path.lower()
    if not path.endswith(".html"):
        return False
    key = moncler_match_key(product)
    return bool(key) and key in moncler_compact(path)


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


def fetch_moncler(session: cffi_requests.Session, product: dict, url: str) -> dict:
    try:
        r = session.get(url, timeout=35, headers={"Accept-Language": "en-GB,en;q=0.9"})
    except Exception as exc:
        # A redirect loop is an unresolved match, not proof the row is gone.
        raise RuntimeError("moncler unresolved") from exc
    if r.status_code == 404:
        raise RuntimeError("http 404")
    if r.status_code != 200:
        raise RuntimeError(f"http {r.status_code}")
    final = r.url or url
    if not moncler_pdp_matches(product, final):
        # Homepage or a different product is not proof this row is gone.
        raise RuntimeError("moncler unresolved")
    return fetch_html_offer(session, final)


def fetch_html_offer(session: cffi_requests.Session, url: str) -> dict:
    r = session.get(url, timeout=35, headers={"Accept-Language": "en-GB,en;q=0.9"})
    if r.status_code == 404:
        raise RuntimeError("http 404")
    if r.status_code == 403 or "g-recaptcha" in r.text:
        raise RuntimeError("http 403")
    if r.status_code != 200 or len(r.text) < 2000:
        raise RuntimeError(f"http {r.status_code}")
    final = r.url or url
    if "moncler.com" in final and not urlparse(final).path.lower().endswith(".html"):
        # Homepage or category redirect is not proof the product is gone.
        raise RuntimeError("moncler unresolved")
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
    html = ""
    status = 0
    # GitHub's Linux WebKit otherwise lands on a short shell with no GBP price.
    ua = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
    )
    with sync_playwright() as p:
        browser = p.webkit.launch(headless=True)
        try:
            page = browser.new_page(
                locale="en-GB",
                timezone_id="Europe/London",
                user_agent=ua,
            )
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
            status = resp.status if resp else 0
            try:
                page.wait_for_selector("text=£", timeout=30000)
            except Exception:
                page.wait_for_timeout(5000)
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
        raise RuntimeError(f"lv http {status} len={len(html)} pound={int('£' in html)}")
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


def fetch_live(brand: str, session: cffi_requests.Session, product: dict, mc_urls: dict[str, str]) -> dict:
    if brand in SHOPIFY:
        return fetch_shopify(session, product.get("sourceUrl") or "")
    if brand == "ba":
        return fetch_barbour(session, product)
    if brand == "fm":
        return fetch_fortnum(session, product)
    if brand == "mc":
        url = moncler_url_for(product, mc_urls)
        if not url:
            raise RuntimeError("moncler unresolved")
        return fetch_moncler(session, product, url)
    if brand == "lv":
        return fetch_lv(product)
    url = product.get("sourceUrl") or ""
    if not url:
        raise RuntimeError("no-url")
    return fetch_html_offer(session, url)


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
    if brand == "of":
        probe = session.get("https://www.office.co.uk/", timeout=30)
        if probe.status_code == 403 or "g-recaptcha" in probe.text:
            print("of skipped: Office is showing a captcha wall; catalogue left unchanged", flush=True)
            return 0
    mc_urls = moncler_urls(session) if brand == "mc" else {}
    ok = fail = gone = 0
    changed = 0
    for i, product in enumerate(targets, start=1):
        try:
            try:
                live = fetch_live(brand, session, product, mc_urls)
            except Exception as first:
                msg = f"{type(first).__name__}: {first}"
                if not any(token in msg for token in ("Timeout", "timed out", "Connection reset", "http 429", "http 503")):
                    raise
                time.sleep(2)
                live = fetch_live(brand, session, product, mc_urls)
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
            msg = f"{type(exc).__name__}: {exc}"
            print(f"FAIL {product.get('id')}: {msg}", flush=True)
            if "404" in msg:
                # Delisted pages are a stock result, not an unresolved fetch failure.
                mark_oos(product)
                gone += 1
                changed += 1
            else:
                fail += 1
        if i % 25 == 0 or i == len(targets):
            print(f"{brand} … {i}/{len(targets)} ok={ok} fail={fail} gone={gone}", flush=True)
        time.sleep(0.2 if brand in SHOPIFY else 0.05)
    print(f"{brand} done ok={ok} fail={fail} gone={gone} changed={changed}", flush=True)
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
