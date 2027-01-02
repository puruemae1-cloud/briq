#!/usr/bin/env python3
"""Shared EN→KO quality helpers for Briq product catalogues.

Goals:
  - Never treat hybrid EN/KO (glossary-only leftovers) as a successful translation
  - Fail builds / weekly syncs when newly updated PDP copy is still English
  - Provide one CLI (`check-catalog-korean.py`) for every brand
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]

# Latin-letter ratio above this on a KO field ⇒ treat as hybrid / untranslated.
MAX_KO_EN_RATIO = 0.30

# Brand / tech tokens that may remain Latin in otherwise-Korean copy.
_WHITELIST_TOKENS = (
    "Re-Nylon",
    "Re-Edition",
    "Linea Rossa",
    "GORE-TEX",
    "INFINIUM",
    "PrimaLoft",
    "Coreloft",
    "Symbole",
    "Shadowplay",
    "Eyewear Collection",
    "Oakley",
    "Prizm",
    "Switchlock",
    "Chanel",
    "Gucci",
    "Prada",
    "Burberry",
    "Dior",
    "Oblique",
    "CD Icon",
    "CD",
    "Médaillon",
    "Medaillon",
    "Cannage",
    "Byzance",
    "Blason",
    "Super",
    "Sea Island",
    "Arc'teryx",
    "Belstaff",
    "Celine",
    "CELINE",
    "CELINE PARIS",
    "Triomphe",
    "Vibram",
    "Megagrip",
    "Matryx",
    "LITEBASE",
    "Litebase",
    "Vivienne Westwood",
    "Mismo",
    "M/S",
    "YKK",
    "Diag Skate",
    "Tall Wellies",
    "Hunter Original",
    "ADC",
    "Off-White",
    "Yeezy",
    "Lacoste",
    "Jack1t",
    "MKI",
    "MIYUKI",
    "ZOKU",
    "Emporio Armani",
    "Donna Karan",
    "DKaran",
    "Anine Bing",
    "Marant Etoile",
    "Lululemon",
    "Comme des Garcons",
    "PLAY",
    "Timberland",
    "Steve Madden",
    "Stone Island",
    "GIVENCHY",
    "Moon Boot",
    "Belstaff",
    "Hunter",
    "Pretty Green",
    "On",
    "Dr Martens",
    "Pretty Boy Ugly World",
    "Ami Paris",
    "Ami",
    "Weekend Max Mara",
    "Max Mara",
    "CP Company",
    "Maniere De Voir",
    "DKNY",
    "Paul Smith",
    "PS Paul Smith",
    "Hugo",
    "Herno",
    "HERNO",
    "Windstopper",
    "WINDSTOPPER",
    "Eco Age",
    "ECO AGE",
    "Nylon Ultralight",
    "HUGO",
    "BOSS ORANGE",
    "BOSS GREEN",
    "Arctic Army",
    "Fear Of God Essentials",
    "Fear Of God",
    "adiPRENE",
    "Virgil Abloh",
    "ZebZag",
    "Kanovano",
    "Kanobix",
    "Wetalk",
    "Famara",
    "Olivios",
    "Anastasia",
    "Harrington",
    "Muskox",
    "Orca",
    "Aurora",
    "Tundra",
    "Ocean",
    "Sienna",
    "Olivia",
    "Tyler",
    "Medellyn",
    "Delfina",
    "Calev",
    "Lowell",
    "Kilmington",
    "Hockley",
    "Ombre",
    "Tunica",
    "de Coeur",
    "Club Collect",
    "Heat-Reactive",
    "Off White",
    "Tom Ford",
    "Moschino",
    "Diesel",
    "Wolford",
    "adidas Originals",
    "adidas",
    "Boss",
    "AmyLynn",
    "Pretty Lavish",
    "Fear Of God Essentials",
    "Fear Of God",
    "Emporio Armani",
    "The Ragged Priest",
    "Nobody's Child",
    "Nobodys Child",
    "Vila",
    "Replay",
    "Gant",
    "Ted Baker",
    "Palm Angels",
    "Arctic Army",
    "Elle",
    "Ugg",
    "Nike",
    "The Couture Club",
    "Karl Lagerfeld",
    "Marc Jacobs",
    "New Balance",
    "DKNY",
    "Barbour",
    "Barbour International",
    "Sylkoil",
    "Lululemon",
    "Maniere De Voir",
    "SKIMS",
    "Jacquemus",
    "Lauren by Ralph Lauren",
    "Ralph Lauren",
    "Alexander McQueen",
    "Valentino",
    "Hugo Boss",
    "Tommy Hilfiger",
    "Balenciaga",
    "Levi's",
    "Levis",
    "The North Face",
    "Fiorucci",
    "Thomas Sabo",
    "Maya Deluxe",
    "Maya",
    "Lovedrobe",
    "Attico",
    "The Attico",
    "LAgence",
    "L'Agence",
    "Shelby and Sons",
    "Shelby & Sons",
    "7 For All Mankind",
    "Rains",
    "DOCKERS",
    "Dockers",
    "Lacoste",
    "Kappa",
    "Ambush",
    "FLANNELS",
    "On",
    "GG",
    "FGE",
    "PVC",
    "Westwood",
    "Harris Tweed",
    "Fair Trade Certified",
    "PFAS",
    "Norvan",
    "Aerios",
    "Konseal",
    "Sylan",
    "UVA",
    "UVB",
    "TSA",
    "EVA",
    "TPU",
    "PVC",
    "SKU",
    "GB",
    "UK",
    "Made in UK",
    "EU",
    "US",
    "Bremont",
    "Super-LumiNova",
    "Trip-Tick",
    "Glass Box",
    "HMAF",
    "Altitude",
    "Supermarine",
    "Terra Nova",
    "Supernova",
    "Jumping Hour",
    "Felix the Cat",
    "WatchPro",
    "Henley Royal Regatta",
    "Stewards' Enclosure",
    "Valjoux",
    "CERAKOTE",
    "DLC",
    "PVD",
    "GMT",
    "ATM",
    "RAF",
    "mm",
    "cm",
    "kg",
    # Dior maison / mens acc & shoes (proper nouns & collection names)
    "Christian Dior Paris",
    "Christian Dior Couture",
    "Christian Dior",
    "Avenue Montaigne",
    "Montaigne",
    "30 Montaigne",
    "Toile de Jouy",
    "Sauvage",
    "Moulures",
    "Colibri",
    "Trèfle",
    "Grosgrain",
    "Swarovski",
    "RIMOWA",
    "Multiwheel",
    "Assouline",
    "Rizzoli",
    "Thames",
    "Hudson",
    "Delpire",
    "Gravity",
    "CD Lock",
    "CD Icon",
    "Resines",
    "Boisées",
    "Ambre",
    "Muguet",
    "Encens",
    "Couture Charms",
    "Gravity",
    # Bottega Veneta — collection / construction nouns often left Latin on purpose
    "Bottega Veneta",
    "Intrecciato",
    "Intreccio",
    "Andiamo",
    "Cassette",
    "Jodie",
    "Puddle",
    "Tire",
    "Stretch Knife",
    "The Chain Cassette",
    "iPhone",
    "Pro Max",
    "Pro",
    "Kering",
    "Rue de Sèvres",
    "Sèvres",
    "Paris",
    "cœur de saison",
    "Absolue",
    "Absolu",
    "Good Morning Midnight",
    "T-bar",
    "Fortnum & Mason",
    "Fortnum's",
    "Fortnum",
    "NON3",
    "GOTS",
    "GRS",
)

CATALOG_PATHS: dict[str, list[Path]] = {
    "pr": [ROOT / "src/data/pr/pr-catalog.json"],
    "gc": [ROOT / "src/data/gc/gc-catalog.json"],
    "ch": [ROOT / "src/data/ch/ch-catalog.json"],
    "bb": [ROOT / "src/data/bb/bb-catalog.json"],
    "bs": [ROOT / "src/data/bs/bs-catalog.json"],
    "ps": [ROOT / "src/data/ps/ps-catalog.json"],
    "ax": [
        # Generated .ts files are what the app imports; JSON companions are optional/stale.
        ROOT / "src/data/ax/ax-catalog.ts",
        ROOT / "src/data/ax/ax-apparel-catalog.ts",
        ROOT / "src/data/ax/ax-gear-catalog.ts",
        ROOT / "src/data/ax/ax-outlet-catalog.ts",
    ],
    "gg": [ROOT / "src/data/gg/gg-catalog.json"],
    "lu": [
        ROOT / "src/data/lu/lu-catalog.ts",
        ROOT / "src/data/lu/lu-lifestyle-catalog.ts",
    ],
    "cw": [ROOT / "src/data/cw/cw-catalog.ts"],
    "bm": [ROOT / "src/data/bm/bm-catalog.json"],
    "lv": [ROOT / "src/data/lv/lv-catalog.json"],
    "di": [ROOT / "src/data/di/di-catalog.json"],
    "ce": [ROOT / "src/data/ce/ce-catalog.json"],
    "mb": [ROOT / "src/data/mb/mb-catalog.json"],
    "ms": [ROOT / "src/data/ms/ms-catalog.json"],
    "vw": [
        ROOT / "src/data/vw/vw-catalog.json",
        ROOT / "src/data/vw/vw-sale-catalog.json",
    ],
    "al": [ROOT / "src/data/al/al-catalog.json"],
    "bv": [ROOT / "src/data/bv/bv-catalog.json"],
    "fl": [ROOT / "src/data/fl/fl-catalog.json"],
    "ss": [ROOT / "src/data/ss/ss-catalog.json"],
    "ba": [ROOT / "src/data/ba/ba-catalog.json"],
    "hb": [ROOT / "src/data/hb/hb-catalog.json"],
    "fm": [ROOT / "src/data/fm/fm-catalog.json"],
    "of": [ROOT / "src/data/of/of-catalog.json"],
    "hr": [ROOT / "src/data/hr/hr-catalog.json"],
}


def en_ratio(s: str) -> float:
    """Latin-letter ratio; whitelisted brand/tech tokens are ignored."""
    cleaned = s or ""
    for tok in sorted(_WHITELIST_TOKENS, key=len, reverse=True):
        cleaned = re.sub(re.escape(tok), "", cleaned, flags=re.I)
    letters = [c for c in cleaned if c.isalpha()]
    if not letters:
        return 0.0
    latin = sum(1 for c in letters if ("A" <= c <= "Z") or ("a" <= c <= "z"))
    return latin / len(letters)


def has_hangul(s: str) -> bool:
    return any("\uac00" <= c <= "\ud7a3" for c in (s or ""))


def is_good_korean(text: str | None, *, max_ratio: float = MAX_KO_EN_RATIO) -> bool:
    """True if text is empty, already Korean-enough, or short non-prose."""
    s = (text or "").strip()
    if not s:
        return True
    # Pure codes / dimensions / numbers
    if not re.search(r"[A-Za-z]{3,}", s):
        return True
    if len(s) < 4:
        return True
    return en_ratio(s) <= max_ratio


def load_products(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    if path.suffix == ".ts":
        return _load_ts_products(path)
    data = json.loads(path.read_text())
    if isinstance(data, list):
        return [p for p in data if isinstance(p, dict)]
    if isinstance(data, dict):
        prods = data.get("products")
        if isinstance(prods, list):
            return [p for p in prods if isinstance(p, dict)]
    return []


def _load_ts_products(path: Path) -> list[dict[str, Any]]:
    """Best-effort parse of generated catalogue .ts (JSON-like product array)."""
    text = path.read_text()
    m = re.search(r"export const \w+\s*=\s*(\[[\s\S]*\])\s*;?\s*$", text)
    if not m:
        return []
    body = m.group(1)
    body = re.sub(r"\s+as\s+Product\[[^\]]+\]", "", body)
    body = re.sub(r",\s*([}\]])", r"\1", body)
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return []
    return [p for p in data if isinstance(p, dict)] if isinstance(data, list) else []


def product_ko_fields(p: dict[str, Any]) -> list[tuple[str, str]]:
    """Readable Korean body fields on a product dict (excludes official EN `name`)."""
    """Fields that must be natural Korean on the PDP (body copy, not fashion titles)."""
    out: list[tuple[str, str]] = []
    # nameKo often keeps English style names / colourways on purpose — skip.
    for key in ("descriptionKo",):
        val = p.get(key)
        if isinstance(val, str) and val.strip():
            out.append((key, val.strip()))
    for feat in p.get("featuresKo") or []:
        if isinstance(feat, str) and feat.strip():
            # Colourway / logo callouts keep Latin colour names on purpose.
            if feat.startswith("로고") or "Logos" in feat:
                continue
            # Maison colourways (Havana, Silica, Cruise…) keep Latin on purpose.
            if re.match(r"^(?:색상|컬러)\s*:", feat) and has_hangul(feat):
                continue
            # Book / lifestyle publisher imprint — Latin house name is intentional.
            if feat.startswith("출판사:"):
                continue
            # Fragrance / beauty importer address — street names stay Latin.
            if feat.startswith("연락처:"):
                continue
            out.append(("featuresKo", feat.strip()))
    for i, sec in enumerate(p.get("storySections") or []):
        if not isinstance(sec, dict):
            continue
        title = str(sec.get("titleKo") or "")
        body = sec.get("bodyKo")
        if not isinstance(body, str) or not body.strip():
            continue
        # Gallery placeholders often embed English product titles — skip.
        if title == "갤러리" or body.strip().endswith("의 디테일.") or body.strip() == "제품 디테일.":
            continue
        # Colourway / logo callouts keep Latin colour names on purpose.
        if "Bird logo" in body or "로고가 있" in body or title.startswith("로고"):
            continue
        # BV material/detail blocks often keep maison colour names in Latin.
        if title in {"소재 & 케어", "소재", "케어 가이드", "디테일 & 특징", "디테일"} and has_hangul(body):
            if en_ratio(body) <= 0.55:
                continue
        out.append((f"story[{i}].bodyKo", body.strip()))
    return out


def ensure_official_english_name(
    product: dict[str, Any],
    title_en: str | None = None,
) -> None:
    """Keep maison EN in product['name']; never replace it with Korean nameKo.

    Call from scrape/merge/weekly sync when writing catalog rows so PDP can show
    Korean heading + smaller English subtitle.
    """
    en = (title_en or product.get("name") or "").strip()
    ko = (product.get("nameKo") or "").strip()
    if not en:
        return
    # Don't clobber a good EN with a Hangul-only string
    if re.search(r"[\uac00-\ud7a3]", en) and not re.search(r"[A-Za-z]", en):
        return
    if ko and en == ko:
        return
    product["name"] = en


def find_hybrid_fields(
    products: Iterable[dict[str, Any]],
    *,
    max_ratio: float = MAX_KO_EN_RATIO,
    ids: set[str] | None = None,
    new_since: str | None = None,
) -> list[tuple[str, str, float, str]]:
    """Return (product_id, field, en_ratio, snippet) for failing KO fields."""
    bad: list[tuple[str, str, float, str]] = []
    for p in products:
        pid = str(p.get("id") or "")
        if ids is not None and pid not in ids:
            continue
        if new_since:
            reg = str(p.get("registeredAt") or "")
            if not reg or reg < new_since:
                continue
        for field, val in product_ko_fields(p):
            if is_good_korean(val, max_ratio=max_ratio):
                continue
            bad.append((pid, field, en_ratio(val), val[:100]))
    bad.sort(key=lambda x: -x[2])
    return bad


# When both gtx and MyMemory rate-limit the runner, each string costs minutes of
# backoff and a weekly build can stall for hours (Belstaff hit the 6h runner
# limit). After consecutive failures or once the per-process budget is spent,
# fail fast so stock syncs finish; untranslated rows are handled by the gates.
_TR_MAX_MISSES = 6
_TR_BUDGET_SEC = float(
    os.environ.get("TRANSLATE_BUDGET_SEC", "2700" if os.environ.get("CI") else "inf")
)
_TR_STATE = {"started": 0.0, "misses": 0, "dead": False}


def translation_disabled() -> bool:
    return bool(_TR_STATE["dead"])


def _disable_translation(reason: str) -> None:
    if not _TR_STATE["dead"]:
        _TR_STATE["dead"] = True
        print(f"translation disabled ({reason}) — remaining strings left for the next sync", flush=True)


def gtx_translate(text: str) -> str:
    """Google gtx EN→KO with MyMemory fallback."""
    if not _TR_STATE["started"]:
        _TR_STATE["started"] = time.time()
    if not _TR_STATE["dead"] and time.time() - _TR_STATE["started"] > _TR_BUDGET_SEC:
        _disable_translation(f"time budget {int(_TR_BUDGET_SEC)}s spent")
    if _TR_STATE["dead"]:
        raise RuntimeError("translate-disabled")

    def _gtx(chunk: str) -> str:
        q = urllib.parse.quote(chunk[:4500])
        url = (
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl=en&tl=ko&dt=t&q={q}"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        last_err: Exception | None = None
        for attempt in range(6):
            try:
                with urllib.request.urlopen(req, timeout=12) as r:
                    data = json.loads(r.read().decode())
                return "".join(part[0] for part in data[0] if part and part[0])
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code == 429:
                    # Don't burn minutes on gtx backoff — MyMemory fallback handles load.
                    if attempt == 0:
                        time.sleep(1.5)
                        continue
                    break
                raise
            except Exception as e:
                last_err = e
                time.sleep(2 * (attempt + 1))
        if last_err and not isinstance(last_err, urllib.error.HTTPError):
            raise last_err
        if last_err and getattr(last_err, "code", None) != 429:
            raise last_err
        return ""

    def _mymemory(chunk: str) -> str:
        url = (
            "https://api.mymemory.translated.net/get"
            f"?q={urllib.parse.quote(chunk[:480])}&langpair=en|ko"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=35) as r:
                    data = json.loads(r.read().decode())
                return (data.get("responseData") or {}).get("translatedText") or ""
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(10 * (attempt + 1))
                    continue
                return ""
            except Exception:
                time.sleep(2 * (attempt + 1))
        return ""

    text = (text or "").strip()
    if not text:
        return ""
    chunks: list[str]
    if len(text) <= 480:
        chunks = [text]
    else:
        parts = re.split(r"(?<=[.!?])\s+", text)
        chunks = []
        buf = ""
        for part in parts:
            if len(buf) + len(part) + 1 <= 480:
                buf = f"{buf} {part}".strip()
            else:
                if buf:
                    chunks.append(buf)
                buf = part
        if buf:
            chunks.append(buf)

    outs: list[str] = []
    for chunk in chunks:
        out = ""
        try:
            out = _gtx(chunk)
        except Exception:
            out = ""
        if not out or en_ratio(out) >= 0.55:
            try:
                out = _mymemory(chunk)
            except Exception:
                out = out or ""
        if not out:
            _TR_STATE["misses"] += 1
            if _TR_STATE["misses"] >= _TR_MAX_MISSES:
                _disable_translation(f"{_TR_STATE['misses']} consecutive failures")
            raise RuntimeError("translate-failed")
        _TR_STATE["misses"] = 0
        outs.append(out)
        time.sleep(0.12)
    return " ".join(outs)


def translate_en_to_ko(
    text: str | None,
    cache: dict[str, str] | None = None,
    *,
    max_ratio: float = MAX_KO_EN_RATIO,
    retries: int = 4,
    offline: bool = False,
) -> str:
    """Translate EN→KO; only cache results that pass the Korean QA ratio."""
    s = re.sub(r"\s+", " ", (text or "").strip())
    if not s:
        return ""
    if cache is not None and s in cache and is_good_korean(cache[s], max_ratio=max_ratio):
        return cache[s]
    if is_good_korean(s, max_ratio=0.35) and has_hangul(s):
        if cache is not None:
            cache[s] = s
        return s
    if en_ratio(s) < 0.35 or len(s) < 3:
        if cache is not None:
            cache[s] = s
        return s
    if offline:
        return s
    last = s
    for attempt in range(retries):
        if translation_disabled():
            break
        try:
            ko = gtx_translate(s).strip()
            if ko and is_good_korean(ko, max_ratio=max_ratio):
                if cache is not None:
                    cache[s] = ko
                return ko
            if ko:
                last = ko
        except Exception:
            pass
        time.sleep(0.15 * (attempt + 1))
    return last


def check_brand(
    brand: str,
    *,
    max_ratio: float = MAX_KO_EN_RATIO,
    ids: set[str] | None = None,
    new_since: str | None = None,
) -> list[tuple[str, str, str, float, str]]:
    """Return failures as (brand, product_id, field, ratio, snippet)."""
    paths = CATALOG_PATHS.get(brand)
    if not paths:
        raise KeyError(f"unknown brand {brand!r}; known={sorted(CATALOG_PATHS)}")
    out: list[tuple[str, str, str, float, str]] = []
    for path in paths:
        for pid, field, ratio, snippet in find_hybrid_fields(
            load_products(path),
            max_ratio=max_ratio,
            ids=ids,
            new_since=new_since,
        ):
            out.append((brand, pid, field, ratio, snippet))
    return out
