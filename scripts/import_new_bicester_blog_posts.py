#!/usr/bin/env python3
"""Add europenewlove posts published after the Bicester batch already on Briq.

Posts already linked from bo-catalog.json stay untouched. A later post for a
smartstore SKU that is already on Briq does not create a second product.

  python3 scripts/import_new_bicester_blog_posts.py --dry-run
  python3 scripts/import_new_bicester_blog_posts.py
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from curl_cffi import requests
from PIL import Image

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from blog_photo_bytes import (
    blog_photo_suffix,
    displayed_photo_url,
    download_blog_photo,
    save_blog_photo,
)
from blog_photo_overrides import (
    apply_blog_photo_override,
    filter_blog_photo_urls,
    locked_gallery_names,
)

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "src/data/bo/bo-catalog.json"
PUBLIC = ROOT / "public/products/bo-pdp"
HTML = Path("/tmp/bo-new-html")
REPORT = Path("/tmp/bo-new-parse.json")

BRANDS = [
    ("로렌 랄프로렌", "lauren-by-ralph-lauren"),
    ("폴로 랄프로렌", "polo-ralph-lauren"),
    ("비비안웨스트우드", "vivienne-westwood"),
    ("비비안 웨스트우드", "vivienne-westwood"),
    ("돌체앤가바나", "dolce-gabbana"),
    ("돌체 앤 가바나", "dolce-gabbana"),
    ("씨피컴퍼니", "cp-company"),
    ("씨피 컴퍼니", "cp-company"),
    ("스톤아일랜드", "stone-island"),
    ("스톤 아일랜드", "stone-island"),
    ("골든구스", "golden-goose"),
    ("골든 구스", "golden-goose"),
    ("꼼데가르송", "comme-des-garcons"),
    ("버켄스탁", "birkenstock"),
    ("몽블랑", "montblanc"),
    ("벨스타프", "belstaff"),
    ("올세인츠", "all-saints"),
    ("폴스미스", "paul-smith"),
    ("폴 스미스", "paul-smith"),
    ("휴고보스", "hugo-boss"),
    ("휴고 보스", "hugo-boss"),
    ("테드베이커", "ted-baker"),
    ("테드 베이커", "ted-baker"),
    ("스와로브스키", "swarovski"),
    ("스와치", "swatch"),
    ("록시땅", "loccitane"),
    ("롱샴", "longchamp"),
    ("멀버리", "mulberry"),
    ("무스너클스", "moose-knuckles"),
    ("무스너클", "moose-knuckles"),
    ("무스 너클", "moose-knuckles"),
    ("버버리", "burberry"),
    ("구찌", "gucci"),
    ("라코스테", "lacoste"),
    ("바버 인터내셔널", "barbour-international"),
    ("바버", "barbour"),
    ("가니", "ganni"),
    ("겐조", "kenzo"),
    ("토즈", "tods"),
    ("포트넘앤메이슨", "fortnum-mason"),
    ("포트넘 앤 메이슨", "fortnum-mason"),
    ("에르노", "herno"),
    ("호간", "hogan"),
    ("헌터", "hunter"),
    ("프라다", "prada"),
    ("어그", "ugg"),
    ("보스", "boss"),
    ("아르켓", "arket"),
    ("미우미우", "miu-miu"),
    ("발망", "balmain"),
    ("코스", "cos"),
    ("아디다스", "adidas"),
    ("아미", "ami"),
    ("타미힐피거", "tommy-hilfiger"),
    ("타미 힐피거", "tommy-hilfiger"),
    ("프라이마크", "primark"),
    ("드래곤디퓨전", "dragon-diffusion"),
    ("드래곤 디퓨전", "dragon-diffusion"),
    ("애니빙", "anine-bing"),
    ("위켄드 막스마라", "weekend-max-mara"),
    ("위켄드막스마라", "weekend-max-mara"),
    ("피시스", "pieces"),
    ("몽클레어", "moncler"),
    ("모니카 비나더", "monica-vinader"),
    ("모니카비나더", "monica-vinader"),
    ("리저브드", "reserved"),
    ("더 잭슨스", "the-jacksons"),
    ("잭슨스", "the-jacksons"),
    ("이자벨마랑", "isabel-marant"),
    ("이자벨 마랑", "isabel-marant"),
    ("클락스", "clarks"),
    ("디젤", "diesel"),
    ("아쿠아 디 파르마", "acqua-di-parma"),
    ("아쿠아디파르마", "acqua-di-parma"),
]

SIZE_TOKEN = re.compile(
    r"(ONE\s*SIZE|ONESIZE|FREE|XS|S|M|L|XL|XXL|2XL|3XL|4XL|"
    r"\d+(?:\.\d+)?\s*(?:\(.*?\)|（.*?）)?|"
    r"UK\s*\d+|IT\s*\d+|EU\s*\d+)",
    re.I,
)


def fetch(url: str) -> str:
    response = requests.get(
        url,
        impersonate="chrome",
        timeout=40,
        headers={"Referer": "https://blog.naver.com/"},
    )
    response.raise_for_status()
    return response.text


def post_list() -> list[dict]:
    rows = []
    # Catalog already holds more posts than the old 450-row cap, so keep
    # paging until the feed ends or every uploaded log is in view.
    for page in range(1, 80):
        url = (
            "https://m.blog.naver.com/api/blogs/europenewlove/post-list"
            f"?categoryNo=0&itemCount=30&page={page}"
        )
        data = json.loads(fetch(url))
        items = data.get("result", {}).get("items") or []
        if not items:
            break
        rows.extend(items)
        if len(rows) >= 2400:
            break
    return rows


def lines_of(raw: str) -> list[str]:
    body = raw[raw.find("se-main-container") :] if "se-main-container" in raw else raw
    parts = re.findall(
        r'class="se-text-paragraph[^"]*"[^>]*>\s*<span[^>]*>(.*?)</span>',
        body,
    )
    out = []
    for part in parts:
        text = html.unescape(re.sub("<[^>]+>", "", part)).strip()
        if text and text != "\u200b":
            out.append(text)
    return out


def image_urls(raw: str) -> list[str]:
    body = raw[raw.find("se-main-container") :] if "se-main-container" in raw else raw
    parts = re.split(r'<div class="se-component ', body)
    urls: list[str] = []
    for part in parts[1:]:
        kind = part.split('"', 1)[0]
        if "se-image" not in kind:
            continue
        url = displayed_photo_url(part)
        if not url:
            continue
        if url not in urls:
            urls.append(url)
    return urls


def clean_title(title: str) -> str:
    text = html.unescape(title or "").strip()
    text = re.sub(r"^#+\s*", "", text)
    text = re.sub(r"^\[(?:재고확보|국내배송|영국아울렛)\]\s*", "", text)
    # [-50%], [50%세일], [50%off], and partial leftovers like "세일]"
    text = re.sub(r"^\[?-?\d+%\s*(?:세일|off|OFF)?\]?\s*", "", text)
    text = re.sub(r"^세일\]\s*", "", text)
    text = re.sub(r"^off\]\s*", "", text, flags=re.I)
    text = re.sub(r"\s*\(-?\d+%\)\s*$", "", text)
    text = re.sub(r"\s*\(\d+%세일\)\s*$", "", text)
    return text.strip(" -")


def brand_of(name: str) -> tuple[str, str]:
    # Titles such as "바버 여성 인터내셔널 …" are Barbour International, not Barbour.
    if name.startswith("바버") and "인터내셔널" in name:
        return "바버 인터내셔널", "barbour-international"
    for label, slug in BRANDS:
        if name.startswith(label):
            canon = label.replace(" ", "")
            if label.startswith("폴로"):
                canon = "폴로 랄프로렌"
            elif label.startswith("로렌"):
                canon = "로렌 랄프로렌"
            elif label.startswith("비비안"):
                canon = "비비안웨스트우드"
            elif label.startswith("씨피"):
                canon = "씨피컴퍼니"
            elif label.startswith("골든"):
                canon = "골든구스"
            elif label.startswith("폴 ") or label == "폴스미스":
                canon = "폴스미스"
            elif label.startswith("휴고"):
                canon = "휴고보스"
            elif label.startswith("테드"):
                canon = "테드베이커"
            elif label.startswith("스톤"):
                canon = "스톤아일랜드"
            elif label.startswith("바버 인터내셔널"):
                canon = "바버 인터내셔널"
            elif label.startswith("위켄드"):
                canon = "위켄드 막스마라"
            elif label.startswith("포트넘"):
                canon = "포트넘 앤 메이슨"
            elif label.startswith("아쿠아"):
                canon = "아쿠아 디 파르마"
            return canon, slug
    first = name.split()[0] if name.split() else "브릭"
    slug = re.sub(r"[^a-z0-9]+", "-", first.lower()).strip("-") or "blog"
    return first, slug


def gender_of(name: str) -> str:
    if "남녀공용" in name or "키즈" in name or "걸즈" in name:
        return "bicester-unisex"
    if "여성" in name:
        return "bicester-women"
    if "남성" in name:
        return "bicester-men"
    return "bicester-unisex"


def _price_in(text: str) -> int | None:
    """Read 229,000원 or 71만원 / 145만 원 from a short blog window."""
    compact = re.sub(r"\s+", "", text)
    man = re.search(r"(\d+(?:\.\d+)?)만(?:원)?", compact)
    if man:
        return int(round(float(man.group(1)) * 10_000))
    won = re.search(r"([\d,]+)원", compact)
    if won:
        return int(won.group(1).replace(",", ""))
    return None


def blog_price(lines: list[str]) -> int | None:
    found = None
    for index, line in enumerate(lines):
        compact = re.sub(r"\s+", "", line)
        if (
            "가격" in line
            or "판매가" in line
            or "모든비용" in compact
            or re.fullmatch(r"[\d,]+원", compact)
            or re.fullmatch(r"\d+(?:\.\d+)?만원", compact)
        ):
            # Price can sit two lines below 가격 / 모든비용 포함.
            window = " ".join(lines[index : index + 4])
            parsed = _price_in(window)
            if parsed:
                found = parsed
    return found


def stored_price(blog: int) -> tuple[int, int]:
    target = round(blog * 0.97 / 1000) * 1000
    guess = round(target / 0.95)
    for delta in range(0, 80):
        for stored in (guess - delta, guess + delta):
            if stored > 0 and round(stored * 0.95 / 1000) * 1000 == target:
                return target, stored
    raise RuntimeError(f"no stored price for {blog}")


def duty_excluded(lines: list[str]) -> bool:
    text = "\n".join(lines)
    if re.search(r"관부가세.{0,12}(미포함|별도|구매자)", text):
        return True
    if "관부가세 발생" in text:
        return True
    return False


def split_sizes(blob: str) -> list[str]:
    blob = blob.strip().strip(",")
    if not blob:
        return []
    # "케이스 지름 25mm, 두께 7mm" is one watch size, not two options.
    if ("," in blob or "，" in blob) and not re.search(
        r"케이스|두께|가로|세로|지름", blob
    ):
        parts = re.split(r"[,，]", blob)
    else:
        parts = [blob]
    out = []
    for part in parts:
        item = part.strip().strip(",").strip()
        if not item or item in {"✔", "✔️", "✓"}:
            continue
        if len(item) > 64:
            continue
        if any(
            word in item
            for word in (
                "배송",
                "관부가세",
                "가격",
                "스마트스토어",
                "추가비용",
                "발송",
                "하세요",
                "입니다",
                "추천",
                "핸들",
                "무게",
                "성인",
            )
        ):
            continue
        if any(word in item for word in ("입으실", "충분히", "분들")):
            continue
        if (
            SIZE_TOKEN.search(item)
            or "cm" in item.lower()
            or re.search(r"국내\s*\d+", item)
            or re.search(r"\d+\s*ml", item, re.I)
        ):
            if item not in out:
                out.append(item)
    return out


def sizes_of(lines: list[str], title: str) -> list[str]:
    sizes: list[str] = []
    mode = False
    for line in lines:
        compact = re.sub(r"\s+", "", line)
        if line.startswith("추천사이즈") or compact.startswith("추천사이즈"):
            mode = False
            continue
        if (
            compact in {
                "사이즈",
                "사이즈:",
                "사이즈：",
                "구매가능사이즈",
                "국내배송사이즈",
                "허리사이즈",
                "허리사이즈:",
                "허리사이즈：",
                "용량",
                "용량:",
                "용량：",
            }
            or line.startswith("사이즈")
            or line.startswith("허리사이즈")
            or line.startswith("구매가능사이즈")
            or line.startswith("국내배송사이즈")
            or line.startswith("용량")
        ):
            mode = True
            rest = re.sub(
                r"^(?:구매가능|국내배송|허리)?(?:사이즈|용량)\s*[:：]?\s*",
                "",
                line,
            ).strip()
            if rest:
                sizes.extend(split_sizes(rest))
            continue
        if mode:
            if (
                line.startswith("가격")
                or line.startswith("판매가")
                or "스마트스토어" in line
                or "스마트 스토어" in line
                or line.startswith("http")
                or "관부가세" in line
                or line.startswith("배송비")
                or line.startswith("색상")
                or line.startswith("소재")
                or line.startswith("상품코드")
                or line.startswith("추천사이즈")
                or line.startswith("구성")
            ):
                if sizes:
                    mode = False
                continue
            if re.match(r"^(등\s*기장|총장|기장|가슴|어깨|소매)\s*[:：]", line):
                continue
            got = split_sizes(line)
            if got:
                sizes.extend(item for item in got if item not in sizes)
                continue
            if sizes and not re.fullmatch(r"[✔✔️✓\s]*", line):
                mode = False
            if any(word in line for word in ("입으실", "충분히", "분들")):
                mode = False
        else:
            # Shoe posts often list sizes with no 사이즈 heading.
            if re.match(r"^\d{2}(?:\.\d)?\s*[\(（]", line):
                got = split_sizes(line)
                sizes.extend(item for item in got if item not in sizes)
            elif re.search(r"UK\s*\d+", line, re.I):
                got = split_sizes(line)
                sizes.extend(item for item in got if item not in sizes)
            elif re.search(r"\d+\s*cm", line, re.I) and (
                "가로" in line or "높이" in line or "×" in line or " x " in line.lower()
            ):
                cleaned = line.strip()
                if cleaned not in sizes and len(cleaned) <= 64 and "핸들" not in cleaned:
                    sizes.append(cleaned)
    text = "\n".join(lines)
    if not sizes and re.search(r"원사이즈|ONE\s*SIZE|프리사이즈", text, re.I):
        sizes = ["ONE SIZE"]
    if not sizes and re.search(
        r"백|가방|지갑|벨트|머플러|목도리|비니|장갑|키링|시계|팔찌|브레이슬릿|귀걸이|향수|코롱|퍼퓸|뚜왈렛|기프트|숄더|토트|크로스|파우치|백팩|클러치|후드",
        title,
    ):
        sizes = ["ONE SIZE"]
    # Blog omitted the size. Keep one sellable option rather than inventing a size run.
    if not sizes:
        sizes = ["ONE SIZE"]
    return sizes


def color_size_pairs(lines: list[str]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    mode = False
    for line in lines:
        compact = re.sub(r"\s+", "", line)
        # A description can mention both 컬러 and 사이즈. Only a short heading
        # starts colour/size pairs.
        if (
            len(compact) <= 16
            and "사이즈" in compact
            and any(word in compact for word in ("색상", "칼라", "컬러"))
        ):
            mode = True
            continue
        if not mode:
            continue
        if line.startswith(("판매가", "가격", "소재", "관부", "배송", "네이버", "스마트")):
            break
        match = re.match(r"^(\S+)\s+(.+)$", line)
        if not match:
            continue
        color, size = match.group(1).strip(), match.group(2).strip()
        if color and size:
            pairs.append((color, size))
    if pairs:
        return pairs
    # "브라운" then "UK5 (245~250mm)", or "블랙 UK6(245)" on one line.
    pending = ""
    for line in lines:
        one = re.match(
            r"^(블랙|올리브|네이비|브라운|화이트|베이지|그레이|카키|레드|핑크)\s+(UK\s*\d+.*)$",
            line,
            re.I,
        )
        if one:
            pairs.append((one.group(1), one.group(2).strip().strip(",")))
            pending = ""
            continue
        if re.fullmatch(r"블랙|올리브|네이비|브라운|화이트|베이지|그레이|카키|레드|핑크", line):
            pending = line
            continue
        if pending and re.match(r"^UK\s*\d+", line, re.I):
            pairs.append((pending, line.strip().strip(",")))
            pending = ""
    return pairs


def colors_of(lines: list[str], title: str) -> list[str]:
    colors: list[str] = []
    for index, line in enumerate(lines):
        if line.startswith("색상"):
            rest = re.sub(r"^색상\s*[:：]?\s*", "", line).strip()
            if not rest and index + 1 < len(lines):
                rest = lines[index + 1].strip()
            if rest and not rest.startswith("사이즈"):
                # Slash is part of one colourway name (피그/뮤티드), not two options.
                for part in re.split(r"[,，]| 및 ", rest):
                    name = re.sub(r"\s*\(.*?\)\s*", "", part).strip()
                    if name and name not in colors and len(name) <= 24:
                        colors.append(name)
    if not colors:
        colors = ["기본"]
    return colors


def story(lines: list[str], excluded: bool) -> tuple[str, list[str]]:
    feats: list[str] = []
    paras: list[str] = []
    for line in lines:
        if line.startswith(("✔", "✔️", "✓")):
            feat = re.sub(r"^[✔✔️✓]\s*", "", line).strip()
            if (
                feat
                and feat not in feats
                and not any(word in feat for word in ("관부가세", "배송비", "추가비용", "모든비용"))
            ):
                feats.append(feat)
            continue
        if line.startswith("http") or "스마트스토어" in line or "스마트 스토어" in line:
            continue
        if line.startswith("가격") or "briq.kr" in line or "브릭" in line:
            continue
        compact = re.sub(r"\s+", "", line)
        if re.fullmatch(r"[\d,]+원", compact) or re.fullmatch(r"\d+(?:\.\d+)?만원", compact):
            continue
        if "관부가세" in line or "배송비" in line or "추가비용" in line or "모든비용" in line:
            continue
        if line.startswith(("사이즈", "허리사이즈", "용량", "색상", "소재", "상품코드", "구성")):
            cleaned = line.rstrip("✨").strip()
            if cleaned not in paras:
                paras.append(cleaned)
            continue
        if paras and (
            paras[-1].startswith(("사이즈", "허리사이즈", "용량", "색상", "구성"))
            or paras[-1].endswith(",")
            or re.search(r"\d+\s*ml", paras[-1], re.I)
        ):
            cleaned = line.rstrip("✨").strip()
            if cleaned and cleaned not in paras:
                paras.append(cleaned)
            continue
        if split_sizes(line) and len(line) < 28 and not re.fullmatch(r"[\d,\s]+", line):
            continue
        cleaned = line.rstrip("✨").strip()
        if len(cleaned) < 2 or cleaned in paras or cleaned in {"✔", "✔️", "✓"}:
            continue
        paras.append(cleaned)
    duty = (
        "관부가세가 미포함된 제품입니다."
        if excluded
        else "관부가세가 포함된 제품입니다."
    )
    return "\n".join([*paras, duty]), feats


def smartstore_sku(raw: str) -> str | None:
    match = re.search(r"smartstore\.naver\.com/[^/\"']+/products/(\d+)", raw)
    return match.group(1) if match else None


def slug_size(size: str) -> str:
    text = re.sub(r"[^0-9A-Za-z가-힣]+", "-", size).strip("-").lower()
    return text[:40] or "one"


def write_card_thumb(src: Path, dest: Path) -> None:
    with Image.open(src) as image:
        image = image.convert("RGB")
        scale = max(1600 / image.width, 2000 / image.height)
        resized = image.resize(
            (
                max(1600, round(image.width * scale)),
                max(2000, round(image.height * scale)),
            ),
            Image.Resampling.LANCZOS,
        )
        left = (resized.width - 1600) // 2
        top = (resized.height - 2000) // 2
        cropped = resized.crop((left, top, left + 1600, top + 2000))
        dest.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(dest, format="JPEG", quality=86, optimize=True, progressive=True)


def load_post(log: str) -> str:
    HTML.mkdir(parents=True, exist_ok=True)
    path = HTML / f"{log}.html"
    if path.exists() and path.stat().st_size > 1000:
        return path.read_text(errors="replace")
    raw = fetch(
        f"https://blog.naver.com/PostView.naver?blogId=europenewlove&logNo={log}"
    )
    path.write_text(raw)
    return raw


def parse_report_list(blob: str | list[str]) -> list[str]:
    if isinstance(blob, list):
        parts = blob
    else:
        parts = [p.strip() for p in re.split(r"[,，]", blob or "") if p.strip()]
    out: list[str] = []
    for part in parts:
        item = part.strip().strip(",").strip()
        if not item or item == "-":
            continue
        if len(item) > 64:
            continue
        if item not in out:
            out.append(item)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--targets-json",
        help=(
            "JSON rows with logNo, salePrice, storeId, dutyExcluded; "
            "optional colors/sizes/title/storeUrl. Imports those posts only."
        ),
    )
    parser.add_argument(
        "--refresh-html",
        action="store_true",
        help="Re-fetch PostView HTML even when /tmp cache exists.",
    )
    args = parser.parse_args()

    catalog = json.loads(CAT.read_text())
    known_logs = set()
    known_skus = {}
    for product in catalog:
        match = re.search(r"(\d+)$", product.get("sourceUrl") or "")
        if match:
            known_logs.add(match.group(1))
        if product.get("sku"):
            known_skus[str(product["sku"])] = product["id"]

    targets_by_log: dict[str, dict] = {}
    if args.targets_json:
        targets = json.loads(Path(args.targets_json).read_text())
        todo = []
        for row in targets:
            log = str(row["logNo"])
            targets_by_log[log] = row
            if args.refresh_html:
                cached = HTML / f"{log}.html"
                if cached.exists():
                    cached.unlink()
            if log in known_logs:
                continue
            store_id = str(row.get("storeId") or "")
            if store_id and store_id in known_skus:
                continue
            todo.append(
                {
                    "logNo": log,
                    "titleWithInspectMessage": row.get("title") or "",
                    "addDate": 0,
                }
            )
        print(
            "targets",
            len(targets),
            "todo",
            len(todo),
            "skipped",
            len(targets) - len(todo),
            flush=True,
        )
    else:
        posts = post_list()
        uploaded_times = [
            int(item["addDate"])
            for item in posts
            if str(item["logNo"]) in known_logs
        ]
        if len(uploaded_times) < len(known_logs):
            raise SystemExit(
                f"feed only matched {len(uploaded_times)} of {len(known_logs)} uploaded posts"
            )
        cutoff = max(uploaded_times)
        todo = []
        for item in posts:
            log = str(item["logNo"])
            if log in known_logs:
                continue
            if int(item["addDate"]) <= cutoff:
                continue
            todo.append(item)
        todo.sort(key=lambda item: int(item["addDate"]))
        print("cutoff", cutoff, "new posts", len(todo), flush=True)

    parsed = []
    problems = []

    def work(item: dict) -> dict:
        log = str(item["logNo"])
        target = targets_by_log.get(log) or {}
        raw = load_post(log)
        lines = lines_of(raw)
        title = clean_title(
            item.get("titleWithInspectMessage") or target.get("title") or ""
        )
        price = target.get("salePrice") or blog_price(lines)
        pairs = color_size_pairs(lines)
        sizes = sizes_of(lines, title)
        colors = colors_of(lines, title)
        report_sizes = parse_report_list(target.get("sizes") or [])
        report_colors = parse_report_list(target.get("colors") or [])
        if report_sizes:
            sizes = report_sizes
        if report_colors:
            colors = report_colors
        if pairs:
            colors = []
            sizes = []
            for color, size in pairs:
                if color not in colors:
                    colors.append(color)
                if size not in sizes:
                    sizes.append(size)
        photos = image_urls(raw)
        sku = str(target.get("storeId") or "") or smartstore_sku(raw)
        brand, slug = brand_of(title)
        product_id_guess = f"bo-{slug}-{sku or log}"
        photos = filter_blog_photo_urls(known_skus.get(sku or "") or product_id_guess, photos)
        duty = (
            bool(target["dutyExcluded"])
            if "dutyExcluded" in target
            else duty_excluded(lines)
        )
        row = {
            "logNo": log,
            "title": title,
            "brand": brand,
            "slug": slug,
            "sku": sku,
            "price": price,
            "sizes": sizes,
            "colors": colors,
            "photos": len(photos),
            "photoUrls": photos,
            "pairs": pairs,
            "dutyExcluded": duty,
            "lines": lines,
            "existingId": known_skus.get(sku or ""),
            "storeUrl": target.get("storeUrl") or "",
        }
        missing = []
        if not title:
            missing.append("title")
        if not price:
            missing.append("price")
        if not sizes:
            missing.append("sizes")
        if sizes == ["ONE SIZE"] and not re.search(
            r"사이즈|원사이즈|ONE SIZE|cm|UK",
            "\n".join(lines),
            re.I,
        ):
            row_note = "blog-size-missing"
        else:
            row_note = ""
        if not photos:
            missing.append("photos")
        row["missing"] = missing
        row["note"] = row_note
        return row

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(work, item) for item in todo]
        for future in as_completed(futures):
            row = future.result()
            parsed.append(row)
            if row["missing"]:
                problems.append(row)
    parsed.sort(key=lambda row: row["logNo"])
    REPORT.write_text(json.dumps(parsed, ensure_ascii=False, indent=2))
    missing_size = [row for row in parsed if row.get("note") == "blog-size-missing"]
    print("parsed", len(parsed), "problems", len(problems), "blog size missing", len(missing_size), flush=True)
    for row in missing_size:
        print("NO SIZE", row["logNo"], row["title"][:50], flush=True)
    for row in problems[:30]:
        print("MISSING", row["logNo"], row["missing"], row["title"][:50], flush=True)
    if args.dry_run:
        return
    if problems:
        raise SystemExit("parse problems, catalog not changed")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    added = []
    reused = []
    seen_new_sku: dict[str, str] = {}
    for row in parsed:
        sku = row["sku"] or row["logNo"]
        if row["existingId"]:
            reused.append({"logNo": row["logNo"], "id": row["existingId"], "title": row["title"]})
            continue
        if sku in seen_new_sku:
            reused.append({"logNo": row["logNo"], "id": seen_new_sku[sku], "title": row["title"]})
            continue
        product_id = f"bo-{row['slug']}-{sku}"
        if any(product["id"] == product_id for product in catalog):
            reused.append({"logNo": row["logNo"], "id": product_id, "title": row["title"]})
            continue
        folder = PUBLIC / product_id
        paths = []
        photo_urls = filter_blog_photo_urls(product_id, row["photoUrls"])
        locked_names = locked_gallery_names(product_id)
        for index, url in enumerate(photo_urls, 1):
            data = download_blog_photo(url)
            if locked_names and index <= len(locked_names):
                dest = folder / locked_names[index - 1]
            else:
                dest = folder / f"{index}{blog_photo_suffix(data)}"
            save_blog_photo(data, dest)
            paths.append(f"/products/bo-pdp/{product_id}/{dest.name}")
        thumb_paths = []
        for rel in paths:
            src = folder / Path(rel).name
            dest = folder / f"thumb-{src.stem}.jpg"
            write_card_thumb(src, dest)
            thumb_paths.append(f"/products/bo-pdp/{product_id}/{dest.name}")
        display, stored = stored_price(row["price"])
        description, feats = story(row["lines"], row["dutyExcluded"])
        colors = row["colors"]
        sizes = row["sizes"]
        pairs = [tuple(pair) for pair in row.get("pairs") or []]
        variants = []
        color_index = {color: f"c{index}" for index, color in enumerate(colors)}
        option_rows = pairs or [(color, size) for color in colors for size in sizes]
        for color, size in option_rows:
            key = color_index.get(color, "c0")
            variants.append(
                {
                    "id": f"{product_id}-{key}-{slug_size(size)}",
                    "name": f"{row['brand']} {sku} — {color} — {size}",
                    "nameKo": f"{row['title']} — {color} — {size}",
                    "sku": f"{sku}-{key.upper()}-{slug_size(size).upper()}",
                    "price": stored,
                    "image": thumb_paths[0],
                    "images": paths,
                    "hoverImage": thumb_paths[1] if len(thumb_paths) > 1 else thumb_paths[0],
                    "inStock": True,
                    "colorKey": key,
                    "color": color,
                    "colorNameKo": color,
                    "size": size,
                }
            )
        gender = gender_of(row["title"])
        product = {
            "id": product_id,
            "name": f"{row['brand']} {sku}",
            "nameKo": row["title"],
            "brand": row["brand"],
            "price": stored,
            "category": "luxury",
            "subcategory": gender,
            "tags": [
                "bicester",
                "영국비스터빌리지아울렛",
                gender.replace("bicester-", ""),
                row["brand"],
                f"ss-{sku}",
            ],
            "descriptionKo": description,
            "featuresKo": feats,
            "image": thumb_paths[0],
            "images": paths,
            "hoverImage": thumb_paths[1] if len(thumb_paths) > 1 else thumb_paths[0],
            "inStock": True,
            "sku": sku,
            "color": colors[0],
            "colorNameKo": colors[0],
            "shopColorKey": "c0",
            "sourceUrl": f"https://m.blog.naver.com/europenewlove/{row['logNo']}",
            "registeredAt": now,
            "badge": "New",
            "accent": "#1a1a1a",
            "variants": variants,
        }
        apply_blog_photo_override(product)
        catalog.append(product)
        seen_new_sku[sku] = product_id
        added.append(
            {
                "id": product_id,
                "logNo": row["logNo"],
                "title": row["title"],
                "blogPrice": row["price"],
                "display": display,
                "stored": stored,
                "photos": row["photos"],
                "storeUrl": row.get("storeUrl") or "",
                "briqUrl": f"https://www.briq.kr/product/{product_id}",
                "dutyExcluded": row["dutyExcluded"],
            }
        )
        print("added", product_id, row["title"][:40], flush=True)

    CAT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    Path("/tmp/bo-new-added.json").write_text(
        json.dumps({"added": added, "reused": reused}, ensure_ascii=False, indent=2)
    )
    print("added", len(added), "reused", len(reused), "catalog", len(catalog))


if __name__ == "__main__":
    main()
