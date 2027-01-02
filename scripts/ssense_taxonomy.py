#!/usr/bin/env python3
"""SSENSE → Briq category taxonomy and classifier.

The Briq tree mirrors SSENSE UK navigation (women / men / everything else,
then clothing, shoes, bags, accessories, and the leaf PLPs). Classification
uses the PDP ``newCategory.seoKeyword`` plus the product URL gender, so a
later full import can land every SKU without restructuring.
"""
from __future__ import annotations

from typing import Iterable

# Leaf seoKeyword (SSENSE) → Briq leaf slug used after ss-{gender}-
KEYWORD_TO_LEAF: dict[str, str] = {
    # Women clothing
    "activewear": "activewear",
    "dresses": "dresses",
    "long-dresses": "dresses",
    "midi-dresses": "dresses",
    "mini-dresses": "dresses",
    "gowns": "dresses",
    "jackets": "jackets-coats",
    "coats": "jackets-coats",
    "jackets-coats": "jackets-coats",
    "parkas": "jackets-coats",
    "puffer-jackets": "jackets-coats",
    "blazers": "jackets-coats",
    "jeans": "jeans",
    "jumpsuits": "jumpsuits",
    "rompers": "jumpsuits",
    "lingerie": "lingerie",
    "bras": "lingerie",
    "underwear": "lingerie",
    "pants": "pants",
    "trousers": "pants",
    "shorts": "shorts",
    "skirts": "skirts",
    "mini-skirts": "skirts",
    "midi-skirts": "skirts",
    "sweaters": "sweaters",
    "knitwear": "sweaters",
    "cardigans": "sweaters",
    "crewnecks": "sweaters",
    "turtlenecks": "sweaters",
    "half-zip": "sweaters",
    "swimwear": "swimwear",
    "bikinis": "swimwear",
    "tops": "tops",
    "t-shirts": "tops",
    "shirts": "tops",
    "blouses": "tops",
    "tank-tops": "tops",
    "bodysuits": "tops",
    "hoodies": "tops",
    "sweatshirts": "tops",
    # Men clothing extras
    "shirts-men": "shirts",
    "casual-shirts": "shirts",
    "dress-shirts": "shirts",
    "suits": "suits-blazers",
    "suits-blazers": "suits-blazers",
    "suit-jackets": "suits-blazers",
    "underwear-loungewear": "underwear-loungewear",
    "loungewear": "underwear-loungewear",
    "boxers": "underwear-loungewear",
    # Shoes
    "boots": "boots",
    "ankle-boots": "boots",
    "knee-boots": "boots",
    "flats": "flats",
    "ballerinas": "flats",
    "heels": "heels",
    "pumps": "heels",
    "sandals": "sandals",
    "slides": "sandals",
    "sneakers": "sneakers",
    "high-top-sneakers": "sneakers",
    "low-top-sneakers": "sneakers",
    "boat-shoes": "boat-shoes-moccassins",
    "moccasins": "boat-shoes-moccassins",
    "boat-shoes-moccassins": "boat-shoes-moccassins",
    "espadrilles": "espadrilles",
    "lace-ups": "lace-ups-oxfords",
    "oxfords": "lace-ups-oxfords",
    "lace-ups-oxfords": "lace-ups-oxfords",
    "monkstraps": "monkstraps",
    "slippers": "slippers-loafers",
    "loafers": "slippers-loafers",
    "slippers-loafers": "slippers-loafers",
    # Bags
    "backpacks": "backpacks",
    "clutches": "clutches-pouches",
    "pouches": "clutches-pouches",
    "clutches-pouches": "clutches-pouches",
    "duffle-bags": "duffle-top-handle-bags",
    "top-handle-bags": "duffle-top-handle-bags",
    "duffle-top-handle-bags": "duffle-top-handle-bags",
    "shoulder-bags": "shoulder-bags",
    "tote-bags": "tote-bags",
    "totes": "tote-bags",
    "travel-bags": "travel-bags",
    "briefcases": "briefcases",
    "messenger-bags": "messenger-bags-satchels",
    "satchels": "messenger-bags-satchels",
    "messenger-bags-satchels": "messenger-bags-satchels",
    "document-holders": "pouches-document-holders",
    "pouches-document-holders": "pouches-document-holders",
    # Accessories
    "bag-accessories": "bag-accessories",
    "belts": "belts-suspenders",
    "suspenders": "belts-suspenders",
    "belts-suspenders": "belts-suspenders",
    "eyewear": "eyewear",
    "sunglasses": "eyewear",
    "optical": "eyewear",
    "face-masks": "face-masks",
    "fine-jewelry": "fine-jewelry",
    "gloves": "gloves",
    "hats": "hats",
    "caps": "hats",
    "beanies": "hats",
    "jewelry": "jewelry",
    "earrings": "jewelry",
    "necklaces": "jewelry",
    "rings": "jewelry",
    "bracelets": "jewelry",
    "keychains": "keychains",
    "scarves": "scarves",
    "socks": "socks",
    "tech": "tech",
    "wallets": "wallets-card-holders",
    "card-holders": "wallets-card-holders",
    "wallets-card-holders": "wallets-card-holders",
    "watches": "watches",
    "pocket-squares": "pocket-squares-tie-bars",
    "tie-bars": "pocket-squares-tie-bars",
    "pocket-squares-tie-bars": "pocket-squares-tie-bars",
    "ties": "ties",
    # Everything else
    "fitness": "fitness",
    "outdoors": "outdoors",
    "sports": "sports",
    "art-collectibles": "art-collectibles",
    "bed-bath": "bed-bath",
    "books-magazines": "books-magazines",
    "candles-fragrances": "candles-fragrances",
    "coffee-tea": "coffee-tea",
    "furniture": "furniture",
    "glassware-barware": "glassware-barware",
    "home-decor": "home-decor",
    "kitchenware": "kitchenware",
    "stationery": "stationery",
    "tableware": "tableware",
    "textiles": "textiles",
    "baby-accessories": "baby-accessories",
    "baby-clothing": "baby-clothing",
    "baby-shoes": "baby-shoes",
    "kids-accessories": "kids-accessories",
    "kids-clothing": "kids-clothing",
    "kids-shoes": "kids-shoes",
    "pet-accessories": "pet-accessories",
    "pet-apparel": "pet-apparel",
    "audio-headphones": "audio-headphones",
    "cell-phones-accessories": "cell-phones-accessories",
    "gaming": "gaming",
}

WOMEN_CLOTHING = [
    "activewear",
    "dresses",
    "jackets-coats",
    "jeans",
    "jumpsuits",
    "lingerie",
    "pants",
    "shorts",
    "skirts",
    "sweaters",
    "swimwear",
    "tops",
]
MEN_CLOTHING = [
    "jackets-coats",
    "jeans",
    "pants",
    "shirts",
    "shorts",
    "suits-blazers",
    "sweaters",
    "swimwear",
    "tops",
    "underwear-loungewear",
]
WOMEN_SHOES = ["boots", "flats", "heels", "sandals", "sneakers"]
MEN_SHOES = [
    "boat-shoes-moccassins",
    "boots",
    "espadrilles",
    "lace-ups-oxfords",
    "monkstraps",
    "sandals",
    "slippers-loafers",
    "sneakers",
]
WOMEN_BAGS = [
    "backpacks",
    "clutches-pouches",
    "duffle-top-handle-bags",
    "shoulder-bags",
    "tote-bags",
    "travel-bags",
]
MEN_BAGS = [
    "backpacks",
    "briefcases",
    "duffle-top-handle-bags",
    "messenger-bags-satchels",
    "pouches-document-holders",
    "tote-bags",
    "travel-bags",
]
WOMEN_ACC = [
    "bag-accessories",
    "belts-suspenders",
    "eyewear",
    "face-masks",
    "fine-jewelry",
    "gloves",
    "hats",
    "jewelry",
    "keychains",
    "scarves",
    "socks",
    "tech",
    "wallets-card-holders",
    "watches",
]
MEN_ACC = [
    "belts-suspenders",
    "eyewear",
    "face-masks",
    "gloves",
    "hats",
    "jewelry",
    "keychains",
    "pocket-squares-tie-bars",
    "scarves",
    "socks",
    "tech",
    "ties",
    "wallets-card-holders",
    "watches",
]
EE_ACTIVITY = ["fitness", "outdoors", "sports"]
EE_HOME = [
    "art-collectibles",
    "bed-bath",
    "books-magazines",
    "candles-fragrances",
    "coffee-tea",
    "furniture",
    "glassware-barware",
    "home-decor",
    "kitchenware",
    "stationery",
    "tableware",
    "textiles",
]
EE_KIDS = [
    "baby-accessories",
    "baby-clothing",
    "baby-shoes",
    "kids-accessories",
    "kids-clothing",
    "kids-shoes",
]
EE_PETS = ["pet-accessories", "pet-apparel"]
EE_TECH = ["audio-headphones", "cell-phones-accessories", "gaming"]

LABEL_KO: dict[str, str] = {
    "ssense": "SSENSE",
    "ss-women": "여성용",
    "ss-men": "남성용",
    "ss-everything-else": "Everything Else",
    "ss-women-clothing": "의류",
    "ss-women-shoes": "슈즈",
    "ss-women-bags": "가방",
    "ss-women-accessories": "액세서리",
    "ss-men-clothing": "의류",
    "ss-men-shoes": "슈즈",
    "ss-men-bags": "가방",
    "ss-men-accessories": "액세서리",
    "ss-ee-activity": "액티비티",
    "ss-ee-home": "홈",
    "ss-ee-kids": "키즈",
    "ss-ee-pets": "펫",
    "ss-ee-technology": "테크",
    "activewear": "액티브웨어",
    "dresses": "드레스",
    "jackets-coats": "재킷 & 코트",
    "jeans": "진",
    "jumpsuits": "점프수트",
    "lingerie": "란제리",
    "pants": "팬츠",
    "shorts": "쇼츠",
    "skirts": "스커트",
    "sweaters": "니트",
    "swimwear": "스윔웨어",
    "tops": "탑",
    "shirts": "셔츠",
    "suits-blazers": "수트 & 블레이저",
    "underwear-loungewear": "언더웨어 & 라운지웨어",
    "boots": "부츠",
    "flats": "플랫",
    "heels": "힐",
    "sandals": "샌들",
    "sneakers": "스니커즈",
    "boat-shoes-moccassins": "보트 슈즈 & 모카신",
    "espadrilles": "에스파드리유",
    "lace-ups-oxfords": "레이스업 & 옥스포드",
    "monkstraps": "몽크스트랩",
    "slippers-loafers": "슬리퍼 & 로퍼",
    "backpacks": "백팩",
    "clutches-pouches": "클러치 & 파우치",
    "duffle-top-handle-bags": "더플 & 탑핸들",
    "shoulder-bags": "숄더백",
    "tote-bags": "토트백",
    "travel-bags": "트래블백",
    "briefcases": "브리프케이스",
    "messenger-bags-satchels": "메신저 & 사첼",
    "pouches-document-holders": "파우치 & 도큐먼트",
    "bag-accessories": "백 액세서리",
    "belts-suspenders": "벨트 & 서스펜더",
    "eyewear": "아이웨어",
    "face-masks": "페이스 마스크",
    "fine-jewelry": "파인 주얼리",
    "gloves": "장갑",
    "hats": "모자",
    "jewelry": "주얼리",
    "keychains": "키체인",
    "scarves": "스카프",
    "socks": "양말",
    "tech": "테크",
    "wallets-card-holders": "지갑 & 카드홀더",
    "watches": "시계",
    "pocket-squares-tie-bars": "포켓스퀘어 & 타이바",
    "ties": "타이",
    "fitness": "피트니스",
    "outdoors": "아웃도어",
    "sports": "스포츠",
    "art-collectibles": "아트 & 컬렉터블",
    "bed-bath": "베드 & 배스",
    "books-magazines": "북 & 매거진",
    "candles-fragrances": "캔들 & 프래그런스",
    "coffee-tea": "커피 & 티",
    "furniture": "가구",
    "glassware-barware": "글라스 & 바웨어",
    "home-decor": "홈 데코",
    "kitchenware": "키친웨어",
    "stationery": "스테이셔너리",
    "tableware": "테이블웨어",
    "textiles": "텍스타일",
    "baby-accessories": "베이비 액세서리",
    "baby-clothing": "베이비 의류",
    "baby-shoes": "베이비 슈즈",
    "kids-accessories": "키즈 액세서리",
    "kids-clothing": "키즈 의류",
    "kids-shoes": "키즈 슈즈",
    "pet-accessories": "펫 액세서리",
    "pet-apparel": "펫 의류",
    "audio-headphones": "오디오 & 헤드폰",
    "cell-phones-accessories": "폰 & 액세서리",
    "gaming": "게이밍",
}

# Sample import walks these PLPs first so the 10 SKUs cover the tree.
SAMPLE_PLPS = [
    ("women", "jackets-coats"),
    ("women", "dresses"),
    ("women", "sneakers"),
    ("women", "shoulder-bags"),
    ("women", "eyewear"),
    ("men", "jackets-coats"),
    ("men", "sneakers"),
    ("men", "tote-bags"),
    ("men", "sweaters"),
    ("women", "sweaters"),
]


def gender_from_url(url: str) -> str:
    path = url.lower()
    if "/everything-else/" in path:
        return "everything-else"
    if "/men/" in path:
        return "men"
    return "women"


def leaf_id(gender: str, leaf: str) -> str:
    if gender == "everything-else":
        return f"ss-ee-{leaf}"
    prefix = "ss-women" if gender == "women" else "ss-men"
    return f"{prefix}-{leaf}"


def parent_ids_for_leaf(gender: str, leaf: str) -> list[str]:
    ids = ["ssense"]
    if gender == "everything-else":
        ids.append("ss-everything-else")
        if leaf in EE_ACTIVITY:
            ids.append("ss-ee-activity")
        elif leaf in EE_HOME:
            ids.append("ss-ee-home")
        elif leaf in EE_KIDS:
            ids.append("ss-ee-kids")
        elif leaf in EE_PETS:
            ids.append("ss-ee-pets")
        elif leaf in EE_TECH:
            ids.append("ss-ee-technology")
        ids.append(leaf_id(gender, leaf))
        return ids
    gender_id = "ss-women" if gender == "women" else "ss-men"
    ids.append(gender_id)
    clothing = WOMEN_CLOTHING if gender == "women" else MEN_CLOTHING
    shoes = WOMEN_SHOES if gender == "women" else MEN_SHOES
    bags = WOMEN_BAGS if gender == "women" else MEN_BAGS
    acc = WOMEN_ACC if gender == "women" else MEN_ACC
    if leaf in clothing:
        ids.append(f"{gender_id}-clothing")
    elif leaf in shoes:
        ids.append(f"{gender_id}-shoes")
    elif leaf in bags:
        ids.append(f"{gender_id}-bags")
    elif leaf in acc:
        ids.append(f"{gender_id}-accessories")
    ids.append(leaf_id(gender, leaf))
    return ids


def classify(url: str, seo_keyword: str | None, name: str = "") -> dict[str, str | list[str]]:
    gender = gender_from_url(url)
    key = (seo_keyword or "").strip().lower()
    leaf = KEYWORD_TO_LEAF.get(key)
    if not leaf:
        blob = f"{key} {name}".lower()
        for token, mapped in KEYWORD_TO_LEAF.items():
            if token.replace("-", " ") in blob or token in blob:
                leaf = mapped
                break
    if not leaf:
        # Last-resort buckets so a full import never drops a SKU.
        if gender == "everything-else":
            leaf = "home-decor"
        elif any(tok in (name or "").lower() for tok in ("sneaker", "boot", "shoe", "sandal", "loafer")):
            leaf = "sneakers" if gender == "women" else "sneakers"
        elif any(tok in (name or "").lower() for tok in ("bag", "tote", "backpack", "clutch")):
            leaf = "shoulder-bags" if gender == "women" else "tote-bags"
        else:
            leaf = "tops"
    # Gender-specific leaf corrections
    if gender == "men" and leaf == "tops" and "shirt" in (name or "").lower() and "t-shirt" not in (name or "").lower():
        leaf = "shirts"
    if gender == "women" and leaf == "shirts":
        leaf = "tops"
    if gender == "men" and leaf == "lingerie":
        leaf = "underwear-loungewear"
    if gender == "women" and leaf in {"boat-shoes-moccassins", "espadrilles", "lace-ups-oxfords", "monkstraps", "slippers-loafers"}:
        leaf = "flats" if leaf != "slippers-loafers" else "flats"
    if gender == "men" and leaf in {"flats", "heels"}:
        leaf = "slippers-loafers"
    if gender == "men" and leaf == "clutches-pouches":
        leaf = "pouches-document-holders"
    if gender == "women" and leaf in {"briefcases", "messenger-bags-satchels", "pouches-document-holders"}:
        leaf = "shoulder-bags"
    if gender == "men" and leaf == "fine-jewelry":
        leaf = "jewelry"
    if gender == "women" and leaf in {"pocket-squares-tie-bars", "ties"}:
        leaf = "jewelry"
    subcategory = leaf_id(gender, leaf)
    collections = parent_ids_for_leaf(gender, leaf)
    return {
        "gender": gender,
        "leaf": leaf,
        "subcategory": subcategory,
        "collections": collections,
    }


def all_subcategory_ids() -> list[str]:
    ids = ["ssense", "ss-women", "ss-men", "ss-everything-else"]
    for gender, clothing, shoes, bags, acc in (
        ("women", WOMEN_CLOTHING, WOMEN_SHOES, WOMEN_BAGS, WOMEN_ACC),
        ("men", MEN_CLOTHING, MEN_SHOES, MEN_BAGS, MEN_ACC),
    ):
        prefix = f"ss-{gender}"
        ids.extend(
            [
                f"{prefix}-clothing",
                f"{prefix}-shoes",
                f"{prefix}-bags",
                f"{prefix}-accessories",
            ]
        )
        for leaf in clothing + shoes + bags + acc:
            ids.append(f"{prefix}-{leaf}")
    ids.extend(
        [
            "ss-ee-activity",
            "ss-ee-home",
            "ss-ee-kids",
            "ss-ee-pets",
            "ss-ee-technology",
        ]
    )
    for leaf in EE_ACTIVITY + EE_HOME + EE_KIDS + EE_PETS + EE_TECH:
        ids.append(f"ss-ee-{leaf}")
    # Preserve order, drop dupes
    out: list[str] = []
    seen: set[str] = set()
    for item in ids:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def group_map() -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    women_leaves = [
        leaf_id("women", leaf)
        for leaf in WOMEN_CLOTHING + WOMEN_SHOES + WOMEN_BAGS + WOMEN_ACC
    ]
    men_leaves = [
        leaf_id("men", leaf) for leaf in MEN_CLOTHING + MEN_SHOES + MEN_BAGS + MEN_ACC
    ]
    ee_leaves = [
        leaf_id("everything-else", leaf)
        for leaf in EE_ACTIVITY + EE_HOME + EE_KIDS + EE_PETS + EE_TECH
    ]
    groups["ssense"] = women_leaves + men_leaves + ee_leaves
    groups["ss-women"] = women_leaves
    groups["ss-men"] = men_leaves
    groups["ss-everything-else"] = ee_leaves
    groups["ss-women-clothing"] = [leaf_id("women", x) for x in WOMEN_CLOTHING]
    groups["ss-women-shoes"] = [leaf_id("women", x) for x in WOMEN_SHOES]
    groups["ss-women-bags"] = [leaf_id("women", x) for x in WOMEN_BAGS]
    groups["ss-women-accessories"] = [leaf_id("women", x) for x in WOMEN_ACC]
    groups["ss-men-clothing"] = [leaf_id("men", x) for x in MEN_CLOTHING]
    groups["ss-men-shoes"] = [leaf_id("men", x) for x in MEN_SHOES]
    groups["ss-men-bags"] = [leaf_id("men", x) for x in MEN_BAGS]
    groups["ss-men-accessories"] = [leaf_id("men", x) for x in MEN_ACC]
    groups["ss-ee-activity"] = [leaf_id("everything-else", x) for x in EE_ACTIVITY]
    groups["ss-ee-home"] = [leaf_id("everything-else", x) for x in EE_HOME]
    groups["ss-ee-kids"] = [leaf_id("everything-else", x) for x in EE_KIDS]
    groups["ss-ee-pets"] = [leaf_id("everything-else", x) for x in EE_PETS]
    groups["ss-ee-technology"] = [leaf_id("everything-else", x) for x in EE_TECH]
    for leaf in women_leaves + men_leaves + ee_leaves:
        groups[leaf] = [leaf]
    return groups


def plp_url(gender: str, leaf: str, page: int = 1) -> str:
    base = f"https://www.ssense.com/en-gb/{gender}/{leaf}"
    return base if page <= 1 else f"{base}?page={page}"


def href(sub_id: str) -> str:
    return f"/shop?category=luxury&sub={sub_id}"


def label_for(sub_id: str) -> str:
    if sub_id in LABEL_KO:
        return LABEL_KO[sub_id]
    leaf = sub_id.split("-")[-1]
    # ss-women-jackets-coats → jackets-coats
    for key, label in LABEL_KO.items():
        if sub_id.endswith("-" + key) or sub_id.endswith(key):
            return label
    return LABEL_KO.get(leaf, sub_id)


def walk_leaves() -> Iterable[tuple[str, str]]:
    for leaf in WOMEN_CLOTHING + WOMEN_SHOES + WOMEN_BAGS + WOMEN_ACC:
        yield "women", leaf
    for leaf in MEN_CLOTHING + MEN_SHOES + MEN_BAGS + MEN_ACC:
        yield "men", leaf
    for leaf in EE_ACTIVITY + EE_HOME + EE_KIDS + EE_PETS + EE_TECH:
        yield "everything-else", leaf
