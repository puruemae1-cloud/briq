#!/usr/bin/env python3
"""Rich YouTube description + pinned-comment copy for Briq Shorts and videos.

Every upload description must include a shopping line for each featured
product, Brompton-style:

    {상품명} 구매하기 https://www.briq.kr/product/{product-id}

Site product route (verified): ``/product/[id]`` on https://www.briq.kr.
"""
from __future__ import annotations

import re
from urllib.parse import unquote

SITE_URL = "https://www.briq.kr"
SHOP_CTA_VERB = "구매하기"
PRODUCT_URL_RE = re.compile(
    r"https?://(?:www\.)?briq\.kr/product/([^\s/?#]+)",
    re.IGNORECASE,
)


def _tag(s: str) -> str:
    s = re.sub(r"[^\w가-힣A-Za-z0-9]+", "", s or "", flags=re.UNICODE)
    return s[:40]


def product_page_url(product_id: str) -> str:
    """Canonical PDP URL. Do not invent ids — pass the catalogue product id."""
    pid = str(product_id or "").strip().strip("/")
    if not pid:
        raise ValueError("product id is required for a Briq shopping link")
    return f"{SITE_URL}/product/{pid}"


def product_id_from_url(url: str) -> str | None:
    m = PRODUCT_URL_RE.search(url or "")
    if not m:
        return None
    return unquote(m.group(1)).strip() or None


def shop_here_line(name: str, url: str) -> str:
    """One consistent shopping CTA line, same shape as Brompton 'Shop X here URL'."""
    label = (name or "").strip() or "이 상품"
    href = (url or "").strip()
    if not href:
        raise ValueError("shopping link URL is required")
    return f"{label} {SHOP_CTA_VERB} {href}"


def featured_products(meta: dict) -> list[dict]:
    """Collect featured SKUs from upload/build meta. Never guess a product id."""
    rows: list[dict] = []
    seen: set[str] = set()

    def add(product_id: str | None, name: str | None, url: str | None) -> None:
        pid = (product_id or "").strip() or (product_id_from_url(url or "") or "")
        href = (url or "").strip()
        if pid and not href:
            href = product_page_url(pid)
        if href and not pid:
            pid = product_id_from_url(href) or ""
        if not href:
            return
        key = pid or href
        if key in seen:
            return
        seen.add(key)
        rows.append(
            {
                "id": pid,
                "name": (name or "").strip(),
                "url": href,
            }
        )

    for item in meta.get("products") or []:
        if isinstance(item, dict):
            add(item.get("id"), item.get("nameKo") or item.get("name"), item.get("url") or item.get("productUrl"))
        elif isinstance(item, str):
            add(item, None, None)

    default_name = meta.get("nameKo") or meta.get("search") or meta.get("name") or ""
    if meta.get("id") or meta.get("productUrl"):
        add(meta.get("id"), default_name, meta.get("productUrl"))

    extra_ids = meta.get("productIds") or []
    extra_urls = meta.get("productUrls") or []
    extra_names = meta.get("productNames") or []
    for i, pid in enumerate(extra_ids):
        name = extra_names[i] if i < len(extra_names) else default_name
        url = extra_urls[i] if i < len(extra_urls) else None
        add(pid, name, url)
    for i, url in enumerate(extra_urls):
        name = extra_names[i] if i < len(extra_names) else default_name
        add(None, name, url)

    return rows


def shop_link_block(meta: dict) -> str:
    products = featured_products(meta)
    if not products:
        # Keep a mall fallback only when the SKU is unknown; callers that
        # upload a product Short should refuse this path.
        return shop_here_line(meta.get("nameKo") or meta.get("search") or "브릭", SITE_URL)
    lines = []
    for p in products:
        lines.append(shop_here_line(p.get("name") or meta.get("nameKo") or meta.get("search") or "", p["url"]))
    return "\n".join(lines)


def description_product_ids(description: str) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for m in PRODUCT_URL_RE.finditer(description or ""):
        pid = unquote(m.group(1)).strip()
        if pid and pid not in seen:
            seen.add(pid)
            ids.append(pid)
    return ids


def description_has_product_link(description: str, product_id: str | None = None, url: str | None = None) -> bool:
    text = description or ""
    if url and url.rstrip("/") in text:
        return True
    pid = (product_id or "").strip() or (product_id_from_url(url or "") or "")
    if pid:
        return pid in description_product_ids(text) or f"/product/{pid}" in text
    return bool(description_product_ids(text))


def ensure_shop_links(description: str, meta: dict) -> str:
    """Preserve existing copy. Append shopping line(s) only when the product URL is missing."""
    text = (description or "").rstrip()
    products = featured_products(meta)
    missing = [
        p
        for p in products
        if not description_has_product_link(text, product_id=p.get("id"), url=p.get("url"))
    ]
    if not missing:
        return text
    block = "\n".join(
        shop_here_line(p.get("name") or meta.get("nameKo") or meta.get("search") or "", p["url"])
        for p in missing
    )
    if not text:
        return block
    return f"{text}\n\n{block}"


def require_shop_links(description: str, meta: dict) -> str:
    """Ensure product shopping URLs are present; refuse a homepage-only Short."""
    products = featured_products(meta)
    if not products:
        raise ValueError(
            "YouTube description needs a catalogue product id so the shopping link "
            f"can be {SITE_URL}/product/<product-id>"
        )
    updated = ensure_shop_links(description, meta)
    for p in products:
        if not description_has_product_link(updated, product_id=p.get("id"), url=p.get("url")):
            raise ValueError(f"missing shopping link for {p.get('id') or p.get('url')}")
    return updated


def build_description(meta: dict) -> str:
    brand_ko = meta.get("brandKo") or meta.get("brand") or ""
    brand_en = meta.get("brandEn") or meta.get("brand") or ""
    name_ko = meta.get("nameKo") or ""
    search = meta.get("search") or name_ko
    kind = meta.get("kind") or "상품"
    price = int(meta.get("price") or 0)
    gbp = float(meta.get("gbp") or 0)
    lines = meta.get("lines") or []
    hook = lines[0] if lines else f"{brand_ko} {search}을 브릭에서 소개합니다."

    price_line = f"브릭 안내가 약 {price:,}원"
    if gbp:
        price_line += f" · 영국 현지 £{gbp:,.0f}"

    tags = [
        "#Shorts",
        f"#{_tag(brand_ko)}" if brand_ko else "",
        f"#{_tag(brand_en)}" if brand_en and _tag(brand_en) != _tag(brand_ko) else "",
        f"#{_tag(search)}" if search else "",
        "#Briq",
        "#브릭",
        "#명품직구",
        "#영국명품",
        "#영국직송",
        "#관부가세포함",
        "#명품추천",
        "#명품숏츠",
        "#럭셔리",
        "#하이엔드",
        f"#{_tag(kind)}" if kind else "",
        "#쇼핑하울",
        "#데일리룩",
        "#투자아이템",
    ]
    if kind == "시계":
        tags += ["#시계추천", "#워치", "#툴워치", "#오토매틱"]
    elif kind in {"가방", "클러치"}:
        tags += ["#명품가방", "#백추천", "#데일리백"]
    elif kind == "신발":
        tags += ["#스니커즈", "#신발추천", "#데일리슈즈"]
    elif kind in {"패딩", "의류", "골프웨어"}:
        tags += ["#아우터추천", "#겨울코디", "#패션숏츠"]

    tag_line = " ".join(t for t in tags if t)
    shop_block = shop_link_block(meta)

    body = f"""{brand_ko} {search} | 영국 현지 명품 직송 Briq

{hook}

{name_ko}
{price_line}
관부가세·항공배송 포함 기준으로 안내합니다.

{shop_block}

Briq 쇼핑몰
{SITE_URL}

검색어: {search}
브랜드: {brand_ko} ({brand_en})

영국에서 실제로 파는 가격과 재고를 기준으로 소개합니다.
문의: support@hjstoryltd.com

{tag_line}
""".strip()
    return require_shop_links(body, meta) if featured_products(meta) else body


def build_pinned_comment(meta: dict) -> str:
    brand_ko = meta.get("brandKo") or ""
    search = meta.get("search") or meta.get("nameKo") or ""
    price = int(meta.get("price") or 0)
    shop_block = shop_link_block(meta)
    return (
        f"{shop_block}\n\n"
        f"{brand_ko} · {search}\n"
        f"브릭 안내가 약 {price:,}원 · 관부가세·항공 포함\n\n"
        f"검색어: {search}\n"
        f"Briq 쇼핑몰\n{SITE_URL}\n\n"
        f"#{_tag(brand_ko)} #Briq #브릭 #명품직구 #영국직송 #Shorts"
    )


def _self_check() -> None:
    meta = {
        "id": "ps-paul-smith-fender-black-sunflower-print-t-shirt",
        "nameKo": "폴 스미스 + 펜더 - 블랙 선플라워 프린트 티셔츠",
        "search": "펜더 선플라워 프린트 티셔츠",
        "brandKo": "폴 스미스",
        "brandEn": "Paul Smith",
        "kind": "의류",
        "price": 207000,
        "gbp": 110,
        "lines": ["파운드 환율이 낮아진 만큼, 추가 할인을 적용했습니다."],
    }
    desc = build_description(meta)
    url = product_page_url(meta["id"])
    assert url in desc, desc
    assert f"{meta['nameKo']} {SHOP_CTA_VERB} {url}" in desc, desc
    existing = "기존 설명\n\n상품 바로가기\n" + url + "\n"
    kept = ensure_shop_links(existing, meta)
    assert kept == existing.rstrip(), kept
    missing = ensure_shop_links("기존 설명만 있습니다.", meta)
    assert missing.endswith(shop_here_line(meta["nameKo"], url)), missing
    assert "기존 설명만 있습니다." in missing
    print("yt_copy self-check ok")


if __name__ == "__main__":
    _self_check()
