#!/usr/bin/env node
/**
 * Write gzipped, minified copies of every catalogue JSON the site reads at
 * runtime to catalog-dist/ (see src/data/catalog-json.ts). The file list is every
 * `readCatalogJson("…")` literal under src/, so loaders and this script cannot
 * drift apart.
 *
 * Also fails the build when all catalogues together would not fit the
 * serverless heap budget: a failed build keeps the previous deployment live,
 * whereas an oversized one takes the shop down with OOM kills.
 *
 * Run with --expose-gc for an accurate heap measurement.
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import zlib from "node:zlib";
import { assertMonclerNumericSizeOrder } from "../src/lib/apparel-size-rank.mjs";

assertMonclerNumericSizeOrder();

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SRC = path.join(ROOT, "src");
const DATA = path.join(SRC, "data");
const OUT = path.join(ROOT, "catalog-dist");
// Vercel functions have 2GB; leave room for Next/React and concurrent requests.
const HEAP_BUDGET_MB = Number(process.env.CATALOG_HEAP_BUDGET_MB || 1100);

function sourceFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...sourceFiles(p));
    else if (/\.(ts|tsx)$/.test(entry.name)) out.push(p);
  }
  return out;
}

const rels = new Set();
for (const file of sourceFiles(SRC)) {
  const text = fs.readFileSync(file, "utf8");
  for (const m of text.matchAll(/readCatalogJson\(\s*"([^"]+\.json)"\s*\)/g)) {
    rels.add(m[1]);
  }
}
if (!rels.size) {
  console.error("[catalog-dist] no readCatalogJson() calls found");
  process.exit(1);
}

/**
 * Every path on the product-images tag (tree-only fetch, ~10MB / a few seconds),
 * or null when the guard is off or the tag cannot be listed. On by default on
 * Vercel; CATALOG_IMAGE_GUARD=1/0 forces it on/off elsewhere.
 */
function tagImagePaths() {
  const flag = process.env.CATALOG_IMAGE_GUARD;
  if (flag === "0" || (!process.env.VERCEL && flag !== "1")) return null;
  const repo = `https://github.com/${process.env.GITHUB_REPOSITORY || "puruemae1-cloud/briq"}.git`;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "briq-tag-"));
  const git = (...args) =>
    spawnSync("git", ["-C", dir, ...args], { encoding: "utf8", timeout: 180_000, maxBuffer: 256 << 20 });
  try {
    spawnSync("git", ["init", "-q", "--bare", dir]);
    const fetched = git(
      "fetch", "-q", "--depth=1", "--filter=blob:none", repo,
      "+refs/tags/product-images:refs/tags/product-images",
    );
    const listed = fetched.status === 0 && git("ls-tree", "-r", "--name-only", "product-images", "public/products/");
    if (!listed || listed.status !== 0) {
      console.warn("[catalog-dist] WARN could not list product-images tag — image guard skipped");
      return null;
    }
    const onTag = new Set(listed.stdout.split("\n").filter(Boolean).map((p) => p.slice("public".length)));
    // A configured public origin means new photos may live on Blob rather than
    // the tag. Do not hide those products; the browser falls back to GitHub.
    try {
      const blob = JSON.parse(fs.readFileSync(path.join(DATA, "product-blob-origin.json"), "utf8"));
      if (String(blob.origin || "").startsWith("https://") || process.env.NEXT_PUBLIC_PRODUCT_BLOB_ORIGIN) {
        console.log("[catalog-dist] product blob origin configured — tag miss will not hide photos");
        return null;
      }
    } catch {
      // Empty origin — tag-only CDN is the current live path.
    }
    return onTag;
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

/**
 * Drop gallery frames that are not on the CDN and hide products left without a
 * primary photo, so a failed image upload shows fewer photos rather than broken ones.
 */
/** Amplience / Frasers UK hotlinks stall for many KR visitors — not shippable. */
function isForbiddenHotlink(src) {
  return typeof src === "string" && /cdn\.media\.amplience\.net|frasersdev/i.test(src);
}

function guardImages(rel, products, onTag) {
  const ok = (src) => {
    if (typeof src !== "string") return true;
    if (isForbiddenHotlink(src)) return false;
    if (!src.startsWith("/products/")) return true;
    return onTag.has(src.split("?")[0]);
  };
  const fix = (item) => {
    if (Array.isArray(item.images)) item.images = item.images.filter(ok);
    if (item.hoverImage && !ok(item.hoverImage)) delete item.hoverImage;
    if (item.image && !ok(item.image)) item.image = item.images?.[0];
    return Boolean(item.image);
  };
  let frames = 0;
  const kept = products.filter((p) => {
    const before = JSON.stringify(p);
    const keep = fix(p);
    for (const v of p.variants ?? []) {
      if (!fix(v)) v.image = p.image;
    }
    if (JSON.stringify(p) !== before) frames++;
    return keep;
  });
  const hidden = products.length - kept.length;
  if (hidden > Math.max(20, products.length * 0.3)) {
    console.warn(`[catalog-dist] WARN ${rel}: ${hidden}/${products.length} products lack CDN photos — not hiding them`);
    return products;
  }
  if (hidden || frames) {
    console.warn(`[catalog-dist] ${rel}: hid ${hidden} product(s) without CDN photos, trimmed images on ${frames}`);
  }
  return kept;
}

// Shared with scripts/catalog_quality_guard.py.
const QUALITY_RULES = JSON.parse(
  fs.readFileSync(path.join(ROOT, "scripts/catalog-quality-rules.json"), "utf8"),
);
const anyOf = (list) => list.map((p) => `(?:${p})`).join("|");
const UI_NOISE_RE = new RegExp(anyOf(QUALITY_RULES.stripFromName), "gi");
const REJECT_NAME_RE = new RegExp(anyOf(QUALITY_RULES.rejectName), "i");
const PLACEHOLDER_RE = new RegExp(QUALITY_RULES.placeholderImage, "i");
const isPlaceholder = (src) => typeof src === "string" && PLACEHOLDER_RE.test(src);

/**
 * Strip scraped page controls ("Previous images Next images") from names and
 * hide products whose name is an error page or whose only photo is a placeholder.
 */
function guardQuality(rel, products) {
  let touched = 0;
  const kept = products.filter((p) => {
    const rows = [p, ...(Array.isArray(p.variants) ? p.variants : [])];
    let changed = false;
    for (const row of rows) {
      for (const key of ["name", "nameKo"]) {
        const value = row[key];
        if (typeof value !== "string") continue;
        const cleaned = value.replace(UI_NOISE_RE, " ");
        if (cleaned !== value) {
          row[key] = cleaned.replace(/\s+/g, " ").replace(/^[\s;,|-]+|[\s;,|-]+$/g, "");
          changed = true;
        }
      }
      if (typeof row.name === "string" && /&(?:[a-zA-Z]+|#\d+|#x[0-9a-fA-F]+);/.test(row.name)) {
        row.name = row.name.replace(/&trade;/gi, "™").replace(/&nbsp;/gi, " ").replace(/&amp;/gi, "&");
        changed = true;
      }
      if (typeof row.nameKo === "string") {
        let ko = row.nameKo.replace(/&trade;/gi, "™").replace(/&nbsp;/gi, " ").replace(/&amp;/gi, "&");
        const en = String(row.name || p.name || "");
        if (/\bHoldall\b/i.test(en)) ko = ko.replaceAll("잡동사니", "홀드올");
        if (/\bholders?\b/i.test(en)) ko = ko.replaceAll("소지자", "홀더");
        if (/\bExplore\b/.test(en)) ko = ko.replaceAll("둘러보기", "익스플로어").replaceAll("살펴보기", "익스플로어");
        if (/\bCheck\b/.test(en) && ko.includes("확인")) {
          ko = ko.replace(/을\s*확인하세요|를\s*확인하세요|확인하세요/g, "").replaceAll("확인", "체크").replace(/\s{2,}/g, " ").trim();
          if (/^(?:city\s+)?check\b/i.test(en) && !ko.includes("체크")) ko = `체크 ${ko}`.trim();
        }
        if (/belstaff|벨스타프/i.test(String(p.brand || "")) && /^watch\s+/i.test(en) && /(보기|시청하기|시계)$/.test(ko)) {
          ko = ko.replace(/시청하기/g, "Watch").replace(/\s*보기$/, "").replace(/\s*시계$/, "");
          if (!/watch/i.test(ko)) ko = `Watch ${ko}`.trim();
        }
        if (ko !== row.nameKo) {
          row.nameKo = ko;
          changed = true;
        }
      }
      if (Array.isArray(row.images) && row.images.some(isPlaceholder)) {
        row.images = row.images.filter((src) => !isPlaceholder(src));
        changed = true;
      }
      if (isPlaceholder(row.hoverImage)) {
        delete row.hoverImage;
        changed = true;
      }
      if (isPlaceholder(row.image)) {
        row.image = row.images?.[0] ?? "";
        changed = true;
      }
    }
    if (changed) {
      touched++;
      if (!p.image) return false;
      for (const v of rows.slice(1)) if (v.image === "") v.image = p.image;
    }
    return !REJECT_NAME_RE.test(p.name ?? "") && !REJECT_NAME_RE.test(p.nameKo ?? "");
  });
  const hidden = products.length - kept.length;
  if (hidden > Math.max(20, products.length * 0.3)) {
    console.error(`[catalog-dist] ${rel}: ${hidden}/${products.length} products have error-page names or placeholder photos`);
    process.exit(1);
  }
  if (hidden || touched) {
    console.warn(`[catalog-dist] ${rel}: quality guard cleaned ${touched}, hid ${hidden} product(s)`);
  }
  return kept;
}

/**
 * Site-wide Korean wording, applied to every catalogue so re-syncs and
 * machine translations cannot bring old terms back.
 */
const KO_TERMS = [
  [/왁스\s?칠한/g, "왁스드"],
  [/왁스\s?칠하여/g, "왁스 처리하여"],
];

function applyKoTerms(text) {
  for (const [from, to] of KO_TERMS) text = text.replace(from, to);
  return text;
}

const DUTY_INCLUDED = "관부가세가 포함된 제품입니다.";
const DUTY_EXCLUDED = "관부가세가 미포함된 제품입니다.";

function isBlogProduct(product) {
  return /blog\.naver\.com/i.test(product?.sourceUrl ?? "");
}

function withoutDutyLine(description) {
  return String(description || "")
    .split("\n")
    .filter((line) => {
      const text = line.trim();
      return text !== DUTY_INCLUDED && text !== DUTY_EXCLUDED;
    })
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/** Keep locked Bicester galleries even if a blog refresh rewrote the catalogue. */
function applyBlogPhotoOverrides(rel, products) {
  if (rel !== "bo/bo-catalog.json") return products;
  const file = path.join(DATA, "bo/blog-photo-overrides.json");
  if (!fs.existsSync(file)) return products;
  const locks = JSON.parse(fs.readFileSync(file, "utf8"));
  let applied = 0;
  for (const product of products) {
    const lock = locks[product.id];
    if (!lock?.images?.length || !lock.image) continue;
    const images = [...lock.images];
    const hover = lock.hoverImage || lock.image;
    product.images = images;
    product.image = lock.image;
    product.hoverImage = hover;
    for (const variant of product.variants || []) {
      variant.images = [...images];
      variant.image = lock.image;
      variant.hoverImage = hover;
    }
    applied += 1;
  }
  if (applied) console.log(`[catalog-dist] applied ${applied} blog photo lock(s)`);
  return products;
}

/** Non-blog catalogues always ship 포함. Blog products keep the blog post line. */
function applyDutyIncluded(rel, products) {
  let stamped = 0;
  for (const product of products) {
    if (isBlogProduct(product)) continue;
    const current = typeof product.descriptionKo === "string" ? product.descriptionKo : "";
    if (current.includes(DUTY_INCLUDED) && !current.includes(DUTY_EXCLUDED)) continue;
    const body = withoutDutyLine(current);
    product.descriptionKo = body ? `${body}\n${DUTY_INCLUDED}` : DUTY_INCLUDED;
    stamped += 1;
  }
  if (stamped) {
    console.warn(`[catalog-dist] ${rel}: stamped 관부가세 포함 on ${stamped} non-blog product(s)`);
  }
  return products;
}

// Keep in sync with scripts/catalog_category_guard.py.
const NON_BAG_RE =
  /\b(caps?|baseball|hats?|beanies?|berets?|scarf|scarves|gloves?|mittens?|snoods?|headbands?|bandanas?|balaclavas?|stoles?)\b|모자|비니|버킷\s?햇|베레모|스카프|머플러|장갑/i;
const BAG_RE =
  /\b(bags?|totes?|pouch(es)?|clutch(es)?|backpacks?|satchels?|crossbody|holdall|duffel|duffle|wallets?|purses?)\b|가방|백팩|핸드백|토트|파우치|클러치/i;
const BAG_TAGS = new Set(["bags", "handbags", "가방", "핸드백"]);

/**
 * Brand bag listings also carry caps and scarves; scrapers that let any bag
 * leaf win file them under bags. Move them to accessories (and out of the
 * bags-only slices).
 */
function guardBagCategory(rel, products) {
  const misfiled = new Set();
  for (const p of products) {
    if (p?.category !== "bags") continue;
    const text = `${p.name ?? ""} ${p.nameKo ?? ""}`;
    if (!NON_BAG_RE.test(text) || BAG_RE.test(text)) continue;
    p.category = "accessories";
    const tags = (p.tags ?? []).filter((t) => !BAG_TAGS.has(t));
    if (!tags.includes("accessories")) tags.push("accessories");
    p.tags = tags;
    misfiled.add(p);
  }
  if (!misfiled.size) return products;
  console.warn(`[catalog-dist] ${rel}: moved ${misfiled.size} non-bag item(s) from bags to accessories`);
  return rel.endsWith("-bags-catalog.json") ? products.filter((p) => !misfiled.has(p)) : products;
}

/**
 * Moncler has no bags department. Backpacks and other bags live under
 * official Accessories → Bags & Small Accessories (mc-acc-bags).
 * Keep in sync with moncler_bag_misfile in scripts/catalog_category_guard.py.
 */
const MC_BAG_RE =
  /\b(backpacks?|totes?|pouch(?:es)?|clutch(?:es)?|satchels?|crossbody|holdalls?|duffels?|duffles?|briefcases?|messengers?|belt\s*bags?)\b|백팩|토트|파우치|클러치|크로스바디|벨트백|메신저|더플/i;

/**
 * Moncler sunglasses publish one lens caliber (for example 57) as the only
 * "size". The official page has no size picker, so that number must not become
 * a selectable Briq size. A colourway with more than one size is left alone.
 */
function normalizeMonclerSunglasses(rel, products) {
  if (rel !== "mc/mc-catalog.json") return 0;
  let fixed = 0;
  for (const p of products) {
    if (p.subcategory !== "mc-acc-sunglasses" && p.subcategory !== "mc-w-acc-sunglasses") continue;
    const variants = Array.isArray(p.variants) ? p.variants : [];
    const byColor = new Map();
    for (const v of variants) {
      const key = v.colorKey || v.colorNameKo || "";
      if (!byColor.has(key)) byColor.set(key, new Set());
      byColor.get(key).add(String(v.size || ""));
    }
    const groups = [...byColor.values()];
    if (!groups.length || groups.some((sizes) => sizes.size !== 1)) continue;
    const lenses = [...new Set(groups.map((sizes) => [...sizes][0]))];
    if (!lenses.every((size) => /^\d+$/.test(size))) continue;
    for (const v of variants) {
      const lens = String(v.size);
      v.size = "원사이즈";
      if (typeof v.name === "string") v.name = v.name.replace(new RegExp(`\\s*/\\s*${lens}$`), " / One size");
      if (typeof v.nameKo === "string") v.nameKo = v.nameKo.replace(new RegExp(`\\s*/\\s*${lens}$`), " / 원사이즈");
    }
    delete p.sizeChart;
    const specs = Array.isArray(p.techSpecs) ? p.techSpecs : [];
    if (!specs.some((s) => s.labelKo === "렌즈")) {
      specs.push({ labelKo: "렌즈", valueKo: lenses.join(", ") });
      p.techSpecs = specs;
    }
    const note = `렌즈 사이즈는 ${lenses.join(", ")}입니다.`;
    if (typeof p.descriptionKo === "string" && !p.descriptionKo.includes("렌즈 사이즈")) {
      p.descriptionKo = p.descriptionKo ? `${p.descriptionKo}\n\n${note}` : note;
    }
    fixed += 1;
  }
  if (fixed) {
    console.warn(`[catalog-dist] ${rel}: lens caliber is not a size on ${fixed} Moncler sunglasses`);
  }
  return fixed;
}

const MC_HANDWRITTEN_STORIES = new Set([
  "mc-bretagne-hooded-mid-length-down-jacket",
  "mc-logo-knit-sweatshirt",
  "mc-vernon-hooded-goretex-ski-jacket",
  "mc-vera-pulse-ankle-boots",
  "mc-carlo-backpack",
]);

function assertMonclerStoryCaptions(rel, products) {
  if (rel !== "mc/mc-catalog.json") return;
  const dupes = [];
  for (const p of products) {
    if (MC_HANDWRITTEN_STORIES.has(p.id)) continue;
    const bodies = (Array.isArray(p.storySections) ? p.storySections : [])
      .map((section) => String(section.bodyKo || "").replace(/\s+/g, ""))
      .filter(Boolean);
    if (bodies.length < 2) continue;
    if (new Set(bodies).size !== bodies.length) dupes.push(p.id);
  }
  if (dupes.length) {
    console.error(
      `[catalog-dist] ${rel}: repeated story captions on ${dupes.length} Moncler products (${dupes.slice(0, 5).join(", ")})`,
    );
    process.exit(1);
  }
}

function assertMonclerOfficialNav(rel, products) {
  if (rel !== "mc/mc-catalog.json") return;
  for (const p of products) {
    const text = `${p.name ?? ""} ${p.nameKo ?? ""}`;
    if (!MC_BAG_RE.test(text)) continue;
    const cols = Array.isArray(p.mcCollections) ? p.mcCollections : [];
    const bagLeaf = p.subcategory === "mc-acc-bags" || p.subcategory === "mc-w-acc-bags";
    const official =
      p.category === "accessories" &&
      bagLeaf &&
      cols.includes("moncler-accessories") &&
      cols.includes(p.subcategory) &&
      !cols.some((c) => c === "moncler-bags" || String(c).startsWith("mc-bags-"));
    if (!official) {
      console.error(
        `[catalog-dist] ${p.id} is a Moncler bag. Keep the official site nav: ` +
          `category "accessories", subcategory "mc-acc-bags" or "mc-w-acc-bags". Do not use Briq's bags category.`,
      );
      process.exit(1);
    }
  }
}

const onTag = tagImagePaths();
if (onTag) console.log(`[catalog-dist] image guard: ${onTag.size} files on product-images tag`);

fs.rmSync(OUT, { recursive: true, force: true });
const parsed = [];
global.gc?.();
const heapBefore = process.memoryUsage().heapUsed;
let bytes = 0;
for (const rel of [...rels].sort()) {
  const src = path.join(DATA, rel);
  if (!fs.existsSync(src)) {
    console.error(`[catalog-dist] missing ${path.relative(ROOT, src)}`);
    process.exit(1);
  }
  let data = JSON.parse(applyKoTerms(fs.readFileSync(src, "utf8")));
  if (!Array.isArray(data)) {
    console.error(`[catalog-dist] ${rel} is not a product array`);
    process.exit(1);
  }
  data = guardQuality(rel, data);
  data = guardBagCategory(rel, data);
  assertMonclerOfficialNav(rel, data);
  normalizeMonclerSunglasses(rel, data);
  assertMonclerStoryCaptions(rel, data);
  data = applyDutyIncluded(rel, data);
  data = applyBlogPhotoOverrides(rel, data);
  if (onTag) data = guardImages(rel, data, onTag);
  const gz = zlib.gzipSync(JSON.stringify(data), { level: 6 });
  const dest = path.join(OUT, `${rel}.gz`);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.writeFileSync(dest, gz);
  bytes += gz.length;
  parsed.push(data);
}
global.gc?.();
const heapMb = (process.memoryUsage().heapUsed - heapBefore) / 1e6;
// Keep the catalogues reachable until measured (V8 may free dead locals early).
parsed.length;
console.log(
  `[catalog-dist] ${rels.size} file(s), ${(bytes / 1e6).toFixed(0)}MB gzipped, ` +
    `~${heapMb.toFixed(0)}MB heap with every catalogue loaded (budget ${HEAP_BUDGET_MB}MB)`,
);
if (heapMb > HEAP_BUDGET_MB) {
  console.error(
    "[catalog-dist] catalogues exceed the serverless heap budget — slim the " +
      "catalogue JSON (or split loaders) before deploying",
  );
  process.exit(1);
}

if (onTag) {
  // TS-literal catalogues (cw, gg, ax, lu) are filtered at load time by
  // dropMissingImages() in src/data/catalog-json.ts using this list.
  const missing = new Set();
  for (const file of sourceFiles(DATA)) {
    const text = fs.readFileSync(file, "utf8");
    for (const m of text.matchAll(/["'`](\/products\/[\w.-]+\/[^"'`\s?#\\]+?\.(?:jpe?g|png|webp|gif|avif))/gi)) {
      if (!m[1].includes("${") && !onTag.has(m[1])) missing.add(m[1]);
    }
  }
  fs.writeFileSync(path.join(OUT, "missing-images.json.gz"), zlib.gzipSync(JSON.stringify([...missing])));
  if (missing.size) console.warn(`[catalog-dist] ${missing.size} TS-catalogue photo(s) missing on the CDN — hidden at runtime`);
}
