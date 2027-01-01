#!/usr/bin/env python3
"""Duty-note helpers for Briq catalogues.

Non-blog products always carry 「관부가세가 포함된 제품입니다.」
Naver-blog products keep 포함 / 미포함 from the blog post.
"""
from __future__ import annotations

import re
from typing import Any

DUTY_INCLUDED = "관부가세가 포함된 제품입니다."
DUTY_EXCLUDED = "관부가세가 미포함된 제품입니다."
BLOG_RE = re.compile(r"blog\.naver\.com", re.I)


def is_blog_product(product: dict[str, Any]) -> bool:
    return bool(BLOG_RE.search(str(product.get("sourceUrl") or "")))


def without_duty_line(description: str) -> str:
    lines = []
    for line in (description or "").split("\n"):
        text = line.strip()
        if text in {DUTY_INCLUDED, DUTY_EXCLUDED}:
            continue
        lines.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def with_duty_included(description: str | None) -> str:
    body = without_duty_line(description or "")
    return f"{body}\n{DUTY_INCLUDED}" if body else DUTY_INCLUDED


def needs_duty_included(description: str | None) -> bool:
    text = description or ""
    if DUTY_EXCLUDED in text:
        return True
    return DUTY_INCLUDED not in text


def apply_duty_included(product: dict[str, Any]) -> bool:
    """Stamp 포함 on a non-blog product. Returns True when the copy changed."""
    if is_blog_product(product):
        return False
    current = product.get("descriptionKo")
    if not needs_duty_included(current if isinstance(current, str) else None):
        return False
    product["descriptionKo"] = with_duty_included(
        current if isinstance(current, str) else None
    )
    return True


def apply_duty_included_all(products: list[dict[str, Any]]) -> int:
    return sum(1 for product in products if apply_duty_included(product))
