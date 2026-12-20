import { findCategory, findNavPath } from "@/data/categories";
import {
  brandHeroes,
  brandRootToKey,
  type BrandHeroDef,
  type BrandKey,
} from "@/data/brand-heroes";

const PREFIX_RULES: { re: RegExp; key: BrandKey }[] = [
  {
    re: /^(gucci-accessories|gc-accessories|gc-jewellery|gc-gold-jewellery|gc-silver-jewellery|gc-fashion-jewellery|gc-watches|gc-gifts|gc-women-(fashion-accessories|tech-accessories|travel|wallets|belts|hair-accessories)|gc-men-(fashion-accessories|tech-accessories|travel|wallets|jewellery|gifts))/i,
    key: "gucci-accessories",
  },
  {
    re: /^(gucci-shoes|gc-shoes|gc-women-(shoes|sneakers|moccasins|slippers|sandals|slides|pumps|ballet|boots)|gc-men-(shoes|sneakers|loafers|slides|driving|lace-ups|boots))/i,
    key: "gucci-shoes",
  },
  {
    re: /^(gucci-bags|gc-handbags|gc-women-(shoulder-bags|mini-bags|crossbody-bags|tote-bags|top-handle-bags|backpacks-beltbags|clutches-evening|personalised)|gc-mens-handbags|gc-men-(crossbody-messengers|backpacks|tote-bags|small-bags-pouches|belt-slingbags|duffle-bags))/i,
    key: "gucci-bags",
  },
  { re: /^(gc-|gucci)/i, key: "gucci" },
  { re: /^(bv-|bottega)/i, key: "bottega-veneta" },
  { re: /^(ce-|celine)/i, key: "celine" },
  { re: /^(ys-|saint-laurent|ysl)/i, key: "saint-laurent" },
  { re: /^(vw-|vivienne)/i, key: "vivienne-westwood" },
  { re: /^(bb-|burberry)/i, key: "burberry" },
  { re: /^(ch-watches|chanel-watches)/i, key: "chanel-watches" },
  {
    re: /^(chanel-shoes|ch-shoes|ch-women-(pumps|ballet|elegant-sandals|casual-sandals|loafers|boots|sneakers))/i,
    key: "chanel-shoes",
  },
  {
    re: /^(chanel-bags|ch-handbags|ch-women-(flap-bags|hobo-bags|tote-bowling-bags|bucket-bags|backpacks|evening-bags|mini-bags))/i,
    key: "chanel-bags",
  },
  {
    re: /^(chanel-accessories|ch-jewellery|ch-slg|ch-sunglasses|ch-fragrance|ch-makeup|ch-skincare|ch-other|ch-high-jewellery|ch-fine-jewellery|ch-women-(earrings|necklaces|bracelets|rings|brooches))/i,
    key: "chanel-accessories",
  },
  { re: /^(ch-|chanel)/i, key: "chanel" },
  { re: /^(pr-|prada)/i, key: "prada" },
  { re: /^(arcteryx-shoes|ax-shoes)/i, key: "arcteryx-shoes" },
  { re: /^(ax-|axa-|arcteryx)/i, key: "arcteryx" },
  { re: /^(paul-smith-shoes|ps-shoes)/i, key: "paul-smith-shoes" },
  { re: /^(ps-|paul-smith)/i, key: "paul-smith" },
  { re: /^(belstaff-shoes|bs-shoes)/i, key: "belstaff-shoes" },
  { re: /^(bs-|belstaff)/i, key: "belstaff" },
  { re: /^(gd-|golden-goose)/i, key: "golden-goose" },
  { re: /^(gg-|galvin)/i, key: "galvin-green" },
  { re: /^(cw-|christopher-ward)/i, key: "christopher-ward" },
  { re: /^(bm-|bremont)/i, key: "bremont" },
  { re: /^(lv-|louis-vuitton)/i, key: "louis-vuitton" },
  { re: /^(di-|dior)/i, key: "dior" },
  { re: /^(mb-|mulberry)/i, key: "mulberry" },
  { re: /^(ms-|mismo)/i, key: "mismo" },
  {
    re: /^(all-saints-accessori|al-(men|women)-(accessori|acc-|sunglass|belt|hat|jewell|wallet|scarf))/i,
    key: "all-saints-accessories",
  },
  {
    re: /^(all-saints-bags|al-(men|women)-(bags|handbags|bags-group))/i,
    key: "all-saints-bags",
  },
  {
    re: /^(all-saints-shoes|al-(men|women)-(shoes|boots|flats|heels|trainers|casual-shoes))/i,
    key: "all-saints-shoes",
  },
  { re: /^(all-saints|al-(men|women))/i, key: "all-saints" },
  { re: /^(lu-|london-undercover|umbrellas)/i, key: "london-undercover" },
  { re: /^(moncler-shoes|mc-shoes)/i, key: "moncler-shoes" },
  { re: /^(moncler-accessories|mc-acc)/i, key: "moncler-accessories" },
  { re: /^(moncler|mc-)/i, key: "moncler" },
  { re: /^(flannels|fl-)/i, key: "flannels" },
];

/**
 * When a shop brand (or nested collection under that brand) is selected,
 * return the brand hero definition for the category strip banner + logo.
 */
export function resolveShopBrand(
  category?: string,
  sub?: string,
): BrandHeroDef | null {
  if (!category || category === "all" || !sub) return null;

  const cat = findCategory(category);
  const path = findNavPath(cat?.children, sub);
  if (path?.length) {
    let found: BrandHeroDef | null = null;
    for (const node of path) {
      const key = brandRootToKey[node.id];
      if (key) found = brandHeroes[key];
    }
    if (found) return found;
  }

  const direct = brandRootToKey[sub];
  if (direct) return brandHeroes[direct];

  for (const rule of PREFIX_RULES) {
    if (rule.re.test(sub)) return brandHeroes[rule.key];
  }

  return null;
}
