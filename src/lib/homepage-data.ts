import type { Product } from "@/data/product-types";
import { isProductInStock } from "@/data/product-utils";
import { homeLookBanners } from "@/data/home-banners";
import {
  getCollection100,
  getHomepageCategoryProducts,
  toProductCardProduct,
} from "@/data/products";
import { isExcludedFromSignatureRail } from "@/lib/signature-rail-exclude";
import { curateCollectionEdit } from "@/lib/collection-edit";
import {
  assignHomepageCategoryRails,
  homepageProductHasImage,
  rotateHomepageSection,
  seoulRotationDay,
} from "@/lib/homepage-rails";

/**
 * Builds the homepage product cards from the full brand catalogues.
 *
 * Heavy (parses hundreds of MB). Only `app/api/home-data/route.ts` and the
 * dynamic-import fallback in `homepage-feed.ts` may import this module — a
 * static import from the page/layout bundles every catalogue into the `/`
 * chunk and makes each cold boot ~9s.
 */
export type HomepageData = {
  rails: Record<string, Product[]>;
  /** Bicester Village outlet, shown above the Flannels rail. */
  bicester: Product[];
  /** Top winter Flannels clearance picks under the Flannels interstitial. */
  flannels: Product[];
  /** SSENSE designer picks under the SSENSE interstitial. */
  ssense: Product[];
  signature: Product[];
  newItems: Product[];
  /** Seoul rotation day these cards belong to (flips at 04:00 KST). */
  rotationDay?: string;
  /** Deployment that built these cards (set by `/api/home-data`). */
  deployKey?: string;
};

/** Homepage Flannels rail size — highest-discount winter layers. */
export const FLANNELS_HOME_LIMIT = 140;

/**
 * Latest winter clearance drop. The homepage rail shows these, in this order,
 * instead of the automatic high-discount mix.
 */
export const FLANNELS_HOME_FEATURED_IDS = [
  "fl-max-mara-womens-madame-icon-wool-cashmere-long-oversized-fit-overcoat-670747",
  "fl-parajumpers-mens-pharrell-duck-down-short-puffer-jacket-604273",
  "fl-cp-company-mens-opal-goggle-parka-605889",
  "fl-tom-ford-mens-wool-bomber-jacket-602442",
  "fl-max-mara-womens-cashmere-cape-oversized-fit-hybrid-jacket-615702",
  "fl-barbour-international-womens-brantley-long-puffer-jacket-663776",
  "fl-moose-knuckles-mens-elington-wool-bomber-jacket-607677",
  "fl-ami-paris-mens-adc-full-zip-wool-harrington-jacket-606257",
  "fl-weekend-max-mara-womens-insulated-short-puffer-jacket-662090",
  "fl-amiri-mens-bones-wool-long-sleeve-varsity-jacket-612663",
  "fl-emporio-armani-womens-c-parka-oversized-fit-hooded-coat-668475",
  "fl-off-white-off-puf-jacket-ld99-661090",
  "fl-the-north-face-mens-mountain-insulated-water-repellent-short-puffer-jacket-323490",
  "fl-boss-womens-classin-boss-tailored-long-overcoat-661873",
  "fl-cp-company-mens-goggle-full-zip-detachable-hood-parka-605888",
  "fl-barbour-international-womens-sawyer-wool-jacket-full-zip-oversized-fit-overcoat-660902",
  "fl-off-white-off-wool-varsity-jkt-ld99-660670",
  "fl-barbour-mens-corden-modern-heritage-quilted-jacket-606183",
  "fl-the-north-face-womens-ex-pile-water-resistant-jacket-663699",
  "fl-barbour-international-womens-water-resistant-windproof-waxed-cotton-long-sleeve-wax-jacket-668881",
  "fl-hugo-mens-micha2241-overcoat-605076",
  "fl-barbour-international-womens-polar-windproof-long-sleeve-slim-fit-quilted-jacket-692051",
  "fl-wrstbhvr-womens-worst-b-hega-bomber-jacket-661669",
  "fl-ted-baker-mens-long-sleeve-quilted-hybrid-jacket-604656",
  "fl-boss-mens-hyde-slim-fit-overcoat-296001",
  "fl-kangol-womens-water-and-wind-resistant-hooded-short-puffer-jacket-662210",
  "fl-adidas-originals-womens-hooded-mid-length-long-sleeve-parka-689548",
  "fl-hugo-mens-nalomat-short-puffer-jacket-602840",
  "fl-barena-mens-borgo-long-sleeve-harrington-jacket-614356",
  "fl-fear-of-god-essentials-mens-trench-coat-604634",
  "fl-tom-ford-womens-leather-jacket-661987",
  "fl-balenciaga-womens-structured-field-jacket-661613",
  "fl-balenciaga-womens-crew-neck-jumper-327100",
  "fl-comme-des-garcons-girl-embroidered-bow-sweatshirt-320202",
  "fl-diesel-womens--structured-tailored-overcoat-661893",
  "fl-magda-butrym-womens-knitted-crew-neck-jumper-320493",
  "fl-gallery-dept-mens-cotton-oversized-fit-cardigan-477351",
  "fl-off-white-chain-arrow-skate-sweatshirt-522128",
  "fl-off-white-mens-skate-crewneck-sweatshirt-523085",
  "fl-gallery-dept-mens-music-lives-on-atk-over-the-head-cotton-hoodie-532671",
  "fl-magda-butrym-womens-fine-knit-crew-neck-jumper-320691",
  "fl-arctic-army-womens-arktos-short-puffer-jacket-663962",
  "fl-arctic-army-womens-arctic-ocean-wool-quilted-funnel-neck-cardigan-663964",
  "fl-anine-bing-womens-logan-wool-long-sleeve-blazer-614504",
  "fl-undercover-mens-standard-fit-cardigan-327109",
  "fl-boss-mens-j-ronnie-01--green-short-puffer-jacket-613934",
  "fl-mm6-maison-margiela-mens-2-in-1-varsity-cardigan-322265",
  "fl-gucci-mens-mohair-cardigan-331213",
  "fl-balmain-mens-stripe-knit-crew-neck-jumper-320166",
  "fl-rick-owens-mens-temple-sheer-sweat-crew-neck-jumper-336433",
] as const;


function discountRatio(p: Product): number {
  const price = p.price ?? 0;
  const compare = p.compareAtPrice ?? 0;
  if (!compare || compare <= price || price <= 0) return 0;
  return (compare - price) / compare;
}

/** Party / formal / swim — keep these off the Flannels homepage rail. */
const FLANNELS_HOME_EXCLUDE =
  /dress|gown|sequin|party|evening|bridal|corset|bodysuit|bikini|swimsuit|heel|sandal|skirt|blouse|camisole|slip|tulle|cocktail|shirt[-\s]*dress|suit[-\s]*jacket|waistcoat|tuxedo|tailored|double[-\s]*breasted|single[-\s]*breasted|biker[-\s]*short|shorts?\b|bandeau|jumper[-\s]*dress|드레스|스팽글|파티|가운|비키니|샌들|힐|스커트|블라우스|바디수트|수트|정장|양복|쇼트/i;

/** Casual winter-friendly pieces (layers + everyday denim/cargo). */
const FLANNELS_HOME_CASUAL =
  /\bcoats?\b|parka|puffer|down|quilt|padded|bomber|varsity|denim[-\s]*jacket|leather[-\s]*jacket|hoodie|fleece|sweat(?:shirt)?|jumper|cardigan|sweater|knit(?:ted)?|wool|cashmere|shearling|gilet|anorak|overcoat|trench|jeans?\b|denim|jogger|cargo|boots?\b|코트|패딩|점퍼|봄버|후드|플리스|스웨터|니트|가디건|진|청바지|조거|카고|부츠|재킷|자켓|질레|파카|퍼퍼/i;

/** Prefer thick layers in the first slots (not bottoms-only). */
const FLANNELS_HOME_LAYER =
  /\bcoats?\b|parka|puffer|down|quilt|padded|bomber|varsity|denim[-\s]*jacket|leather[-\s]*jacket|hoodie|fleece|sweatshirt|jumper(?![-\s]*dress)|cardigan|sweater|shearling|gilet|anorak|overcoat|trench|코트|패딩|점퍼|봄버|후드|플리스|스웨터|니트|가디건|재킷|자켓|질레|파카|퍼퍼/i;

const FLANNELS_HOME_HEAVY =
  /parka|puffer|padded|down|quilt|fleece|shearling|insulated|heavyweight|파카|퍼퍼|패딩|플리스|헤비/i;

const FLANNELS_GENERIC_TAGS = new Set([
  "flannels",
  "fl-women",
  "fl-men",
  "women",
  "men",
  "sale",
  "clothing",
  "shoes",
  "sandals",
  "accessories",
  "bags",
  // PLP leaf tags — not maison brands (were collapsing diversity to "hoodies").
  "hoodies",
  "jackets",
  "knitwear",
  "jeans",
  "coats",
  "trousers",
  "joggers",
  "boots",
  "trainers",
  "gilets",
  "sweatshirts",
  "jumpers",
  "cardigans",
]);

function flannelsText(p: Product): string {
  const tags = Array.isArray(p.tags) ? p.tags.join(" ") : "";
  return `${p.id || ""} ${p.name || ""} ${p.nameKo || ""} ${tags}`;
}

function flannelsGender(p: Product): "w" | "m" | "?" {
  const tags = Array.isArray(p.tags) ? p.tags : [];
  if (tags.includes("fl-women") || tags.includes("women")) return "w";
  if (tags.includes("fl-men") || tags.includes("men")) return "m";
  const t = flannelsText(p).toLowerCase();
  if (t.includes("womens") || t.includes("women") || t.includes("여성")) return "w";
  if (t.includes("mens") || t.includes("남성") || /\bmen\b/.test(t)) return "m";
  return "?";
}

function flannelsBrandKey(p: Product): string {
  // Prefer SKU slug brand (`fl-off-white-womens-…`) over leaf tags.
  const fromId = /^(?:fl)-(.+?)-(?:womens?|mens?)-/i.exec(p.id || "");
  if (fromId?.[1]) return fromId[1].toLowerCase();
  const tags = Array.isArray(p.tags)
    ? p.tags.filter(
        (t) =>
          !FLANNELS_GENERIC_TAGS.has(t) &&
          !FLANNELS_GENERIC_TAGS.has(t.toLowerCase()) &&
          !t.startsWith("fl-"),
      )
    : [];
  if (tags[0]) return tags[0].toLowerCase();
  return ((p.id || "").split("-")[1] || p.id || "").toLowerCase();
}

function flannelsBaseId(id: string): string {
  return id.replace(/-\d{6,}$/, "");
}

function flannelsHomeScore(p: Product): number {
  // Discount leads; winter layer / heavy outerwear only as a light tie-break
  // so 95% jeans do not outrank a 90% parka when both are winter-eligible.
  const t = flannelsText(p);
  let s = discountRatio(p);
  if (FLANNELS_HOME_LAYER.test(t)) s += 0.02;
  if (FLANNELS_HOME_HEAVY.test(t)) s += 0.02;
  return s;
}

/**
 * Diversified Flannels pick from a discount-sorted pool.
 * Brand cap 2, gender soft-cap ~half the rail, layers preferred first.
 */
function pickFlannelsDiverse(pool: Product[], limit: number): Product[] {
  const picked: Product[] = [];
  const seenBase = new Set<string>();
  const brandCount = new Map<string, number>();
  const genderCount: Record<string, number> = { w: 0, m: 0, "?": 0 };
  // 20 → 2/brand; 40 → 4/brand so the extra slots can fill across maisons.
  const brandCap = Math.max(2, Math.ceil(limit / 10));
  const genderCap = Math.max(2, Math.ceil(limit / 2));

  const tryPick = (requireLayer: boolean) => {
    for (const p of pool) {
      if (picked.length >= limit) break;
      const t = flannelsText(p);
      if (requireLayer && !FLANNELS_HOME_LAYER.test(t)) continue;
      const base = flannelsBaseId(p.id);
      if (seenBase.has(base)) continue;
      const brand = flannelsBrandKey(p);
      if ((brandCount.get(brand) || 0) >= brandCap) continue;
      const g = flannelsGender(p);
      if ((g === "w" || g === "m") && (genderCount[g] || 0) >= genderCap) continue;
      picked.push(p);
      seenBase.add(base);
      brandCount.set(brand, (brandCount.get(brand) || 0) + 1);
      genderCount[g] = (genderCount[g] || 0) + 1;
    }
  };

  tryPick(true);
  tryPick(false);
  return picked;
}

/**
 * In-stock Flannels homepage rail: winter layers sorted by discount (high→low).
 * Party / formal / swimwear stay excluded. Default size is 20.
 */
function getFlannelsHomepageProducts(
  limit = FLANNELS_HOME_LIMIT,
  rotationDay = seoulRotationDay(),
): Product[] {
  const pool = getHomepageCategoryProducts("luxury", "flannels");
  const byId = new Map(pool.map((p) => [p.id, p]));
  const featured = FLANNELS_HOME_FEATURED_IDS.map((id) => byId.get(id)).filter(
    (p): p is Product =>
      Boolean(p && isProductInStock(p) && homepageProductHasImage(p)),
  );
  if (featured.length > 0) {
    return rotateHomepageSection(
      featured,
      Math.min(limit, featured.length),
      rotationDay,
      "flannels",
    ).map(toProductCardProduct);
  }
  const scored = pool.filter(
    (p) => {
      if (!isProductInStock(p)) return false;
      const t = flannelsText(p);
      if (FLANNELS_HOME_EXCLUDE.test(t)) return false;
      return FLANNELS_HOME_CASUAL.test(t);
    },
  );
  scored.sort((a, b) => {
    const d = flannelsHomeScore(b) - flannelsHomeScore(a);
    if (d !== 0) return d;
    const layer =
      Number(FLANNELS_HOME_LAYER.test(flannelsText(b))) -
      Number(FLANNELS_HOME_LAYER.test(flannelsText(a)));
    if (layer !== 0) return layer;
    const tb = Date.parse(b.registeredAt || b.updatedAt || "") || 0;
    const ta = Date.parse(a.registeredAt || a.updatedAt || "") || 0;
    return tb - ta;
  });

  const diverse = pickFlannelsDiverse(scored, Math.max(limit * 3, limit));
  return rotateHomepageSection(diverse, limit, rotationDay, "flannels").map(
    toProductCardProduct,
  );
}

let memo: { rotationDay: string; data: HomepageData } | null = null;

export function buildHomepageData(
  rotationDay = seoulRotationDay(),
): HomepageData {
  if (memo?.rotationDay === rotationDay) return memo.data;

  // Skip YS merge here — homepage soft-nav was waiting on the 14MB catalogue.
  const categoryRails = homeLookBanners
    .filter((b) => b.categoryId)
    .map((b) => ({
      railId: b.id,
      products:
        b.id === "luxury"
          ? getHomepageCategoryProducts(b.categoryId).filter(
              (product) => !isExcludedFromSignatureRail(product),
            )
          : getHomepageCategoryProducts(b.categoryId),
    }));
  const rails = assignHomepageCategoryRails(categoryRails, 4, rotationDay);
  const shownIds = new Set(
    Object.values(rails).flatMap((list) => list.map((product) => product.id)),
  );
  const bicester = rotateHomepageSection(
    getHomepageCategoryProducts("luxury", "bicester").filter(
      (product) => !shownIds.has(product.id),
    ),
    24,
    rotationDay,
    "bicester",
  );
  for (const product of bicester) shownIds.add(product.id);
  const flannels = getFlannelsHomepageProducts(FLANNELS_HOME_LIMIT, rotationDay);
  for (const product of flannels) shownIds.add(product.id);
  const ssense = rotateHomepageSection(
    getHomepageCategoryProducts("luxury", "ssense").filter(
      (product) => !shownIds.has(product.id),
    ),
    24,
    rotationDay,
    "ssense",
  );
  for (const product of ssense) shownIds.add(product.id);

  const collectionPool = getCollection100().filter(
    (product) =>
      homepageProductHasImage(product) && !shownIds.has(product.id),
  );
  const curated = curateCollectionEdit(
    collectionPool.length > 0 ? collectionPool : getCollection100(),
  );

  const data: HomepageData = {
    rails: Object.fromEntries(
      Object.entries(rails).map(([id, list]) => [id, list.map(toProductCardProduct)]),
    ),
    bicester: bicester.map(toProductCardProduct),
    flannels,
    ssense: ssense.map(toProductCardProduct),
    signature: curated.signature.map(toProductCardProduct),
    newItems: curated.newItems.map(toProductCardProduct),
    rotationDay,
  };
  memo = { rotationDay, data };
  return data;
}
