import type { Product } from "@/data/product-types";
import {
  formatKrw,
  productCompareAtPrice,
  productDisplayPrice,
  productSalePercent,
} from "@/data/product-utils";
import { seoTitle } from "@/lib/site";

/**
 * Naver snippets were leading with "FLANNELS (영국현지명품몰)", so the designer
 * and the price fell off the mobile title. Clicks stayed near 0.4% while
 * impressions climbed. Titles lead with the product name. The price stays
 * in the description, not in front of the name.
 */

const MALL_BRAND = /flannels|ssense/i;

/** Flannels id slug → the Korean query people actually type. */
const FL_DESIGNER_KO: Record<string, string> = {
  "off-white": "오프화이트",
  gucci: "구찌",
  "tom-ford": "톰포드",
  boss: "보스",
  diesel: "디젤",
  "arctic-army": "아크틱아미",
  represent: "리프리젠트",
  "adidas-originals": "아디다스",
  "palm-angels": "팜엔젤스",
  barbour: "바버",
  "barbour-international": "바버 인터내셔널",
  "fear-of-god-essentials": "피어오브갓",
  "polo-ralph-lauren": "폴로랄프로렌",
  "lauren-by-ralph-lauren": "로렌랄프로렌",
  "cp-company": "CP컴퍼니",
  "emporio-armani": "엠포리오아르마니",
  hugo: "휴고",
  belstaff: "벨스타프",
  moschino: "모스키노",
  "ami-paris": "아미",
  ugg: "어그",
  "dr-martens": "닥터마틴",
  lacoste: "라코스테",
  casablanca: "카사블랑카",
  dkny: "DKNY",
  "acne-studios": "아크네",
  givenchy: "지방시",
  versace: "베르사체",
  balmain: "발망",
  "alexander-mcqueen": "알렉산더맥퀸",
  "gallery-dept": "갤러리디파트먼트",
  amiri: "아미리",
  raey: "레이",
  "stine-goya": "스티네고야",
  "the-couture-club": "쿠튀르클럽",
  "anine-bing": "애니빙",
  replay: "리플레이",
  "ted-baker": "테드베이커",
  "steve-madden": "스티브매든",
  wolford: "월포드",
  gant: "간트",
  "the-ragged-priest": "래기드프리스트",
  "pretty-lavish": "프리티래비시",
  "nobodys-child": "노바디스차일드",
  on: "온러닝",
  "max-mara": "막스마라",
  "weekend-max-mara": "위크엔드 막스마라",
  parajumpers: "파라점퍼스",
  "moose-knuckles": "무스너클스",
  kangol: "캉골",
  "the-north-face": "노스페이스",
  wrstbhvr: "WRSTBHVR",
  barena: "바레나",
};

/** Catalogue brand string → Korean, when the stored brand is still English. */
const BRAND_KO: Record<string, string> = {
  Dior: "디올",
  "Christopher Ward": "크리스토퍼 워드",
  "Vivienne Westwood": "비비안 웨스트우드",
  Mismo: "미스모",
  "Paul Smith": "폴 스미스",
  Burberry: "버버리",
  Prada: "프라다",
  Chanel: "샤넬",
  Moncler: "몽클레르",
  "Bottega Veneta": "보테가 베네타",
  "Saint Laurent": "생로랑",
  Celine: "셀린느",
  Gucci: "구찌",
  Mulberry: "멀버리",
  "Louis Vuitton": "루이비통",
  "Arc'teryx": "아크테릭스",
  Belstaff: "벨스타프",
  AllSaints: "올세인츠",
  NORQAIN: "노르케인",
  "Galvin Green": "갈빈그린",
  Bremont: "브레몽",
};

/** Longer English phrases first so "sweatshirt" wins over "shirt". */
const GARMENTS: [string, string][] = [
  ["sweatshirt", "맨투맨"],
  ["cardigan", "가디건"],
  ["hoodie", "후디"],
  ["overcoat", "코트"],
  ["t-shirt", "티셔츠"],
  ["t shirt", "티셔츠"],
  ["jumper", "니트"],
  ["sweater", "니트"],
  ["puffer", "패딩"],
  ["parka", "파카"],
  ["blazer", "블레이저"],
  ["bomber", "블루종"],
  ["jacket", "재킷"],
  ["gilet", "베스트"],
  ["vest", "베스트"],
  ["jeans", "청바지"],
  ["trouser", "팬츠"],
  ["pants", "팬츠"],
  ["skirt", "스커트"],
  ["dress", "원피스"],
  ["shirt", "셔츠"],
  ["sneaker", "스니커즈"],
  ["trainer", "스니커즈"],
  ["sandal", "샌들"],
  ["boot", "부츠"],
  ["watch", "시계"],
  ["tote", "가방"],
  ["bag", "가방"],
  ["polo", "폴로"],
  ["knit", "니트"],
  ["coat", "코트"],
];

const GARMENT_KO = [
  "가디건",
  "후디",
  "맨투맨",
  "코트",
  "티셔츠",
  "니트",
  "스웨터",
  "패딩",
  "파카",
  "블레이저",
  "블루종",
  "재킷",
  "자켓",
  "베스트",
  "청바지",
  "팬츠",
  "바지",
  "스커트",
  "원피스",
  "드레스",
  "셔츠",
  "스니커즈",
  "샌들",
  "부츠",
  "시계",
  "가방",
  "폴로",
];

function compact(value: string): string {
  return value.toLowerCase().replace(/[\s·\-_/]+/g, "");
}

function mentions(hay: string, needle: string): boolean {
  if (!hay || !needle) return false;
  return compact(hay).includes(compact(needle));
}

/** Brand already sits in the title even when a gender word splits it. */
function brandInName(nameKo: string, brand: string): boolean {
  if (mentions(nameKo, brand)) return true;
  const tokens = brand.split(/\s+/).filter(Boolean);
  if (tokens.length < 2) return false;
  const hay = compact(nameKo);
  return tokens.every((token) => hay.includes(compact(token)));
}

function chars(value: string): number {
  return [...value].length;
}

export function isMallBrand(brand: string | undefined): boolean {
  return !!brand && MALL_BRAND.test(brand);
}

function flDesigner(id: string): { slug: string; ko: string } | null {
  if (!id.startsWith("fl-")) return null;
  const rest = id.slice(3);
  const gender = rest.match(/^(.+?)-(?:womens|mens)-/i);
  let slug = gender?.[1];
  if (!slug || slug === "womens" || slug === "mens") {
    const keys = Object.keys(FL_DESIGNER_KO).sort((a, b) => b.length - a.length);
    slug = keys.find((key) => rest === key || rest.startsWith(`${key}-`));
  }
  if (!slug || slug === "womens" || slug === "mens") return null;
  const ko =
    FL_DESIGNER_KO[slug] ||
    slug
      .split("-")
      .filter(Boolean)
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(" ");
  return { slug, ko };
}

function garmentOf(name: string, nameKo: string): string {
  const en = name.toLowerCase();
  for (const [phrase, ko] of GARMENTS) {
    if (en.includes(phrase)) return ko;
  }
  for (const ko of GARMENT_KO) {
    if (nameKo.includes(ko)) return ko === "스웨터" || ko === "자켓" ? (ko === "스웨터" ? "니트" : "재킷") : ko === "드레스" ? "원피스" : ko === "바지" ? "팬츠" : ko;
  }
  return "";
}

export type ShoppingFace = {
  /** Korean designer, or the stored brand when it is already the maison. */
  brand: string;
  brandEn: string;
  /** Korean product title shown on the card and the page. */
  name: string;
  garment: string;
};

export function productShoppingFace(
  product: Pick<Product, "id" | "name" | "nameKo" | "brand" | "designer">,
): ShoppingFace {
  const nameKo = (product.nameKo || product.name || "").trim();
  const nameEn = (product.name || "").trim();
  const stored = (product.brand || "").trim();

  let ko = "";
  let en = "";
  if (isMallBrand(stored)) {
    const fromId = flDesigner(product.id);
    if (fromId) {
      ko = fromId.ko;
      en = fromId.slug.replace(/-/g, " ");
    } else if (product.designer) {
      en = product.designer;
      ko = BRAND_KO[product.designer] || product.designer;
    } else {
      const leading = nameEn.match(/^(.+?)\s+women'?s\b/i);
      if (leading?.[1]) {
        en = leading[1].replace(/\s+/g, " ").trim();
        ko = en;
      }
    }
  } else if (stored && stored !== "Briq") {
    ko = BRAND_KO[stored] || stored;
    en = stored;
  }

  return {
    brand: ko || stored || "Briq",
    brandEn: en,
    name: nameKo,
    garment: garmentOf(nameEn, nameKo),
  };
}

export function productSearchSnippet(product: Product) {
  const face = productShoppingFace(product);
  const nameKo = (product.nameKo || product.name || "").trim();
  const searchName =
    face.brand && face.brand !== "Briq" && !brandInName(nameKo, face.brand)
      ? `${face.brand} ${nameKo}`.trim()
      : nameKo;
  const price = productDisplayPrice(product);
  const compareAt = productCompareAtPrice(product);
  const salePct = productSalePercent(product);
  const discount = salePct != null && salePct >= 15 ? salePct : null;
  const priceLabel = price > 0 ? formatKrw(price) : "";
  // Tab and search titles lead with the product name. Price stays in the
  // description and on the page, not in front of the name.
  let left = searchName;
  if (discount) {
    const withSale = `${left} ${discount}%할인`;
    if (chars(withSale) <= 42) left = withSale;
  }
  const title = seoTitle(left);

  const was =
    discount && compareAt && compareAt > price
      ? ` (정가 ${formatKrw(compareAt)}, ${discount}% 할인)`
      : "";
  const description = [
    `${searchName}.`,
    priceLabel ? `${priceLabel}${was}.` : "",
    "배송비·관부가세 포함, 영국 현지 재고에서 국내배송.",
  ]
    .filter(Boolean)
    .join(" ");

  const keywords = [
    face.brand,
    face.brandEn,
    face.garment,
    face.name,
    "명품직구",
    "명품구매대행",
    discount ? "세일" : "",
  ].filter((item): item is string => Boolean(item));

  return {
    ...face,
    searchName,
    title,
    description,
    price,
    compareAt,
    discount,
    keywords,
  };
}
