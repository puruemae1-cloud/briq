/**
 * Global brand chip / nav display order across homepage rails, shop filters,
 * and header menus.
 *
 *   크리스토퍼와드 → 노르케인 → 샤넬 → 구찌 → (앞으로 추가되는 브랜드) → 버버리
 *   → 폴 스미스 → 아크테릭스 → 벨스타프
 *
 * Gender / sport / type leaves stay ahead of brand chips.
 */

const STRUCTURAL_IDS = new Set([
  "womens",
  "mens",
  "golf",
]);

/** Lower = further left / higher in the list. */
const FAMILY_RANK: Record<string, number> = {
  /** Bicester Village outlet — above the Flannels category. */
  bicester: 5,
  /** Featured UK multi-brand clearance mall — pin to top of category nav. */
  flannels: 10,
  /** Contemporary designer mall — pin beside Flannels. */
  ssense: 11,
  "hugo-boss": 280,
  "fortnum-mason": 280,
  office: 280,
  herno: 280,
  /** Watches: Christopher Ward before Chanel. */
  "christopher-ward": 50,
  /** Watches: DMR houses between CW and NORQAIN. */
  rolex: 50.5,
  "patek-philippe": 50.7,
  omega: 52,
  "tag-heuer": 52.5,
  tudor: 53,
  iwc: 53.5,
  bremont: 54,
  /** Watches: NORQAIN between DMR houses and Chanel. */
  norqain: 55,
  chanel: 100,
  gucci: 200,
  /** Louis Vuitton — after Chanel, before other _new brands. */
  "louis-vuitton": 220,
  dior: 230,
  /** Luxury houses added after Gucci / LV / Dior. */
  "bottega-veneta": 240,
  celine: 245,
  "saint-laurent": 250,
  "vivienne-westwood": 255,
  mulberry: 260,
  mismo: 262,
  prada: 265,
  "all-saints": 270,
  moncler: 272,
  "galvin-green": 275,
  /** Slot for newly added brands — always after known houses, before Burberry. */
  _new: 280,
  burberry: 300,
  "paul-smith": 400,
  arcteryx: 900,
  "london-undercover": 950,
  belstaff: 1000,
};

function brandFamily(id: string): string | null {
  const x = id.toLowerCase();
  if (
    x === "christopher-ward" ||
    x.startsWith("christopher-ward") ||
    x.startsWith("cw-")
  ) {
    return "christopher-ward";
  }
  if (x === "rolex" || x.startsWith("rolex") || x.startsWith("rx-")) {
    return "rolex";
  }
  if (
    x === "patek-philippe" ||
    x.startsWith("patek-philippe") ||
    x.startsWith("pp-")
  ) {
    return "patek-philippe";
  }
  if (x === "omega" || x.startsWith("omega") || x.startsWith("om-")) {
    return "omega";
  }
  if (x === "tag-heuer" || x.startsWith("tag-heuer") || x.startsWith("th-")) {
    return "tag-heuer";
  }
  if (x === "tudor" || x.startsWith("tudor") || x.startsWith("td-")) {
    return "tudor";
  }
  if (x === "iwc" || x.startsWith("iwc") || x.startsWith("iw-")) {
    return "iwc";
  }
  if (x === "bremont" || x.startsWith("bremont") || x.startsWith("bm-")) {
    return "bremont";
  }
  if (x === "norqain" || x.startsWith("norqain") || x.startsWith("nq-")) {
    return "norqain";
  }
  if (
    x === "chanel" ||
    x.startsWith("chanel-") ||
    x.startsWith("ch-watches")
  ) {
    return "chanel";
  }
  if (x === "gucci" || x.startsWith("gucci-") || x.startsWith("gc-")) return "gucci";
  if (
    x === "bottega-veneta" ||
    x.startsWith("bottega-veneta") ||
    x.startsWith("bv-")
  ) {
    return "bottega-veneta";
  }
  if (x === "celine" || x.startsWith("celine-") || x.startsWith("ce-")) return "celine";
  if (
    x === "saint-laurent" ||
    x.startsWith("saint-laurent") ||
    x.startsWith("ys-")
  ) {
    return "saint-laurent";
  }
  if (
    x === "vivienne-westwood" ||
    x.startsWith("vivienne-westwood") ||
    x.startsWith("vw-")
  ) {
    return "vivienne-westwood";
  }
  if (x === "all-saints" || x.startsWith("all-saints") || x.startsWith("al-")) {
    return "all-saints";
  }
  if (x === "prada" || x.startsWith("prada-") || x.startsWith("pr-")) {
    return "prada";
  }
  if (x === "burberry" || x.startsWith("burberry-")) return "burberry";
  if (x === "paul-smith" || x.startsWith("paul-smith-")) return "paul-smith";
  if (x === "arcteryx" || x.startsWith("arcteryx-") || x.startsWith("ax-") || x.startsWith("axa-")) {
    return "arcteryx";
  }
  if (x === "london-undercover" || x === "umbrellas" || x.startsWith("london-undercover") || x.startsWith("lu-")) {
    return "london-undercover";
  }
  if (x === "belstaff" || x.startsWith("belstaff-") || x.startsWith("bb-")) return "belstaff";
  if (
    x === "barbour" ||
    x.startsWith("barbour-") ||
    x.startsWith("ba-") ||
    x.startsWith("bi-")
  ) {
    return "barbour";
  }
  if (x === "louis-vuitton" || x.startsWith("louis-vuitton") || x.startsWith("lv-")) {
    return "louis-vuitton";
  }
  if (x === "dior" || x.startsWith("dior-") || x.startsWith("di-")) {
    return "dior";
  }
  if (x === "mulberry" || x.startsWith("mulberry-") || x.startsWith("mb-")) {
    return "mulberry";
  }
  if (x === "mismo" || x.startsWith("ms-")) {
    return "mismo";
  }
  if (x === "galvin-green" || x.startsWith("galvin-green") || x.startsWith("gg-")) {
    return "galvin-green";
  }
  if (x === "moncler" || x.startsWith("moncler-") || x.startsWith("mc-")) {
    return "moncler";
  }
  if (x === "bicester" || x.startsWith("bicester-")) {
    return "bicester";
  }
  if (x === "flannels" || x.startsWith("flannels-") || x.startsWith("fl-")) {
    return "flannels";
  }
  if (x === "ssense" || x.startsWith("ssense-") || x.startsWith("ss-")) {
    return "ssense";
  }
  if (x === "hugo-boss" || x.startsWith("hugo-boss-") || x.startsWith("hb-")) {
    return "hugo-boss";
  }
  if (x === "fortnum-mason" || x.startsWith("fortnum-mason") || x.startsWith("fm-")) {
    return "fortnum-mason";
  }
  if (x === "office" || x === "office-shoes" || x.startsWith("office-") || x.startsWith("of-")) {
    return "office";
  }
  if (x === "herno" || x.startsWith("herno-") || x.startsWith("hr-")) {
    return "herno";
  }
  return null;
}

/** Public brand-family key for a nav / subcategory id (or null if structural). */
export function navBrandFamily(id: string): string | null {
  return brandFamily(id);
}

/** Brand rank for a nav / subcategory / tag id (lower = earlier). */
export function brandRankForId(id: string): number {
  return rankForId(id);
}

/**
 * Best (lowest) brand rank across a product's subcategory + tags.
 * Used so homepage rails lead with preferred brands (e.g. CW before Chanel).
 *
 * Structural nav ids (`womens` / `mens` / sport leaves) are ignored — they are
 * gender/type chips for menus, not brand signals. Ranking them would let any
 * Arc'teryx row tagged `womens` jump ahead of Chanel / Dior.
 */
export function brandRankForProduct(product: {
  subcategory?: string;
  tags?: string[];
}): number {
  const keys = [product.subcategory, ...(product.tags ?? [])].filter(
    (k): k is string => typeof k === "string" && !STRUCTURAL_IDS.has(k),
  );
  if (keys.length === 0) return FAMILY_RANK._new;
  let best = Number.POSITIVE_INFINITY;
  for (const key of keys) {
    best = Math.min(best, rankForId(key));
  }
  return Number.isFinite(best) ? best : FAMILY_RANK._new;
}

function rankForId(id: string): number {
  if (STRUCTURAL_IDS.has(id)) return 10;
  const family = brandFamily(id);
  if (family && family in FAMILY_RANK) return FAMILY_RANK[family];
  // Unknown brand-like nodes: treat as "new" (after Gucci).
  if (!STRUCTURAL_IDS.has(id)) return FAMILY_RANK._new;
  return 500;
}

/** Stable sort — preserves relative order within the same rank. */
export function sortNavChildrenByBrandOrder<T extends { id: string }>(
  items: T[],
): T[] {
  return items
    .map((item, index) => ({ item, index }))
    .sort((a, b) => {
      const ra = rankForId(a.item.id);
      const rb = rankForId(b.item.id);
      if (ra !== rb) return ra - rb;
      return a.index - b.index;
    })
    .map(({ item }) => item);
}

/** Preferred slug order for SEO brand hub pages. */
export const SEO_BRAND_SLUG_ORDER = [
  "bicester",
  "flannels",
  "ssense",
  "christopher-ward",
  "rolex",
  "patek-philippe",
  "omega",
  "tag-heuer",
  "tudor",
  "iwc",
  "bremont",
  "norqain",
  "chanel",
  "gucci",
  "celine",
  "saint-laurent",
  "vivienne-westwood",
  "louis-vuitton",
  "dior",
  "mulberry",
  "mismo",
  "bottega-veneta",
  // new brands insert here
  "prada",
  "all-saints",
  "hermes",
  "london-undercover",
  "galvin-green",
  "burberry",
  "paul-smith",
  "arcteryx",
  "belstaff",
] as const;
