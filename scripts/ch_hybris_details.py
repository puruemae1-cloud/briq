#!/usr/bin/env python3
"""Shared Chanel Hybris PDP parsers (characteristics, editorial, images).

Used by enrich-ch-details.py and optionally scrapers. Prefer chanel.cn /gb/
HTML (GBP + SSR characteristics) when www.chanel.com is Akamai-blocked.
"""
from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

SKIP_CHAR_LABELS = {
    "details of the piece",
    "care instructions",
    "user manuals",
    "all the details",
    "characteristics of each piece may vary**",
    "characteristics of each piece may vary*",
    "front view dimensions",
    "side view dimensions",
}


def to_cn_url(url: str) -> str:
    return (url or "").replace("://www.chanel.com/", "://www.chanel.cn/")


def chanel_cn_pdp_urls(sku: str, source_url: str = "") -> list[str]:
    """Official Chanel China PDP URLs that still serve gallery HTML when GB is blocked.

    chanel.cn/gb/ redirects to chanel.com and 403s. The /cn/ locale keeps the
    same SKU and gallery filenames.
    """
    sku = (sku or "").strip()
    urls: list[str] = []
    path = (source_url or "").split("chanel.com", 1)[-1]
    parts = [p for p in path.split("/") if p]
    kind = parts[1] if len(parts) > 1 and parts[0] in {"gb", "cn"} else ""
    if sku and kind:
        urls.append(f"https://www.chanel.cn/cn/{kind}/p/{sku}/")
        if sku != sku.lower():
            urls.append(f"https://www.chanel.cn/cn/{kind}/p/{sku.lower()}/")
    if source_url:
        cn = to_cn_url(source_url).replace("/gb/", "/cn/")
        urls.append(cn)
    out: list[str] = []
    seen: set[str] = set()
    for url in urls:
        if url and url not in seen:
            seen.add(url)
            out.append(url)
    return out


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def parse_editorial(html: str) -> str:
    """Marketing paragraphs under Features / key-feature blocks."""
    soup = BeautifulSoup(html or "", "html.parser")
    chunks: list[str] = []
    seen: set[str] = set()

    roots = soup.select(
        ".key-feature-content, .features-component__desc, .desc_block"
    )
    if not roots:
        roots = soup.select(".desc_wrapper.active_desc, .desc_wrapper")

    for root in roots:
        # Prefer individual wrappers to keep paragraph breaks.
        wrappers = root.select(".desc_wrapper") or [root]
        for w in wrappers:
            parts: list[str] = []
            for p in w.find_all(["p", "h2", "h3", "h4"], recursive=True):
                t = _clean(p.get_text(" ", strip=True))
                if len(t) < 40:
                    continue
                low = t.lower()
                if any(
                    x in low
                    for x in (
                        "cookie",
                        "privacy policy",
                        "subscribe",
                        "newsletter",
                        "virtual try-on",
                        "click & collect",
                        "delivery charge",
                    )
                ):
                    continue
                parts.append(t)
            if not parts:
                t = _clean(w.get_text("\n", strip=True))
                if len(t) >= 60:
                    parts = [t]
            for t in parts:
                key = t[:120].lower()
                if key in seen:
                    continue
                seen.add(key)
                chunks.append(t)

    return "\n\n".join(chunks)


def parse_characteristics(html: str) -> list[dict[str, str]]:
    """Label/value pairs from Details of the piece / eyewear dims."""
    soup = BeautifulSoup(html or "", "html.parser")
    out: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(label: str, value: str) -> None:
        label, value = _clean(label), _clean(value)
        if not label or not value:
            return
        if label.lower() in SKIP_CHAR_LABELS:
            return
        if value.lower() in SKIP_CHAR_LABELS:
            return
        # Skip legal footnotes used as values
        if value.startswith("Characteristics of each"):
            return
        key = f"{label.lower()}::{value.lower()}"
        if key in seen:
            return
        seen.add(key)
        out.append({"label": label, "value": value})

    # Watches: structured listings
    watch_root = soup.select_one("#characteristic-watches")
    if watch_root:
        for block in watch_root.select(".characteristic-listing"):
            texts = [_clean(t) for t in block.stripped_strings if _clean(t)]
            if len(texts) >= 2:
                add(texts[0], " · ".join(texts[1:]))

    # Fine / High jewellery + eyewear outer tiles
    for root in soup.select(
        "#product-characteristics, .characteristics__outer"
    ):
        # Jewelry tiles: heading + following text in .tiles
        for tile in root.select(".tiles"):
            heading = tile.select_one(".heading, h3, h4, .is-7")
            if heading:
                label = _clean(heading.get_text(" ", strip=True))
                # value = remaining text in tile
                texts = [_clean(t) for t in tile.stripped_strings if _clean(t)]
                vals = [t for t in texts if t != label and t.lower() not in SKIP_CHAR_LABELS]
                if label and vals:
                    add(label, " · ".join(vals))
                    continue
        # Eyewear dims: consecutive label/value lines
        lines = [_clean(t) for t in root.stripped_strings if _clean(t)]
        i = 0
        while i < len(lines):
            lab = lines[i]
            if lab.lower() in SKIP_CHAR_LABELS:
                i += 1
                continue
            # UV protection line often has no separate label
            if i + 1 < len(lines) and (
                lines[i + 1].endswith("mm")
                or re.match(r"^\d", lines[i + 1])
                or len(lines[i + 1]) < 80
            ):
                # Avoid pairing Diamonds with legal line
                if lines[i + 1].lower() in SKIP_CHAR_LABELS:
                    i += 1
                    continue
                add(lab, lines[i + 1])
                i += 2
                continue
            # UV protection / Made in Italy as standalone features
            if len(lab) > 24 and (
                "uva" in lab.lower()
                or "made in" in lab.lower()
                or "polarized" in lab.lower()
                or "protection" in lab.lower()
            ):
                add("Feature", lab)
                i += 1
                continue
            if i + 1 < len(lines) and (
                lines[i + 1].endswith("mm")
                or re.match(r"^\d", lines[i + 1])
                or (len(lines[i + 1]) < 80 and len(lab) < 40)
            ):
                # Avoid pairing Diamonds with legal line
                if lines[i + 1].lower() in SKIP_CHAR_LABELS:
                    i += 1
                    continue
                # Don't pair a long feature line with "Made in Italy"
                if len(lab) > 40 and "made in" in lines[i + 1].lower():
                    add("Feature", lab)
                    add("Feature", lines[i + 1])
                    i += 2
                    continue
                add(lab, lines[i + 1])
                i += 2
                continue
            i += 1

    # Fashion handbags / shoes / RTW / SLG: materials, colour, dimensions
    # live on the product-details panel (no #product-characteristics).
    if not out:
        materials = ""
        for span in soup.select(
            "span.product-details__description[data-test='lblProductSubTitle']"
        ):
            if "product-details__color" in (span.get("class") or []):
                continue
            materials = _clean(span.get_text(" ", strip=True))
            if materials:
                break
        if materials:
            add("Material", materials)

        color_el = soup.select_one(
            "span.product-details__color, "
            "span.product-details__description.product-details__color"
        )
        if color_el:
            add("Colour", _clean(color_el.get_text(" ", strip=True)))

        dim_el = soup.select_one("span.js-dimension[data-test='lblDimension']")
        if dim_el:
            dim = _clean(
                dim_el.get("data-in-value")
                or dim_el.get("data-cm-value")
                or dim_el.get_text(" ", strip=True)
            )
            # Prefer metric cm when both are present in attributes.
            cm = _clean(dim_el.get("data-in-value") or "")
            if cm and "cm" in cm.lower():
                dim = cm
            if dim:
                add("Size", dim)

        ref_el = soup.select_one(
            "p.product-details__reference[data-test='lblReferenceNumber']"
        )
        if ref_el:
            ref = _clean(ref_el.get("data-reffshcode") or "")
            if not ref:
                ref = re.sub(
                    r"^Ref\.?\s*",
                    "",
                    _clean(ref_el.get_text(" ", strip=True)),
                    flags=re.I,
                )
                ref = re.sub(r"\s+", "", ref)
            if ref:
                add("Reference", ref)

    return out


def extract_nextdata_gallery(html: str, sku: str) -> list[str]:
    """Gallery URLs from the PDP NEXT_DATA product whose sku matches exactly."""
    import json as _json

    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html or "")
    if not m or not sku:
        return []
    try:
        data = _json.loads(m.group(1))
    except _json.JSONDecodeError:
        return []
    hits: list[list] = []

    def walk(obj) -> None:
        if isinstance(obj, dict):
            ident = str(obj.get("sku") or obj.get("formattedId") or obj.get("id") or "")
            if ident.lower() == sku.lower() and isinstance(obj.get("images"), list):
                hits.append(obj["images"])
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(data)
    urls: list[str] = []
    for images in hits:
        for item in images:
            if not isinstance(item, dict):
                continue
            src = str(item.get("source") or item.get("url") or "")
            if src.startswith("//"):
                src = "https:" + src
            src = src.replace("https://www.chanel.cn/", "https://www.chanel.com/")
            if "/images/" in src and src not in urls:
                urls.append(src)
    return urls


def extract_image_urls(html: str, sku: str, limit: int = 24) -> list[str]:
    """All unique packshot/editorial images for this SKU (CDN filenames)."""
    sku_l = (sku or "").lower()
    if not sku_l:
        return []
    files: list[str] = []
    seen: set[str] = set()
    for m in re.finditer(
        r"https://www\.chanel\.(?:com|cn)/images/[^\"\s'>]+", html or ""
    ):
        u = (
            m.group(0)
            .rstrip("\\")
            .split("?")[0]
            .replace("www.chanel.cn", "www.chanel.com")
        )
        if not re.search(r"\.(?:jpg|jpeg|png|webp)$", u, re.I):
            continue
        fn = u.rsplit("/", 1)[-1]
        fl = fn.lower()
        # Filenames often embed a truncated code: ...-packshot-default-a40888x09955l4395-8853.jpg
        # Fashion long codes: ...-a01112b2404894305-9591.jpg
        tok_m = re.search(
            r"-(a\d+x[a-z0-9]+|a\d+[a-z]\d+[a-z0-9]*|j\d+|h\d+|g\d+|ap\d+|p\d+|ab[a-z0-9]+)-\d+\.",
            fl,
        )
        token = tok_m.group(1) if tok_m else ""
        ok = False
        if sku_l in fl:
            ok = True
        elif token and (sku_l.startswith(token) or token.startswith(sku_l)):
            # Require near-full match for long fashion SKUs so sibling
            # colourways (same A01112 prefix) are not pulled in.
            if len(sku_l) >= 12 and len(token) < len(sku_l) - 2:
                ok = False
            else:
                ok = True
        if not ok:
            continue
        if fl in seen:
            continue
        seen.add(fl)
        files.append(fn)

    def rank(fn: str) -> tuple[int, str]:
        f = fn.lower()
        if "packshot-default" in f:
            return (0, f)
        if "packshot-premium" in f:
            return (1, f)
        if "packshot-artistique-vue1" in f or "packshot-face" in f:
            return (1, f)
        if "packshot-artistique-vue2" in f:
            return (2, f)
        if "packshot-alternative" in f or "packshot-profil" in f:
            return (3, f)
        if "packshot-other" in f or "packshot-dos" in f:
            return (4, f)
        if "packshot-extra" in f or "packshot-motif" in f or "fermoir" in f:
            return (5, f)
        if "packshot-transformable" in f:
            return (6, f)
        if "portee" in f or "worn" in f:
            return (7, f)
        return (8, f)

    files.sort(key=rank)
    return [
        "https://www.chanel.com/images/t_one/q_auto:good,f_auto,fl_lossy,dpr_1.1/"
        f"w_1240/{fn}"
        for fn in files[:limit]
    ]


def parse_title_parts(html: str) -> dict[str, str]:
    """Official PDP title + material subtitle (+ colour when present).

    Chanel H1 reads as: "{title} {subtitle} {colour}" e.g.
    "J12 watch, 28 mm Highly resistant white ceramic and steel"
    """
    soup = BeautifulSoup(html or "", "html.parser")
    title = ""
    title_el = soup.select_one(
        '[data-test="lblProductTitle"], '
        ".product-details__title .heading, "
        ".product-details__title"
    )
    if title_el:
        title = _clean(title_el.get_text(" ", strip=True))

    subtitle = ""
    color = ""
    for span in soup.select(
        "span.product-details__description[data-test='lblProductSubTitle']"
    ):
        text = _clean(span.get_text(" ", strip=True))
        if not text:
            continue
        classes = span.get("class") or []
        if "product-details__color" in classes:
            if not color:
                color = text
        elif not subtitle:
            subtitle = text

    return {"title": title, "subtitle": subtitle, "color": color}


ACCORDION_SKIP_TITLES = {
    "reviews",
    "리뷰",
    "the art of wrapping",
    "특별한 선물 포장",
    "delivery & returns",
    "delivery and returns",
    "배송과 반품",
    "배송 및 반품",
}

ACCORDION_INNER_HEADINGS = [
    ("효과", "효과"),
    ("핵심 성분", "핵심 성분"),
    ("사용 방법", "사용 방법"),
    ("사용시 주의사항", "사용 시 주의사항"),
    ("사용 시 주의사항", "사용 시 주의사항"),
    ("benefits", "효과"),
    ("active ingredients", "핵심 성분"),
    ("how to use", "사용 방법"),
    ("size", "용량"),
    ("사이즈", "용량"),
    ("list of ingredients", "전성분"),
    ("성분 목록", "전성분"),
]

TAB_TITLE_KO = {
    "description": "제품 소개",
    "설명": "제품 소개",
    "additional information": "상품 정보",
    "상품 필수 정보": "상품 정보",
}


def parse_pdp_in_stock(html: str) -> bool:
    """GB beauty PDPs expose schema.org availability; sold-out banner is explicit."""
    text = html or ""
    if re.search(r"This product is sold out\.?", text, flags=re.I):
        return False
    if "schema.org/OutOfStock" in text:
        return False
    if "schema.org/InStock" in text:
        return True
    return True


def _strip_accordion_chrome(text: str) -> str:
    t = text or ""
    t = re.sub(r"Go back to[^\n]*", " ", t, flags=re.I)
    t = re.sub(r"[^\n]{0,40}\(으\)로 돌아가기", " ", t)
    t = re.sub(r"[^\n]{0,40}로 돌아가기", " ", t)
    t = re.sub(
        r"CHANEL\s*92\s*200\s*Neuilly-sur-Seine",
        " ",
        t,
        flags=re.I,
    )
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def _split_inner_headings(title: str, body: str) -> list[dict[str, str]]:
    """Split Description / 상품 필수 정보 blobs into labelled subsections."""
    body = _strip_accordion_chrome(body)
    if not body:
        return []

    # Drop a duplicated tab title at the start of the panel.
    body = re.sub(
        rf"^{re.escape(title)}\s*",
        "",
        body,
        count=1,
        flags=re.I,
    ).strip()

    matches: list[tuple[int, int, str]] = []
    for raw, ko in ACCORDION_INNER_HEADINGS:
        for m in re.finditer(
            rf"(?:^|\n)\s*({re.escape(raw)})\s*(?:\n|$)",
            body,
            flags=re.I,
        ):
            matches.append((m.start(1), m.end(1), ko))
    matches.sort(key=lambda x: x[0])

    dedup: list[tuple[int, int, str]] = []
    used_end = -1
    for start, end, ko in matches:
        if start < used_end:
            continue
        dedup.append((start, end, ko))
        used_end = end
    matches = dedup

    out: list[dict[str, str]] = []
    if not matches:
        cleaned = _clean_section_body(title, body)
        if cleaned:
            out.append(
                {
                    "title": TAB_TITLE_KO.get(title.lower(), title),
                    "body": cleaned,
                }
            )
        return out

    preface = body[: matches[0][0]].strip()
    preface = _clean_section_body(title, preface)
    if preface:
        # Skip a leftover product-code line like "제품\nHUILE DE JASMIN BODY / …"
        if not re.match(r"^(제품|product)\b", preface, flags=re.I) or len(preface) > 80:
            if re.match(r"^(제품|product)\b", preface, flags=re.I):
                # Keep marketing paragraphs after the SKU/name line.
                parts = re.split(r"\n+", preface, maxsplit=2)
                preface = parts[-1].strip() if len(parts) >= 2 else preface
            if preface:
                out.append(
                    {
                        "title": TAB_TITLE_KO.get(title.lower(), "제품 소개"),
                        "body": preface,
                    }
                )

    for i, (start, end, ko) in enumerate(matches):
        chunk_end = matches[i + 1][0] if i + 1 < len(matches) else len(body)
        chunk = _strip_accordion_chrome(body[end:chunk_end])
        chunk = _clean_section_body(ko, chunk)
        if chunk:
            out.append({"title": ko, "body": chunk})
    return out


def _clean_section_body(title: str, body: str) -> str:
    t = _strip_accordion_chrome(body)
    t = re.sub(rf"^{re.escape(title)}\s*", "", t, count=1, flags=re.I).strip()
    # Drop "제품 / ENGLISH NAME / KO NAME" header rows that aren't copy.
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if lines and lines[0] in {"제품", "Product", "PRODUCT"}:
        lines = lines[1:]
        if lines and (
            re.search(r"/", lines[0])
            or re.match(r"^[A-ZÉÈÊËÀÂÄÙÛÜÔÖÎÏÇ0-9][A-ZÉÈÊËÀÂÄÙÛÜÔÖÎÏÇ0-9 '\-/]{6,}$", lines[0])
        ):
            lines = lines[1:]
    t = "\n".join(lines).strip()
    min_len = 2 if title in {"용량", "사이즈", "Size", "SIZE"} else 12
    if len(t) < min_len:
        return ""
    return t


def parse_product_accordion(html: str) -> list[dict[str, str]]:
    """Product Information accordion (skincare / makeup / fragrance)."""
    soup = BeautifulSoup(html or "", "html.parser")
    sections: list[dict[str, str]] = []
    seen: set[str] = set()
    allowed_titles = {
        "description",
        "설명",
        "additional information",
        "상품 필수 정보",
    }

    for tab in soup.select(
        ".js-product-accordion .product-accordion-tab, "
        ".pdp-accordion .product-accordion-tab, "
        ".product-accordion-tab"
    ):
        classes = " ".join(tab.get("class") or [])
        if "rating" in classes.lower():
            continue
        title_el = tab.select_one(".product-accordion-tab-title")
        title = _clean(title_el.get_text(" ", strip=True) if title_el else "")
        if not title:
            continue
        if title.lower() not in allowed_titles and title not in allowed_titles:
            continue
        if title.lower() in ACCORDION_SKIP_TITLES:
            continue
        content_el = tab.select_one(".product-accordion-tab-content")
        if not content_el:
            continue
        body = content_el.get_text("\n", strip=True)
        for part in _split_inner_headings(title, body):
            key = f"{part['title']}::{part['body'][:80]}"
            if key in seen:
                continue
            seen.add(key)
            sections.append(part)
    return sections


def parse_kr_product_name(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    h1 = soup.select_one("h1.product-details__head, h1")
    name = _clean(h1.get_text(" ", strip=True) if h1 else "")
    if name:
        return name
    title = soup.select_one(
        "[data-test='lblProductTitle'], .product-details__title"
    )
    return _clean(title.get_text(" ", strip=True) if title else "")


def compose_official_name(
    title: str,
    subtitle: str = "",
    color: str = "",
) -> str:
    """Match the official Chanel PDP heading: title + materials (+ colour)."""
    parts: list[str] = []
    t = _clean(title)
    if t:
        parts.append(t)
    joined = " ".join(parts).lower()
    s = _clean(subtitle)
    if s and s.lower() not in joined:
        parts.append(s)
        joined = " ".join(parts).lower()
    c = _clean(color)
    if c and c.lower() not in joined:
        parts.append(c)
    return " ".join(parts)


def enrich_from_html(html: str, sku: str, details: dict | None = None) -> dict[str, Any]:
    """Return detail/image enrichment fields from Hybris HTML."""
    details = dict(details or {})
    editorial = parse_editorial(html)
    chars = parse_characteristics(html)
    images = extract_image_urls(html, sku)
    title_parts = parse_title_parts(html)

    if editorial:
        details["editorial"] = editorial
        # Prefer editorial as primary description when LD desc is a material one-liner.
        old = (details.get("description") or "").strip()
        if not old or len(old) < 80 or old.lower() == (details.get("color") or "").lower():
            details["description"] = editorial
        elif editorial not in old:
            details["description"] = f"{old}\n\n{editorial}" if old else editorial

    if chars:
        details["characteristics"] = chars

    if title_parts.get("subtitle"):
        details["subtitle"] = title_parts["subtitle"]
    if title_parts.get("color") and not details.get("color"):
        details["color"] = title_parts["color"]

    official = compose_official_name(
        title_parts.get("title") or "",
        title_parts.get("subtitle") or "",
        title_parts.get("color") or details.get("color") or "",
    )

    return {
        "details": details,
        "images": images,
        "editorial": editorial,
        "characteristics": chars,
        "titleParts": title_parts,
        "officialName": official,
    }
