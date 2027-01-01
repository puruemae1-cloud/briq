/**
 * Briq product photo standard
 * ----------------------------
 * Every catalog photo is rendered inside a fixed 4:5 frame with
 * `object-fit: contain`, so mixed camera crops / brand assets still
 * line up cleanly on the homepage, shop grids, PDP, and cart.
 *
 * When adding or replacing product images under `/public/products/`:
 * - Prefer JPG/WebP, ~1600×2000 (4:5) or larger with the same ratio
 * - Subject centered; CSS frame pad is minimal so white studio mats blend with the page
 * - Plain / soft studio background preferred (White for Gucci packshots)
 * - Avoid extreme close-ups that crop the product edge
 * - Variant colors should share the same framing & crop style
 * - Gallery order for cards: [0] primary packshot, [1+] remaining frames
 *   (hover / PLP swap should be included but primary stays first)
 * - Card hover / carousel uses official PLP swap order when possible
 *   (Gucci: on-model type-100; Arc'teryx: *-Hover.jpg; Paul Smith: PLP imageInfo[1])
 *
 * Do not rely on CSS `cover` for catalog photos — always go through
 * `ProductImage` / `.product-frame` so future updates stay uniform.
 */

import type {  Product, ProductVariant  } from "@/data/product-types";
import blobOriginFile from "@/data/product-blob-origin.json";
import { bannerMediaVersion } from "@/lib/banner-media-version";
import { productMediaVersion } from "@/lib/product-media-version";

/** Public product-photo origin. Empty keeps today's GitHub tag URLs. */
export function productBlobOrigin(): string {
  const env = (process.env.NEXT_PUBLIC_PRODUCT_BLOB_ORIGIN || "").replace(/\/$/, "");
  if (env) return env;
  return String((blobOriginFile as { origin?: string }).origin || "").replace(/\/$/, "");
}

function blobUrlFor(src: string): string {
  const origin = productBlobOrigin();
  if (!origin || !src.startsWith("/products/")) return "";
  return `${origin}${encodeMediaPath(src)}`;
}

function githubUrlFromBlobUrl(url: string): string {
  const blobOrigin = productBlobOrigin();
  if (!blobOrigin || !url.startsWith(`${blobOrigin}/`)) return "";
  const encodedPath = url.slice(blobOrigin.length).split("?")[0];
  if (!encodedPath.startsWith("/products/")) return "";
  const origin = preferredMediaOrigin(process.env.NEXT_PUBLIC_MEDIA_ORIGIN || "");
  if (!origin) return "";
  let out = `${origin}${encodedPath}`;
  const v = productMediaVersion();
  if (v) out += `?v=${encodeURIComponent(v)}`;
  return out;
}

function blobOriginVersion(): string {
  return String((blobOriginFile as { updatedAt?: string | null }).updatedAt || "");
}

/**
 * Pin CDN URLs to the published product-images tip (manifest tagRev).
 * jsDelivr `@product-images` 403s once the tag tree grows ("Package size
 * exceeded"); the same path works when addressed by commit sha.
 */
function mediaRev(): string {
  return productMediaVersion() || "product-images";
}

/** Primary CDN — GitHub raw (stable in KR; matches next.config MEDIA_ORIGIN). */
export function mediaOriginPrimary(): string {
  return `https://raw.githubusercontent.com/puruemae1-cloud/briq/${mediaRev()}/public`;
}

/** Secondary CDN — jsDelivr commit pin (Asia PoPs when raw stalls). */
export function mediaOriginFallback(): string {
  return `https://cdn.jsdelivr.net/gh/puruemae1-cloud/briq@${mediaRev()}/public`;
}

/** @deprecated Prefer mediaOriginPrimary() — kept for older imports. */
export const MEDIA_ORIGIN_PRIMARY =
  "https://raw.githubusercontent.com/puruemae1-cloud/briq/product-images/public";
/** @deprecated Prefer mediaOriginFallback(). */
export const MEDIA_ORIGIN_FALLBACK =
  "https://cdn.jsdelivr.net/gh/puruemae1-cloud/briq@product-images/public";

function preferredMediaOrigin(origin: string): string {
  // Honour next.config / env. Do NOT rewrite raw → jsDelivr: jsDelivr 403s
  // under PLP load and on large tag trees (broken Flannels thumbs in KR).
  return origin.replace(/\/$/, "");
}

function swapCdnHost(url: string): string {
  const rawRe =
    /raw\.githubusercontent\.com\/puruemae1-cloud\/briq\/[^/]+\/public/;
  const jdRe =
    /cdn\.jsdelivr\.net\/gh\/puruemae1-cloud\/briq@[^/]+\/public/;
  if (rawRe.test(url)) {
    return url.replace(rawRe, mediaOriginFallback().replace(/^https:\/\//, ""));
  }
  if (jdRe.test(url)) {
    return url.replace(jdRe, mediaOriginPrimary().replace(/^https:\/\//, ""));
  }
  return "";
}


/**
 * Encode each path segment so catalog paths with spaces or literal `%XX`
 * folder names (e.g. `lumi%C3%A8re`) resolve on jsDelivr / raw GitHub.
 * Do not decode first — those `%` characters are part of the folder name.
 */
function encodeMediaPath(src: string): string {
  if (!src.startsWith("/")) return src;
  return src
    .split("/")
    .map((seg, i) => (i === 0 && seg === "" ? "" : encodeURIComponent(seg)))
    .join("/");
}


/**
 * On Vercel, heavy `/products/*` and `/banners/*` assets are not shipped in the
 * deploy. Point the browser at the GitHub `product-images` tag so image bytes
 * never count against Vercel Fast Origin Transfer.
 * Locally this is a no-op and files under `public/` are used.
 */
export function mediaUrl(src: string | undefined | null): string {
  if (!src) return "";
  if (/^https?:\/\//i.test(src) || src.startsWith("data:") || src.startsWith("blob:")) {
    return src;
  }
  const origin = preferredMediaOrigin(process.env.NEXT_PUBLIC_MEDIA_ORIGIN || "");
  if (!origin) return src;
  const blob = blobUrlFor(src);
  if (blob) {
    const v = blobOriginVersion();
    return v ? `${blob}?v=${encodeURIComponent(v)}` : blob;
  }
  if (src.startsWith("/products/") || src.startsWith("/banners/")) {
    let url = `${origin}${encodeMediaPath(src)}`;
    if (src.startsWith("/banners/")) {
      const v = bannerMediaVersion();
      if (v) url += `?v=${encodeURIComponent(v)}`;
    } else if (src.startsWith("/products/")) {
      const v = productMediaVersion();
      if (v) url += `?v=${encodeURIComponent(v)}`;
    }
    return url;
  }
  return src;
}

/** Alternate absolute URL for the same catalog path (other CDN host). */
export function mediaUrlFallback(src: string | undefined | null): string {
  if (!src) return "";
  if (/^https?:\/\//i.test(src) || src.startsWith("data:") || src.startsWith("blob:")) {
    const github = githubUrlFromBlobUrl(src);
    if (github) return github;
    return swapCdnHost(src);
  }
  if (!src.startsWith("/products/") && !src.startsWith("/banners/")) return "";
  const origin = preferredMediaOrigin(process.env.NEXT_PUBLIC_MEDIA_ORIGIN || "");
  if (!origin) return "";
  const alt = origin.includes("jsdelivr")
    ? mediaOriginPrimary()
    : mediaOriginFallback();
  let url = `${alt}${encodeMediaPath(src)}`;
  if (src.startsWith("/banners/")) {
    const v = bannerMediaVersion();
    if (v) url += `?v=${encodeURIComponent(v)}`;
  } else if (src.startsWith("/products/")) {
    const v = productMediaVersion();
    if (v) url += `?v=${encodeURIComponent(v)}`;
  }
  return url;
}

export const PRODUCT_IMAGE = {
  /** Canonical display ratio for cards, PDP, cart thumbs */
  aspect: "4 / 5",
  /** Recommended upload size (width × height) */
  uploadWidth: 1600,
  uploadHeight: 2000,
  /** Clean white mat behind every product photo (matches page) */
  frameBg: "#ffffff",
} as const;

export type ProductImageTone = "card" | "detail" | "cart" | "swatch";

/** Resolves the catalog image to show for a product / optional variant. */
export function resolveProductImage(
  productImage: string,
  variantImage?: string | null,
) {
  return variantImage?.trim() || productImage;
}

/** Skip Finder duplicate copies like `1 2.jpg` / `3 3.webp`. */
export function isUsableCatalogImage(src: string): boolean {
  const name = src.split("/").pop() || "";
  if (!name) return false;
  if (/\s/.test(name)) return false;
  return true;
}

function uniqueGallery(paths: Array<string | undefined | null>): string[] {
  const out: string[] = [];
  const seen = new Set<string>();
  for (const raw of paths) {
    const src = raw?.trim();
    if (!src || !isUsableCatalogImage(src) || seen.has(src)) continue;
    seen.add(src);
    out.push(src);
  }
  return out;
}

function colourwayGallery(product: Product): string[] {
  const charts = new Set(product.sizeChartImages ?? []);
  const gallery = colourwayGalleryRaw(product);
  if (!charts.size) return gallery;
  const photos = gallery.filter((src) => !charts.has(src));
  return photos.length ? photos : gallery;
}

function colourwayGalleryRaw(product: Product): string[] {
  if (product.shopColorKey && product.variants?.length) {
    const colour = product.variants.find(
      (v) => v.colorKey === product.shopColorKey,
    );
    if (colour) {
      return uniqueGallery([
        colour.image,
        colour.hoverImage,
        ...(colour.images ?? []),
        product.image,
        product.hoverImage,
        ...(product.images ?? []),
      ]);
    }
  }

  return uniqueGallery([
    product.image,
    product.hoverImage,
    ...(product.images ?? []),
    ...(product.variants ?? []).flatMap((v) => [
      v.image,
      v.hoverImage,
      ...(v.images ?? []),
    ]),
  ]);
}

/**
 * Gallery for shop cards — primary packshot first, then hover + remaining frames.
 * Caps length so PLP carousels stay light.
 */
export function resolveCardGallery(product: Product, limit = 4): string[] {
  return colourwayGallery(product).slice(0, Math.max(1, limit));
}

/**
 * Second photo for PC card hover — official PLP swap image when available.
 * Explicit `hoverImage` wins; otherwise the first gallery frame that differs
 * from the primary card image.
 */
export function resolveCardHoverImage(product: Product): string | undefined {
  const primary = product.image?.trim();
  if (!primary) return undefined;

  if (product.shopColorKey && product.variants?.length) {
    const colour = product.variants.find(
      (v) => v.colorKey === product.shopColorKey,
    ) as ProductVariant | undefined;
    if (colour?.hoverImage && colour.hoverImage !== primary) {
      return colour.hoverImage;
    }
  }

  if (product.hoverImage && product.hoverImage !== primary) {
    return product.hoverImage;
  }

  const gallery = resolveCardGallery(product);
  return gallery.find((src) => src !== primary);
}
