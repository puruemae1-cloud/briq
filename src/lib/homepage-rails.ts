import { HOME_FEATURED, HOME_FEATURED_DAYS } from "@/data/home-featured";
import type { Product } from "@/data/product-types";
import { isProductInStock } from "@/data/product-utils";
import { isExcludedFromSignatureRail } from "@/lib/signature-rail-exclude";
import { isHomepageSwimwearProduct } from "@/lib/homepage-product-filters";
import { sortProducts } from "@/lib/product-sort";

export type HomepageRailSpec = {
  /** Banner / category id (luxury, bags, …). */
  railId: string;
  products: Product[];
};

export { isHomepageSwimwearProduct } from "@/lib/homepage-product-filters";

/** Brands never shown on a given homepage lookbook rail (shop categories unchanged). */
const RAIL_BLOCKED_BRANDS: Record<string, ReadonlySet<string>> = {
  luxury: new Set(["arcteryx", "belstaff"]),
};

/** Minimum distinct brands on a rail, so one new launch cannot fill every slot. */
const RAIL_MIN_BRANDS: Record<string, number> = {
  luxury: 4,
  bags: 4,
  shoes: 4,
  accessories: 4,
  sports: 4,
};

/** Homepage watches rail is locked to Christopher Ward New Releases (all devices). */
export const HOMEPAGE_WATCHES_COLLECTION = "cw-new-releases";
export const HOMEPAGE_WATCHES_BRAND = "christopher-ward";

/** Hour in Asia/Seoul when homepage product rails flip (04:00 KST = 19:00 UTC). */
export const SEOUL_ROTATION_HOUR = 4;

/**
 * Rails that reshuffle their non-featured slots once per Seoul rotation day.
 * Watches stays CW New Releases, but the four visible pieces change daily.
 */
const DAILY_ROTATE_RAILS = new Set([
  "luxury",
  "watches",
  "bags",
  "shoes",
  "accessories",
  "sports",
]);

/**
 * Seoul calendar day that flips at 04:00 KST (UTC 19:00 previous day).
 * Used as the stable seed for homepage product rails.
 */
export function seoulRotationDay(now = Date.now()): string {
  const shifted = new Date(now - SEOUL_ROTATION_HOUR * 60 * 60 * 1000);
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(shifted);
}

/** Seconds until the next 04:00 KST boundary (minimum 30s). */
export function secondsUntilNextSeoulRotation(now = Date.now()): number {
  const day = seoulRotationDay(now);
  const [y, m, d] = day.split("-").map(Number);
  // rotationDay D covers [D 04:00 KST, D+1 04:00 KST). Next flip = D 19:00 UTC.
  const nextFlipUtc = Date.UTC(y, m - 1, d, 19, 0, 0);
  return Math.max(30, Math.ceil((nextFlipUtc - now) / 1000));
}

export function previousSeoulRotationDay(day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  if (!y || !m || !d) return day;
  const dt = new Date(Date.UTC(y, m - 1, d));
  dt.setUTCDate(dt.getUTCDate() - 1);
  return dt.toISOString().slice(0, 10);
}

function previousRotationDay(day: string): string {
  return previousSeoulRotationDay(day);
}

function hashSeed(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

/** Deterministic shuffle — same seed ⇒ same order (homepage daily rails). */
export function seededShuffle<T>(arr: T[], seed: string): T[] {
  const out = [...arr];
  let a = hashSeed(seed);
  const rand = () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    const tmp = out[i];
    out[i] = out[j];
    out[j] = tmp;
  }
  return out;
}

/**
 * `featuredAt` ms for products in `HOME_FEATURED` that are still within
 * `HOME_FEATURED_DAYS` and in stock; otherwise null.
 */
export function homepageFeaturedAt(product: Product, now = Date.now()): number | null {
  const entry = HOME_FEATURED.find((e) => e.id === product.id);
  if (!entry) return null;
  const at = Date.parse(entry.featuredAt);
  if (!Number.isFinite(at)) return null;
  if (now - at > HOME_FEATURED_DAYS * 24 * 60 * 60 * 1000) return null;
  return isProductInStock(product) ? at : null;
}

/** Featured products first (newest `featuredAt`), the rest newest registered. */
function sortWithFeaturedFirst(list: Product[]): Product[] {
  const featured: Array<{ product: Product; at: number }> = [];
  const rest: Product[] = [];
  for (const product of list) {
    const at = homepageFeaturedAt(product);
    if (at == null) rest.push(product);
    else featured.push({ product, at });
  }
  featured.sort((a, b) => b.at - a.at);
  return [...featured.map((f) => f.product), ...sortProducts(rest, "new")];
}

/** Cards need a usable photo; skip catalogue rows that would render blank. */
export function homepageProductHasImage(product: Product): boolean {
  if ((product.image || "").trim()) return true;
  if (product.images?.some((src) => String(src || "").trim())) return true;
  return Boolean(product.variants?.some((v) => (v.image || "").trim()));
}

function homepageVisiblePool(list: Product[], limit: number): Product[] {
  const withImages = list.filter(homepageProductHasImage);
  const imaged = withImages.length >= limit ? withImages : list;
  const inStock = imaged.filter((p) => isProductInStock(p));
  return (inStock.length >= limit ? inStock : imaged).filter(
    (p) => !isHomepageSwimwearProduct(p),
  );
}

/**
 * Daily shuffle for a homepage product row (Bicester / Flannels / similar).
 * HOME_FEATURED still leads; remaining slots prefer products not shown yesterday.
 */
export function rotateHomepageSection(
  list: Product[],
  limit: number,
  rotationDay: string,
  sectionId: string,
): Product[] {
  const eligible = homepageVisiblePool(list, limit);
  const featured: Array<{ product: Product; at: number }> = [];
  const rest: Product[] = [];
  for (const product of eligible) {
    const at = homepageFeaturedAt(product);
    if (at == null) rest.push(product);
    else featured.push({ product, at });
  }
  featured.sort((a, b) => b.at - a.at);

  // One HOME_FEATURED lead keeps manual adds visible; remaining slots rotate.
  const featuredCap = Math.min(1, Math.max(0, limit - 1), featured.length);
  const featuredPick = featured.map((f) => f.product).slice(0, featuredCap);
  const remaining = Math.max(0, limit - featuredPick.length);
  if (remaining === 0) return featuredPick;

  const featuredIds = new Set(featuredPick.map((p) => p.id));
  const restPool = [
    ...featured.map((f) => f.product).filter((p) => !featuredIds.has(p.id)),
    ...rest,
  ];
  const yesterdayIds = new Set(
    seededShuffle(restPool, `${sectionId}:${previousRotationDay(rotationDay)}`)
      .slice(0, remaining)
      .map((p) => p.id),
  );
  const fresh = restPool.filter((p) => !yesterdayIds.has(p.id));
  const overlap = restPool.filter((p) => yesterdayIds.has(p.id));
  const rotated = [
    ...seededShuffle(fresh, `${sectionId}:${rotationDay}:fresh`),
    ...seededShuffle(overlap, `${sectionId}:${rotationDay}:overlap`),
  ].slice(0, remaining);
  return [...featuredPick, ...rotated];
}

/** True when a product belongs on the homepage watches lookbook rail. */
export function isHomepageWatchesRailProduct(product: Product): boolean {
  if (homepageBrandKey(product) !== HOMEPAGE_WATCHES_BRAND) return false;
  if (homepageFeaturedAt(product) != null) return true;
  if (product.subcategory === HOMEPAGE_WATCHES_COLLECTION) return true;
  if (product.cwCollections?.some((c) => c === HOMEPAGE_WATCHES_COLLECTION)) {
    return true;
  }
  return (product.tags || []).includes(HOMEPAGE_WATCHES_COLLECTION);
}

const ID_PREFIX_BRAND: Array<{ prefix: string; brand: string }> = [
  { prefix: "axa-", brand: "arcteryx" },
  { prefix: "axg-", brand: "arcteryx" },
  { prefix: "axo-", brand: "arcteryx" },
  { prefix: "ax-", brand: "arcteryx" },
  { prefix: "ce-", brand: "celine" },
  { prefix: "ch-", brand: "chanel" },
  { prefix: "gc-", brand: "gucci" },
  { prefix: "bv-", brand: "bottega-veneta" },
  { prefix: "gg-", brand: "galvin-green" },
  { prefix: "di-", brand: "dior" },
  { prefix: "pr-", brand: "prada" },
  { prefix: "lv-", brand: "louis-vuitton" },
  { prefix: "mb-", brand: "mulberry" },
  { prefix: "ms-", brand: "mismo" },
  { prefix: "vw-", brand: "vivienne-westwood" },
  { prefix: "bb-", brand: "burberry" },
  { prefix: "bs-", brand: "belstaff" },
  { prefix: "ps-", brand: "paul-smith" },
  { prefix: "cw-", brand: "christopher-ward" },
  { prefix: "lu-", brand: "london-undercover" },
  { prefix: "mc-", brand: "moncler" },
  { prefix: "hb-", brand: "hugo-boss" },
  { prefix: "fm-", brand: "fortnum-mason" },
  { prefix: "of-", brand: "office" },
  { prefix: "hr-", brand: "herno" },
];

const BRAND_ALIASES: Array<{ re: RegExp; brand: string }> = [
  { re: /arc'?teryx|아크테릭스/i, brand: "arcteryx" },
  { re: /celine|셀린/i, brand: "celine" },
  { re: /chanel|샤넬/i, brand: "chanel" },
  { re: /gucci|구찌/i, brand: "gucci" },
  { re: /bottega|보테가/i, brand: "bottega-veneta" },
  { re: /galvin\s*green|갈빈/i, brand: "galvin-green" },
  { re: /dior|디올/i, brand: "dior" },
  { re: /prada|프라다/i, brand: "prada" },
  { re: /louis\s*vuitton|루이\s*비통|\blv\b/i, brand: "louis-vuitton" },
  { re: /mulberry|멀버리/i, brand: "mulberry" },
  { re: /mismo|미스모/i, brand: "mismo" },
  { re: /vivienne|웨스트우드|westwood/i, brand: "vivienne-westwood" },
  { re: /burberry|버버리/i, brand: "burberry" },
  { re: /belstaff|벨스타프/i, brand: "belstaff" },
  { re: /paul\s*smith|폴\s*스미스/i, brand: "paul-smith" },
  { re: /christopher\s*ward|크리스토퍼/i, brand: "christopher-ward" },
  { re: /london\s*undercover|런던언더커버/i, brand: "london-undercover" },
  { re: /moncler|몽클레/i, brand: "moncler" },
  { re: /hugo\s*boss|휴고\s*보스/i, brand: "hugo-boss" },
  { re: /fortnum|포트넘/i, brand: "fortnum-mason" },
  { re: /office\.co\.uk|office-shoes|\boffice\b/i, brand: "office" },
  { re: /herno|에르노/i, brand: "herno" },
];

/** Stable brand key for homepage cross-rail exclusivity. */
export function homepageBrandKey(product: Product): string {
  const id = (product.id || "").toLowerCase();
  for (const { prefix, brand } of ID_PREFIX_BRAND) {
    if (id.startsWith(prefix)) return brand;
  }

  const blob = [product.brand, product.subcategory, ...(product.tags || [])]
    .filter(Boolean)
    .join(" ");
  for (const { re, brand } of BRAND_ALIASES) {
    if (re.test(blob)) return brand;
  }

  const brand = (product.brand || "").trim().toLowerCase();
  if (brand) return brand.replace(/\s+/g, "-");
  return id || "unknown";
}

/**
 * Pick up to `limit` newest in-stock products, skipping brands in `excludeBrands`.
 * Does not soft-fill with excluded brands — empty slots stay empty so another
 * brand can surface rather than repeating a brand already on an earlier rail.
 *
 * With `minBrands`, a repeat of an already-picked brand is skipped while the
 * remaining slots are needed to reach that many brands; skipped products only
 * back-fill when the pool has too few brands.
 */
function pickExclusiveFromPool(
  pool: Product[],
  limit: number,
  excludeBrands: ReadonlySet<string>,
  minBrands: number,
): Product[] {
  const out: Product[] = [];
  const brands = new Set<string>();
  const skipped: Product[] = [];
  for (const product of pool) {
    const key = homepageBrandKey(product);
    if (excludeBrands.has(key) && homepageFeaturedAt(product) == null) continue;
    if (brands.has(key)) {
      const slotsAfter = limit - out.length - 1;
      if (minBrands - brands.size > slotsAfter) {
        skipped.push(product);
        continue;
      }
    }
    out.push(product);
    brands.add(key);
    if (out.length >= limit) break;
  }
  for (const product of skipped) {
    if (out.length >= limit) break;
    out.push(product);
  }
  return out;
}

export function getHomepageRailProductsExclusive(
  list: Product[],
  limit = 4,
  excludeBrands: ReadonlySet<string> = new Set(),
  minBrands = 1,
): Product[] {
  const eligible = homepageVisiblePool(list, limit);
  const pool = sortWithFeaturedFirst(eligible);
  return sortWithFeaturedFirst(
    pickExclusiveFromPool(pool, limit, excludeBrands, minBrands),
  );
}

/**
 * Daily rails: HOME_FEATURED still leads; remaining slots are a stable seeded
 * shuffle that changes at Seoul 04:00. Prefers products that were not in
 * yesterday's 4 so the set visibly changes each morning.
 */
export function getHomepageRailProductsDailyRotated(
  list: Product[],
  limit = 4,
  excludeBrands: ReadonlySet<string> = new Set(),
  minBrands = 1,
  rotationDay = seoulRotationDay(),
  railId = "rail",
): Product[] {
  const eligible = homepageVisiblePool(list, limit);

  const featured: Array<{ product: Product; at: number }> = [];
  const rest: Product[] = [];
  for (const product of eligible) {
    const at = homepageFeaturedAt(product);
    if (at == null) rest.push(product);
    else featured.push({ product, at });
  }
  featured.sort((a, b) => b.at - a.at);

  // One HOME_FEATURED lead keeps manual adds visible; the other slots rotate.
  const featuredCap = Math.min(1, Math.max(0, limit - 1), featured.length);
  const featuredLead = featured.slice(0, featuredCap).map((f) => f.product);
  const featuredLeadIds = new Set(featuredLead.map((p) => p.id));
  const rotatable = [
    ...featured.map((f) => f.product).filter((p) => !featuredLeadIds.has(p.id)),
    ...rest,
  ];

  const yesterdayIds = new Set(
    pickExclusiveFromPool(
      [
        ...featuredLead,
        ...seededShuffle(
          rotatable,
          `${railId}:${previousRotationDay(rotationDay)}`,
        ),
      ],
      limit,
      excludeBrands,
      minBrands,
    ).map((p) => p.id),
  );

  const fresh = rotatable.filter((p) => !yesterdayIds.has(p.id));
  const overlap = rotatable.filter((p) => yesterdayIds.has(p.id));
  const shuffled = [
    ...seededShuffle(fresh, `${railId}:${rotationDay}:fresh`),
    ...seededShuffle(overlap, `${railId}:${rotationDay}:overlap`),
  ];

  const pool = [...featuredLead, ...shuffled];
  return sortWithFeaturedFirst(
    pickExclusiveFromPool(pool, limit, excludeBrands, minBrands),
  );
}

/**
 * Assign products to every category rail in order. Brands claimed by an
 * earlier rail are excluded from later rails.
 *
 * Watches is special-cased: always Christopher Ward New Releases (newest
 * in-stock), independent of other brands' `registeredAt` stamps. On every
 * rail, `HOME_FEATURED` entries lead.
 */
export function assignHomepageCategoryRails(
  rails: HomepageRailSpec[],
  limit = 4,
  rotationDay = seoulRotationDay(),
): Record<string, Product[]> {
  const used = new Set<string>();
  const usedIds = new Set<string>();
  const result: Record<string, Product[]> = {};

  for (const rail of rails) {
    const exclude = new Set(used);
    const blocked = RAIL_BLOCKED_BRANDS[rail.railId];
    if (blocked) {
      for (const brand of blocked) exclude.add(brand);
    }
    const pool = (
      rail.railId === "watches"
        ? rail.products.filter(isHomepageWatchesRailProduct)
        : rail.railId === "luxury"
          ? rail.products.filter((product) => !isExcludedFromSignatureRail(product))
          : rail.products
    ).filter((product) => !usedIds.has(product.id));
    // Watches is CW-only — do not let exclusivity empty the rail if CW somehow
    // appeared earlier (it shouldn't; CW is watches-category only).
    const railExclude =
      rail.railId === "watches"
        ? new Set([...exclude].filter((b) => b !== HOMEPAGE_WATCHES_BRAND))
        : exclude;
    const minBrands =
      rail.railId === "watches" ? 1 : (RAIL_MIN_BRANDS[rail.railId] ?? 4);
    const picked = DAILY_ROTATE_RAILS.has(rail.railId)
      ? getHomepageRailProductsDailyRotated(
          pool,
          limit,
          railExclude,
          minBrands,
          rotationDay,
          rail.railId,
        )
      : getHomepageRailProductsExclusive(pool, limit, railExclude, minBrands);
    result[rail.railId] = picked;
    for (const product of picked) {
      used.add(homepageBrandKey(product));
      usedIds.add(product.id);
    }
  }

  return result;
}
