#!/usr/bin/env python3
"""Build the Bremont watch catalogue from a scraped official-site dump.

Price: GBP × 1800 × 1.1, rounded to ₩10,000, then the catalogue 5% factor.
Display applies the extra sitewide 5% at load time.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from ko_qa import en_ratio, gtx_translate, has_hangul, is_good_korean  # noqa: E402

DUMP = Path("/tmp/bm-scrape")
IMG_ROOT = ROOT / "public/products/bm-pdp"
OUT = ROOT / "src/data/bm/bm-catalog.json"
CACHE = DUMP / "ko-cache.json"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

SAMPLE_ID = "bm-supermarine-43mm-full-ceramic-deep-blue-leather-strap-watch"
SAMPLE_REGISTERED = "2026-11-09T03:27:00Z"

TITLE_MAP = [
    ("Supermarine", "슈퍼마린"),
    ("Terra Nova", "테라 노바"),
    ("Supernova", "슈퍼노바"),
    ("Altitude", "알티튜드"),
    ("Jumping Hour", "점핑 아워"),
    ("Full Ceramic", "풀 세라믹"),
    ("Leather Strap", "레더 스트랩"),
    ("Rubber Strap", "러버 스트랩"),
    ("Nato Strap", "나토 스트랩"),
    ("NATO Strap", "나토 스트랩"),
    ("Bracelet", "브레이슬릿"),
    ("Chronograph", "크로노그래프"),
    ("Power Reserve", "파워 리저브"),
    ("Dual-Time", "듀얼 타임"),
    ("Tourbillon", "투르비용"),
    ("Perpetual Calendar", "퍼페추얼 캘린더"),
    ("Limited Edition", "리미티드 에디션"),
    ("Polar White", "폴라 화이트"),
    ("Tactical Black", "택티컬 블랙"),
    ("Deep Blue", "딥 블루"),
    ("Stealth Black", "스텔스 블랙"),
    ("Burgundy", "버건디"),
    ("Frosted", "프로스티드"),
]

SPEC_LABEL = {
    "Movement": "무브먼트",
    "Functions": "기능",
    "Case": "케이스",
    "Case back": "케이스백",
    "Dial & Hands": "다이얼·핸즈",
    "Crystal": "크리스탈",
    "Water Resistance": "방수",
    "Strap": "스트랩",
    "Reference No.": "모델 레퍼런스",
    "Weight": "무게",
    "Power Reserve": "파워 리저브",
    "Dimensions": "크기",
}

COLLECTION_KO = {
    "bm-altitude": "알티튜드",
    "bm-supermarine": "슈퍼마린",
    "bm-terra-nova": "테라 노바",
    "bm-supernova": "슈퍼노바",
    "bm-hmaf": "영국군 HMAF",
}


def krw_from_gbp(gbp: float) -> int:
    base = round((gbp * 1800 * 1.1) / 10000) * 10000
    return round((base * 0.95) / 1000) * 1000


def load_cache() -> dict[str, str]:
    if CACHE.is_file():
        return json.loads(CACHE.read_text())
    return {}


def save_cache(cache: dict[str, str]) -> None:
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2))


def polish_ko(text: str) -> str:
    repl = [
        ("슈퍼 루미노바", "슈퍼루미노바"),
        ("슈퍼-루미노바", "슈퍼루미노바"),
        ("영국에서 만든", "영국 제작"),
        ("유리 상자", "Glass Box"),
        ("헨리 온 템스", "헨리온템스"),
        ("헨리-온-템스", "헨리온템스"),
        ("브레몽트", "브레몽"),
        ("브레몬트", "브레몽"),
        ("(watch head only)", "(시계 본체만)"),
    ]
    out = text
    for a, b in repl:
        out = out.replace(a, b)
    out = re.sub(r"(\d+(?:\.\d+)?)\s*metres\b", r"\1미터", out, flags=re.I)
    out = re.sub(r"(\d+(?:\.\d+)?)\s*feet\b", r"\1피트", out, flags=re.I)
    return out.strip()


def translate(text: str, cache: dict[str, str]) -> str:
    src = (text or "").strip()
    if not src:
        return ""
    if src in cache and has_hangul(cache[src]) and en_ratio(cache[src]) <= 0.30:
        return cache[src]
    if has_hangul(src) and en_ratio(src) <= 0.30:
        cache[src] = src
        return src
    # Movement codes, references, and short measurements stay readable in Korean PDPs.
    if re.fullmatch(r"[\d.\s]*(ATM|atm)?[, ]*[\d.\s]*(metres|meters|m|mm|g)\.?", src, re.I):
        ko = (
            src.replace("metres", "미터")
            .replace("Metres", "미터")
            .replace("meters", "미터")
        )
        cache[src] = ko
        return ko
    if not re.search(r"[A-Za-z]{4,}", src) or re.fullmatch(r"[A-Z0-9][A-Z0-9./+\- ]{1,40}", src):
        cache[src] = src
        return src
    last = ""
    for attempt in range(4):
        try:
            ko = polish_ko(gtx_translate(src))
        except Exception:
            ko = ""
        if ko and has_hangul(ko) and (is_good_korean(ko) or en_ratio(ko) <= 0.34):
            cache[src] = ko
            return ko
        if ko:
            last = ko
        time.sleep(0.4 * (attempt + 1))
    if last and has_hangul(last):
        cache[src] = polish_ko(last)
        return cache[src]
    if last:
        cache[src] = polish_ko(last)
        return cache[src]
    raise RuntimeError(f"translate failed: {src[:80]}")


def name_ko(title: str, cache: dict[str, str]) -> str:
    mapped = title
    for en, ko in TITLE_MAP:
        mapped = mapped.replace(en, ko)
    if has_hangul(mapped) and en_ratio(mapped) <= 0.45:
        return mapped
    return translate(title, cache)


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 2000:
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        tmp.write_bytes(r.read())
    if dest.suffix.lower() in {".jpg", ".jpeg"}:
        subprocess.run(
            ["sips", "-s", "format", "jpeg", str(tmp), "--out", str(dest)],
            check=True,
            capture_output=True,
        )
        tmp.unlink(missing_ok=True)
    else:
        tmp.replace(dest)
    if not dest.is_file() or dest.stat().st_size < 1000:
        raise RuntimeError(f"download too small: {url}")


def family_for(handle: str, title: str, typ: str, membership: dict[str, list[str]]) -> str:
    if handle in membership.get("the-armed-forces-collection", []) and "HMAF" in typ and "Box Set" in title:
        return "bm-hmaf"
    for col, sub in (
        ("supermarine", "bm-supermarine"),
        ("altitude", "bm-altitude"),
        ("terra-nova", "bm-terra-nova"),
        ("supernova", "bm-supernova"),
    ):
        if handle in membership.get(col, []):
            return sub
    blob = f"{title} {typ}".lower()
    if "supermarine" in blob:
        return "bm-supermarine"
    if "altitude" in blob:
        return "bm-altitude"
    if "terra nova" in blob:
        return "bm-terra-nova"
    if "supernova" in blob:
        return "bm-supernova"
    if "hmaf" in blob:
        return "bm-hmaf"
    return "bm-terra-nova"


def main() -> int:
    idx = json.loads((DUMP / "index.json").read_text())
    membership = idx["membership"]
    cache = load_cache()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    handles = sorted(p.stem for p in (DUMP / "pdp").glob("*.json"))
    products = []

    jobs: list[tuple[str, Path]] = []
    prepared = []
    for handle in handles:
        pdp = json.loads((DUMP / "pdp" / f"{handle}.json").read_text())
        spec = json.loads((DUMP / "spec" / f"{handle}.json").read_text())["spec"]
        folder = IMG_ROOT / handle
        gallery_paths = []
        for i, url in enumerate(pdp.get("gallery") or [], start=1):
            rel = f"/products/bm-pdp/{handle}/{i}.jpg"
            gallery_paths.append(rel)
            jobs.append((url, ROOT / "public" / rel.lstrip("/")))
        story_paths = []
        for i, card in enumerate(pdp.get("story") or [], start=1):
            img = card.get("img") or ""
            if not img and pdp.get("gallery"):
                img = pdp["gallery"][min(i, len(pdp["gallery"])) - 1]
            rel = f"/products/bm-pdp/{handle}/story-{i}.jpg"
            story_paths.append(rel)
            if img:
                jobs.append((img, ROOT / "public" / rel.lstrip("/")))
        video_rel = None
        if pdp.get("videos"):
            video_rel = f"/products/bm-pdp/{handle}/story.mp4"
            jobs.append((pdp["videos"][0], ROOT / "public" / video_rel.lstrip("/")))
        prepared.append((handle, pdp, spec, gallery_paths, story_paths, video_rel))

    print(f"downloading {len(jobs)} files", flush=True)
    failed = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = {pool.submit(download, url, dest): (url, dest) for url, dest in jobs}
        done = 0
        for fut in as_completed(futs):
            done += 1
            url, dest = futs[fut]
            try:
                fut.result()
            except Exception as e:
                failed.append((str(dest), str(e)))
            if done % 50 == 0:
                print(f"  media {done}/{len(jobs)}", flush=True)
    if failed:
        print("download failures", len(failed), flush=True)
        for row in failed[:12]:
            print(" ", row, flush=True)
        return 1

    print("translating copy", flush=True)
    for n, (handle, pdp, spec, gallery_paths, story_paths, video_rel) in enumerate(prepared, start=1):
        title = pdp["title"]
        gbp = float(pdp["priceGbp"])
        price = krw_from_gbp(gbp)
        family = family_for(handle, title, pdp.get("type") or "", membership)
        tags = ["bremont", family]
        if handle in membership.get("ladies-watches", []):
            tags.append("bm-ladies")
        if handle in membership.get("the-armed-forces-collection", []):
            tags.append("bm-hmaf")
        if handle in membership.get("limited-editions", []) or re.search(r"limited", title, re.I):
            tags.append("bm-limited")
        # unique preserve order
        seen = set()
        tags = [t for t in tags if not (t in seen or seen.add(t))]

        desc_en = (pdp.get("description") or "").strip()
        if not desc_en:
            desc_en = re.sub(
                r"^.*?(Limited to|The Bremont|Sold only)",
                r"\1",
                pdp.get("short") or "",
                flags=re.I,
            ).strip() or (pdp.get("short") or title)
        desc_ko = translate(desc_en, cache)
        if "Made in UK" not in desc_ko and "영국" not in desc_ko:
            desc_ko = desc_ko.rstrip() + " 원산지 Made in UK."

        features = ["브레몽 정품 · Made in UK"]
        for row in spec[:6]:
            body = (row.get("body") or "").split("\n")[0].strip()
            if body and re.search(r"[A-Za-z]{4,}", body):
                features.append(translate(body, cache))
        features = features[:8]

        tech = [
            {"labelKo": "브랜드", "valueKo": "브레몽 (Bremont)"},
            {"labelKo": "컬렉션", "valueKo": COLLECTION_KO.get(family, family)},
            {"labelKo": "원산지", "valueKo": "Made in UK"},
        ]
        for row in spec:
            label = SPEC_LABEL.get(row["title"], None)
            label_ko = label or translate(row["title"], cache)
            body = (row.get("body") or "").strip()
            if not body:
                continue
            # Keep reference codes and short measurements readable.
            if row["title"] in {"Reference No.", "Weight", "Water Resistance"} or en_ratio(body) < 0.2:
                value = body.replace("\n", " · ")
            else:
                value = translate(body.replace("\n", ". "), cache)
            tech.append({"labelKo": label_ko, "valueKo": value})

        story = []
        lead_img = gallery_paths[0] if gallery_paths else None
        lead = {
            "titleKo": name_ko(title, cache),
            "bodyKo": desc_ko,
            "layout": "wide",
        }
        if lead_img:
            lead["image"] = lead_img
        if video_rel:
            lead["videoUrl"] = video_rel
            lead["videoAudio"] = True
        story.append(lead)
        for i, card in enumerate(pdp.get("story") or []):
            body = (card.get("body") or "").strip()
            if not body:
                continue
            story.append(
                {
                    "titleKo": translate(card["title"], cache),
                    "bodyKo": translate(body, cache),
                    "image": story_paths[i],
                    "reverse": i % 2 == 1,
                }
            )
        story.append(
            {
                "titleKo": "Proudly Made in the UK",
                "bodyKo": "브레몽은 영국 헨리온템스의 워크숍에서 시계를 핸드빌드하고, 출고 전에 테스트를 마칩니다. 원산지 Made in UK.",
                "image": gallery_paths[0] if gallery_paths else None,
            }
        )

        pid = f"bm-{handle}"
        product = {
            "id": pid,
            "name": title,
            "nameKo": name_ko(title, cache),
            "brand": "Bremont",
            "price": price,
            "gbpPrice": gbp,
            "accent": "#1A1A1A",
            "category": "watches",
            "subcategory": family,
            "tags": tags,
            "descriptionKo": desc_ko,
            "image": gallery_paths[0],
            "images": gallery_paths,
            "hoverImage": gallery_paths[1] if len(gallery_paths) > 1 else gallery_paths[0],
            "sku": pdp.get("sku") or "",
            "productCode": pdp.get("sku") or "",
            "sourceUrl": f"https://www.bremont.com/products/{handle}",
            "inStock": True,
            "registeredAt": SAMPLE_REGISTERED if pid == SAMPLE_ID else now,
            "featuresKo": features,
            "techSpecs": tech,
            "storySections": story,
            "variants": [
                {
                    "id": f"{pid}-default",
                    "name": title,
                    "nameKo": name_ko(title, cache),
                    "sku": pdp.get("sku") or "",
                    "gbpPrice": gbp,
                    "price": price,
                    "image": gallery_paths[0],
                    "images": gallery_paths,
                    "sourceUrl": f"https://www.bremont.com/products/{handle}",
                    "inStock": True,
                }
            ],
        }
        if pid != SAMPLE_ID:
            product["newBadgeAt"] = now
        products.append(product)
        if n % 10 == 0:
            save_cache(cache)
            print(f"  translated {n}/{len(prepared)}", flush=True)

    # Stable shop order: official all-watches order, then extras.
    order = {h: i for i, h in enumerate(membership.get("all-watches") or [])}
    products.sort(key=lambda p: order.get(p["id"][3:], 10_000))
    OUT.write_text(json.dumps(products, ensure_ascii=False, indent=2) + "\n")
    save_cache(cache)
    print(f"wrote {len(products)} products -> {OUT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
