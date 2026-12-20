import type { Product, ProductVariant } from "@/data/product-types";

/**
 * Golden Goose Ball Star, 2025 Year of the Snake limited edition.
 * Official GB PDP is no longer listed. Price follows the live Ball Star LTD
 * UK price (£515) through the fashion formula so duty and air shipping
 * are included, same as other Briq shoes:
 * KRW = applySitePrice(round_만원(GBP × 2100 × 1.05 × 1.15))
 */
const GBP = 515;
const PRICE = (() => {
  const base = Math.round((GBP * 2100 * 1.05 * 1.15) / 10_000) * 10_000;
  return Math.round((base * 0.95) / 1_000) * 1_000;
})();

const IMG = "/products/gd-pdp/ball-star-ltd-snake";
const IMAGES = [`${IMG}/1.jpg`, `${IMG}/2.jpg`, `${IMG}/3.jpg`, `${IMG}/4.jpg`, `${IMG}/5.jpg`];
const SOURCE = "https://blog.naver.com/europenewlove/224519626789";
const REGISTERED_AT = "2026-12-16T18:08:27.000Z";

const SIZES: { group: "w" | "m"; it: string; mm: string }[] = [
  { group: "w", it: "34", mm: "225" },
  { group: "w", it: "35", mm: "230" },
  { group: "w", it: "36", mm: "235" },
  { group: "w", it: "37", mm: "245" },
  { group: "w", it: "38", mm: "250" },
  { group: "w", it: "39", mm: "255" },
  { group: "w", it: "40", mm: "265" },
  { group: "w", it: "41", mm: "270" },
  { group: "w", it: "42", mm: "275" },
  { group: "m", it: "39", mm: "260" },
  { group: "m", it: "40", mm: "265" },
  { group: "m", it: "41", mm: "270" },
  { group: "m", it: "42", mm: "275" },
  { group: "m", it: "43", mm: "285" },
  { group: "m", it: "44", mm: "290" },
  { group: "m", it: "45", mm: "295" },
  { group: "m", it: "46", mm: "300" },
];

function sizeLabel(row: { group: "w" | "m"; it: string; mm: string }) {
  const who = row.group === "w" ? "여성" : "남성";
  return `${who} IT ${row.it} (${row.mm}mm)`;
}

const variants: ProductVariant[] = SIZES.map((row) => {
  const label = sizeLabel(row);
  return {
    id: `gd-ball-star-ltd-snake-${row.group}-${row.it}`,
    name: label,
    nameKo: label,
    sku: `GD-BALLSTAR-SNAKE-${row.group.toUpperCase()}${row.it}`,
    gbpPrice: GBP,
    price: PRICE,
    image: IMAGES[0],
    images: IMAGES,
    hoverImage: IMAGES[1],
    sourceUrl: SOURCE,
    inStock: true,
    colorKey: "ivory",
    colorNameKo: "아이보리",
    size: label,
  };
});

export const gdCatalogProducts: Product[] = [
  {
    id: "gd-ball-star-ltd-snake",
    name: "Ball Star LTD Snake Star",
    nameKo: "볼스타 리미티드 에디션 스네이크 스타",
    brand: "Golden Goose",
    price: PRICE,
    gbpPrice: GBP,
    category: "shoes",
    subcategory: "gd-shoes",
    tags: ["golden-goose", "gd-shoes", "gd-shoes-men", "gd-shoes-women"],
    descriptionKo:
      "2025년 뱀의 해를 기념해 선보인 골든구스 볼스타 한정판입니다. 아이보리 톤 가죽 위에 스네이크 패턴 별을 레드 스티치로 둘렀고, 옆에서 보면 패턴이 더 또렷합니다. 레드와 화이트를 섞어 짠 도톰한 신발 끈, 앞코를 감싸는 베이지 스웨이드와 펀칭, 실버 힐탭 아래로 이어지는 레드 레터링과 밑창 라인이 한 켤레에 모입니다. 이탈리아에서 핸드메이드된 리미티드 에디션입니다.",
    image: IMAGES[0],
    images: IMAGES,
    hoverImage: IMAGES[1],
    accent: "#C9B8A6",
    sku: "GD-BALLSTAR-SNAKE",
    productCode: "BALL STAR LTD SNAKE",
    sourceUrl: SOURCE,
    inStock: true,
    registeredAt: REGISTERED_AT,
    updatedAt: REGISTERED_AT,
    newBadgeAt: REGISTERED_AT,
    editTier: "new",
    featuresKo: [
      "2025 뱀의 해 리미티드 에디션",
      "아이보리 가죽 어퍼 · 스네이크 패턴 스타",
      "레드 스티치 별 · 레드 폭싱 라인",
      "레드와 화이트를 섞어 짠 신발 끈",
      "베이지 스웨이드 토캡 · 펀칭",
      "실버 힐탭 · 힐 레드 SNAKERS 레터링",
      "이탈리아 핸드메이드",
    ],
    techSpecs: [
      { labelKo: "브랜드", valueKo: "골든구스 (Golden Goose)" },
      { labelKo: "라인", valueKo: "볼스타 리미티드 에디션" },
      { labelKo: "컬러", valueKo: "아이보리 / 스네이크 스타" },
      { labelKo: "어퍼", valueKo: "아이보리 가죽 · 베이지 스웨이드 토캡 · 스네이크 프린트 스타" },
      { labelKo: "디테일", valueKo: "레드 스티치 · 레드/화이트 신발 끈 · 실버 힐탭 · 레드 SNAKERS 레터링" },
      { labelKo: "원산지", valueKo: "이탈리아 (Made in Italy)" },
    ],
    sizeChart: {
      id: "gd-ball-star-snake",
      titleKo: "사이즈",
      noteKo: "골든구스 IT 사이즈입니다. 여성·남성 라스트가 다르니 평소 신는 사이즈를 기준으로 골라 주세요.",
      headers: ["IT", "mm"],
      rows: SIZES.filter((row) => row.group === "m").map((row) => [row.it, row.mm]),
      tabs: [
        {
          id: "women",
          labelKo: "여성",
          headers: ["IT", "mm"],
          rows: SIZES.filter((row) => row.group === "w").map((row) => [row.it, row.mm]),
        },
        {
          id: "men",
          labelKo: "남성",
          headers: ["IT", "mm"],
          rows: SIZES.filter((row) => row.group === "m").map((row) => [row.it, row.mm]),
        },
      ],
    },
    storySections: [
      {
        titleKo: "뱀의 해 볼스타",
        bodyKo:
          "2025년 뱀의 해를 기념해 선보인 골든구스 볼스타 한정판입니다. 아이보리 톤 가죽 위에 스네이크 패턴 별을 레드 스티치로 둘렀고, 옆에서 보면 패턴이 더 또렷합니다.",
        image: IMAGES[0],
        imageAlt: "골든구스 볼스타 리미티드 에디션 스네이크 스타 측면",
      },
      {
        titleKo: "레드 스티치와 실버 힐탭",
        bodyKo:
          "레드와 화이트를 섞어 짠 도톰한 신발 끈, 앞코를 감싸는 베이지 스웨이드와 펀칭, 실버 힐탭 아래로 이어지는 레드 레터링과 밑창 라인이 한 켤레에 모입니다.",
        image: IMAGES[2],
        imageAlt: "골든구스 볼스타 힐탭의 레드 SNAKERS 레터링",
      },
    ],
    variants,
  },
];
