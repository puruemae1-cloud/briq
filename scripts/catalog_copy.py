#!/usr/bin/env python3
"""Repair shopper-facing catalogue names.

Weekly scrapers sometimes store HTML entities, style codes, or machine
translations that turn fashion terms into everyday Korean (Check→확인,
Holdall→잡동사니, holder→소지자). Keep this module as the single repair +
detect path for builders, the QA guard, and one-off catalogue patches.
"""
from __future__ import annotations

import html
import re
from typing import Any

ENTITY_RE = re.compile(r"&(?:[a-zA-Z]+|#\d+|#x[0-9a-fA-F]+);")
CODE_NAME_RE = re.compile(r"^[A-Z0-9]{2,}[-_/][A-Z0-9._/-]+$")
ERROR_NAME_RE = re.compile(
    r"we['’]?re sorry|unable to complete|access denied|page not found|"
    r"요청을 완료할 수 없|페이지를 찾을 수 없|액세스가 거부",
    re.I,
)

# Official AllSaints titles for SKUs whose scrape stored the product code.
AL_CODE_NAMES = {
    "al-m227sf-379": ("Lynton Regular-Fit Cotton Shirt", "린튼 레귤러핏 코튼 셔츠"),
    "al-m227sf-3969": ("Lynton Regular-Fit Cotton Shirt", "린튼 레귤러핏 코튼 셔츠"),
    "al-m227sf-10": ("Lynton Regular-Fit Cotton Shirt", "린튼 레귤러핏 코튼 셔츠"),
}

MC_NAME_KO_FIXES = {
    "mc-w-gabardine-baseball-cap-804863": "가바딘 베이스볼 캡",
}


def unescape_text(value: str | None) -> str:
    if not value:
        return ""
    text = html.unescape(value)
    return text.replace("\xa0", " ").strip()


def is_code_name(value: str | None) -> bool:
    return bool(value and CODE_NAME_RE.match(value.strip()))


def is_error_name(value: str | None) -> bool:
    return bool(value and ERROR_NAME_RE.search(value))


def _replace_check(name_en: str, name_ko: str, *, product_id: str = "") -> str:
    # Burberry/Bottega "Check" is the house check pattern. Only rewrite when
    # the Korean title used 확인, or a previous repair dropped the Check word.
    burberry_check = product_id.startswith(("bb-", "bv-")) and bool(
        re.match(r"(?i)(?:city\s+)?check\b", name_en)
    )
    needs_reorder = burberry_check and name_ko.endswith("체크") and not name_ko.startswith("체크")
    if "확인" not in name_ko and not (burberry_check and "체크" not in name_ko) and not needs_reorder:
        return name_ko
    if not re.search(r"\bCheck\b", name_en) and "확인" not in name_ko:
        return name_ko
    text = name_ko
    text = re.sub(r"을\s*확인하세요|를\s*확인하세요", "", text)
    text = text.replace("확인하세요", "")
    text = text.replace("확인", "체크")
    text = re.sub(r"\s{2,}", " ", text).strip()
    if burberry_check and "체크" not in text:
        text = f"체크 {text}".strip()
    elif text.endswith("체크") and not text.startswith("체크"):
        core = re.sub(r"\s*체크$", "", text).strip()
        text = f"체크 {core}".strip()
    return text


def _replace_watch_line(name_en: str, name_ko: str, brand: str) -> str:
    """Belstaff Watch is a clothing line, not a timepiece or a 'view' verb."""
    brand_l = (brand or "").lower()
    belstaff = "belstaff" in brand_l or "벨스타프" in (brand or "")
    if not belstaff or not re.match(r"(?i)watch\s+", name_en):
        return name_ko
    text = name_ko
    text = text.replace("시청하기", "Watch")
    text = re.sub(r"\s*보기$", "", text)
    text = re.sub(r"\s*시계$", "", text)
    if "Watch" not in text and "watch" not in text.lower():
        text = f"Watch {text}".strip()
    return re.sub(r"\s{2,}", " ", text).strip()


def repair_name_ko(name_en: str, name_ko: str, *, brand: str = "", product_id: str = "") -> str:
    if product_id in AL_CODE_NAMES:
        return AL_CODE_NAMES[product_id][1]
    if product_id in MC_NAME_KO_FIXES:
        return MC_NAME_KO_FIXES[product_id]
    text = unescape_text(name_ko)
    en = unescape_text(name_en)
    if re.search(r"\bHoldall\b", en, re.I):
        text = text.replace("잡동사니", "홀드올")
    if re.search(r"\bholders?\b", en, re.I):
        text = text.replace("소지자", "홀더")
    if re.search(r"\bExplore\b", en):
        text = text.replace("둘러보기", "익스플로어").replace("살펴보기", "익스플로어")
    text = _replace_check(en, text, product_id=product_id)
    text = _replace_watch_line(en, text, brand)
    return text


def repair_name_en(name_en: str, *, product_id: str = "") -> str:
    if product_id in AL_CODE_NAMES:
        return AL_CODE_NAMES[product_id][0]
    return unescape_text(name_en)


def name_problems(product: dict[str, Any]) -> list[str]:
    pid = str(product.get("id") or "")
    name = str(product.get("name") or "")
    name_ko = str(product.get("nameKo") or "")
    brand = str(product.get("brand") or "")
    problems: list[str] = []
    if ENTITY_RE.search(name) or ENTITY_RE.search(name_ko):
        problems.append(f"{pid}: HTML entity in name")
    if is_code_name(name) or is_code_name(name_ko):
        problems.append(f"{pid}: raw code name {name!r}")
    if is_error_name(name) or is_error_name(name_ko) or is_error_name(pid):
        problems.append(f"{pid}: error-page text as name")
    for section in product.get("storySections") or []:
        if not isinstance(section, dict):
            continue
        title = str(section.get("titleKo") or "")
        if any(token in title for token in ("잡동사니", "소지자", "확인하세요", "둘러보기")):
            problems.append(f"{pid}: mistranslated story title {title!r}")
            break
    repaired = repair_name_ko(name, name_ko, brand=brand, product_id=pid)
    if repaired != unescape_text(name_ko) and (
        "잡동사니" in name_ko
        or "소지자" in name_ko
        or ("확인" in name_ko and re.search(r"\bCheck\b", name))
        or (
            pid.startswith("bb-")
            and re.match(r"(?i)(?:city\s+)?check\b", name)
            and "체크" not in name_ko
        )
        or ("둘러보기" in name_ko and "Explore" in name)
        or (
            ("belstaff" in brand.lower() or "벨스타프" in brand)
            and re.match(r"(?i)watch\s+", name)
            and re.search(r"(보기|시청하기|시계)$", name_ko)
        )
    ):
        problems.append(f"{pid}: mistranslated nameKo {name_ko!r}")
    return problems


def apply_name_repairs(product: dict[str, Any]) -> bool:
    changed = False
    pid = str(product.get("id") or "")
    brand = str(product.get("brand") or "")
    rows = [product, *[v for v in (product.get("variants") or []) if isinstance(v, dict)]]
    for row in rows:
        en = repair_name_en(str(row.get("name") or product.get("name") or ""), product_id=pid)
        ko_src = str(row.get("nameKo") or product.get("nameKo") or "")
        ko = repair_name_ko(en or str(product.get("name") or ""), ko_src, brand=brand, product_id=pid)
        if row is not product and row.get("name") and product.get("name"):
            # Keep size/colour suffixes on variant labels.
            suffix = ""
            raw_name = unescape_text(str(row.get("name") or ""))
            parent = unescape_text(str(product.get("name") or ""))
            if parent and raw_name.startswith(parent) and raw_name != parent:
                suffix = raw_name[len(parent) :]
            if suffix and not en.endswith(suffix):
                en = f"{en}{suffix}"
        if row.get("name") != en and (row.get("name") or row is product):
            if row.get("name") or row is product:
                row["name"] = en
                changed = True
        if row.get("nameKo") != ko and (row.get("nameKo") or row is product):
            row["nameKo"] = ko
            changed = True
    for section in product.get("storySections") or []:
        if not isinstance(section, dict) or not isinstance(section.get("titleKo"), str):
            continue
        title = section["titleKo"]
        if not any(token in title for token in ("잡동사니", "소지자", "확인하세요", "둘러보기", "살펴보기")):
            continue
        repaired = repair_name_ko(
            str(product.get("name") or ""),
            title,
            brand=brand,
            product_id=pid,
        )
        if repaired != title:
            section["titleKo"] = repaired
            changed = True
    if isinstance(product.get("descriptionKo"), str) and product["descriptionKo"].strip() in {
        pid.split("-", 1)[-1].upper(),
        str(product.get("name") or ""),
        "M227SF-379",
        "M227SF-3969",
        "M227SF-10",
    }:
        product["descriptionKo"] = product.get("nameKo") or product.get("name")
        changed = True
    return changed
