import { get, put } from "@vercel/blob";
import { loadAllBrandCatalogs } from "@/data/brand-catalogs-lazy";
import { getYsCatalogProducts } from "@/data/ys/ys-catalog-lazy";
import { toNaverProductId } from "@/lib/naverpay/order-xml";
import { fetchNpayProxy } from "@/lib/npay-proxy-fetch";
import {
  mergeCounts,
  preferBetterSnapshot,
  scanCatalogResumable,
  type BlobSnapshot,
  type CountRow,
} from "@/lib/product-badge-scan";

/** Roughly the top sellers shown with a purchase badge. */
export const BESTSELLER_BADGE_LIMIT = 30;

const CACHE_MS = 5 * 60 * 1000;
const BLOB_PATH = "badges/npay-summary.json";
const PROXY_TIMEOUT_MS = 5_000;
const CONTINUE_SCAN_MS = 10_000;

export type ProductBadgeStats = {
  buyerCount: number;
  reviewCount: number;
};

export type ProductBadgeSnapshot = {
  ready: boolean;
  source: "npay-summary" | "npay-scan" | "blob-cache" | "unavailable";
  updatedAt: string;
  bestsellers: string[];
  reviews: Record<string, number>;
  buyers: Record<string, number>;
  purchaseProducts: number;
  reviewProducts: number;
};

let memory: { at: number; snapshot: ProductBadgeSnapshot } | null = null;
let inflight: Promise<ProductBadgeSnapshot> | null = null;
let scanInflight: Promise<BlobSnapshot | null> | null = null;
let idIndex: Map<string, string> | null = null;
let catalogIdCache: string[] | null = null;

function proxyConfig() {
  const proxyUrl = process.env.NPAY_PROXY_URL?.replace(/\/$/, "") || "";
  const proxySecret = process.env.NPAY_PROXY_SECRET?.trim() || "";
  return { proxyUrl, proxySecret };
}

function blobEnabled() {
  return Boolean(process.env.BLOB_READ_WRITE_TOKEN);
}

function emptySnapshot(
  source: ProductBadgeSnapshot["source"],
): ProductBadgeSnapshot {
  return {
    ready: false,
    source,
    updatedAt: new Date().toISOString(),
    bestsellers: [],
    reviews: {},
    buyers: {},
    purchaseProducts: 0,
    reviewProducts: 0,
  };
}

function catalogIds(): string[] {
  if (catalogIdCache) return catalogIdCache;
  catalogIdCache = [
    ...loadAllBrandCatalogs().map((product) => product.id),
    ...getYsCatalogProducts().map((product) => product.id),
  ];
  return catalogIdCache;
}

function naverIdIndex(): Map<string, string> {
  if (idIndex) return idIndex;
  const map = new Map<string, string>();
  const rows = [...loadAllBrandCatalogs(), ...getYsCatalogProducts()];
  for (const product of rows) {
    map.set(product.id, product.id);
    map.set(toNaverProductId(product.id), product.id);
  }
  idIndex = map;
  return map;
}

function resolveBriqId(raw: string): string | null {
  const key = raw.trim();
  if (!key) return null;
  return naverIdIndex().get(key) ?? null;
}

function rankSnapshot(
  products: Record<string, CountRow>,
  source: ProductBadgeSnapshot["source"],
  ready: boolean,
): ProductBadgeSnapshot {
  const buyers: Record<string, number> = {};
  const reviews: Record<string, number> = {};
  const ranked: { id: string; buyerCount: number; reviewCount: number }[] = [];

  for (const [id, row] of Object.entries(products)) {
    if (row.buyerCount > 0) {
      buyers[id] = row.buyerCount;
      ranked.push({ id, buyerCount: row.buyerCount, reviewCount: row.reviewCount });
    }
    if (row.reviewCount > 0) reviews[id] = row.reviewCount;
  }

  ranked.sort((a, b) => {
    if (b.buyerCount !== a.buyerCount) return b.buyerCount - a.buyerCount;
    if (b.reviewCount !== a.reviewCount) return b.reviewCount - a.reviewCount;
    return a.id.localeCompare(b.id);
  });

  return {
    ready,
    source,
    updatedAt: new Date().toISOString(),
    bestsellers: ranked.slice(0, BESTSELLER_BADGE_LIMIT).map((row) => row.id),
    reviews,
    buyers,
    purchaseProducts: ranked.length,
    reviewProducts: Object.keys(reviews).length,
  };
}

async function proxyGet(path: string): Promise<Response | null> {
  const { proxyUrl, proxySecret } = proxyConfig();
  if (!proxyUrl || !proxySecret) return null;
  try {
    return await fetchNpayProxy(
      `${proxyUrl}${path}`,
      { headers: { Authorization: `Bearer ${proxySecret}` } },
      PROXY_TIMEOUT_MS,
    );
  } catch {
    return null;
  }
}

function parseCountRow(value: unknown): CountRow | null {
  if (!value || typeof value !== "object") return null;
  const row = value as Record<string, unknown>;
  const buyerCount = Math.max(0, Number(row.buyerCount) || 0);
  const reviewCount = Math.max(
    0,
    Number(row.reviewCount) ||
      (Array.isArray(row.reviews) ? row.reviews.length : 0),
  );
  if (!buyerCount && !reviewCount) return null;
  return { buyerCount, reviewCount };
}

async function readSummary(): Promise<{
  ready: boolean;
  products: Record<string, CountRow>;
} | null> {
  const res = await proxyGet("/summary");
  if (!res || res.status === 404) return null;
  if (!res.ok) return null;
  const data = (await res.json()) as {
    ready?: boolean;
    products?: Record<string, unknown>;
  };
  const products: Record<string, CountRow> = {};
  for (const [rawId, value] of Object.entries(data.products || {})) {
    const briqId = resolveBriqId(rawId);
    const row = parseCountRow(value);
    if (!briqId || !row) continue;
    mergeCounts(products, briqId, row);
  }
  return { ready: Boolean(data.ready), products };
}

async function scanProduct(
  productId: string,
): Promise<{ ready: boolean; row: CountRow | null } | null> {
  const query = new URLSearchParams({
    productId,
    naverProductId: toNaverProductId(productId),
  });
  const res = await proxyGet(`/product?${query}`);
  if (!res?.ok) return null;
  const data = (await res.json()) as Record<string, unknown>;
  return { ready: Boolean(data.ready), row: parseCountRow(data) };
}

async function scanCatalog(
  resume?: BlobSnapshot | null,
  deadlineMs?: number,
): Promise<BlobSnapshot> {
  return scanCatalogResumable({
    ids: catalogIds(),
    resume,
    scanProduct,
    deadlineMs,
  });
}

async function readBlobSnapshot(fresh = false): Promise<BlobSnapshot | null> {
  if (!blobEnabled()) return null;
  try {
    const result = await get(BLOB_PATH, { access: "private", useCache: !fresh });
    if (!result || result.statusCode !== 200 || !result.stream) return null;
    const parsed = JSON.parse(await new Response(result.stream).text()) as BlobSnapshot;
    if (!parsed || typeof parsed !== "object" || !parsed.products) return null;
    return {
      updatedAt: parsed.updatedAt,
      complete: Boolean(parsed.complete),
      cursor: Number(parsed.cursor) || 0,
      catalogSize: Number(parsed.catalogSize) || 0,
      products: parsed.products,
      scannedIds: Array.isArray(parsed.scannedIds) ? parsed.scannedIds : undefined,
    };
  } catch {
    return null;
  }
}

async function writeBlobSnapshot(snapshot: BlobSnapshot) {
  if (!blobEnabled()) return;
  try {
    await put(BLOB_PATH, JSON.stringify(snapshot), {
      access: "private",
      addRandomSuffix: false,
      allowOverwrite: true,
      contentType: "application/json",
      cacheControlMaxAge: 60,
    });
  } catch {
    /* badges still serve from memory if blob write fails */
  }
}

async function persistScanProgress(
  resume: BlobSnapshot | null,
  deadlineMs?: number,
): Promise<BlobSnapshot | null> {
  const ids = catalogIds();
  const scanned = await scanCatalog(resume, deadlineMs);
  const latest = (await readBlobSnapshot(true)) || resume;
  const merged = preferBetterSnapshot(latest, scanned, ids);
  await writeBlobSnapshot(merged);
  if (merged.complete) {
    const snapshot = rankSnapshot(merged.products, "npay-scan", true);
    memory = { at: Date.now(), snapshot };
  }
  return merged;
}

/** Continue an incomplete scan after the storefront response is sent. */
export async function continueBadgeScan(): Promise<void> {
  const { proxyUrl, proxySecret } = proxyConfig();
  if (!proxyUrl || !proxySecret) return;
  if (scanInflight) {
    await scanInflight;
    return;
  }
  scanInflight = (async () => {
    const cached = await readBlobSnapshot(true);
    if (cached?.complete) {
      const ageMs = cached.updatedAt
        ? Date.now() - Date.parse(cached.updatedAt)
        : CACHE_MS;
      if (Number.isFinite(ageMs) && ageMs < CACHE_MS) return cached;
    }
    return persistScanProgress(cached, CONTINUE_SCAN_MS);
  })().finally(() => {
    scanInflight = null;
  });
  await scanInflight;
}

export function badgeScanNeedsContinue(snapshot: ProductBadgeSnapshot): boolean {
  return !snapshot.ready;
}

async function buildSnapshot(): Promise<ProductBadgeSnapshot> {
  const { proxyUrl, proxySecret } = proxyConfig();
  if (!proxyUrl || !proxySecret) {
    const cached = await readBlobSnapshot();
    if (cached?.complete) {
      return rankSnapshot(cached.products, "blob-cache", true);
    }
    if (cached?.products && Object.keys(cached.products).length > 0) {
      return rankSnapshot(cached.products, "blob-cache", false);
    }
    return emptySnapshot("unavailable");
  }

  const summary = await readSummary();
  if (summary) {
    await writeBlobSnapshot({
      updatedAt: new Date().toISOString(),
      complete: true,
      cursor: 0,
      catalogSize: 0,
      products: summary.products,
    });
    return rankSnapshot(summary.products, "npay-summary", summary.ready);
  }

  const cached = await readBlobSnapshot(true);
  if (cached?.products && Object.keys(cached.products).length > 0) {
    return rankSnapshot(cached.products, "blob-cache", Boolean(cached.complete));
  }

  const scanned = await persistScanProgress(cached);
  if (scanned?.complete) {
    return rankSnapshot(scanned.products, "npay-scan", true);
  }
  if (scanned?.products && Object.keys(scanned.products).length > 0) {
    return rankSnapshot(scanned.products, "blob-cache", false);
  }
  return emptySnapshot("npay-scan");
}

export async function getProductBadgeSnapshot(): Promise<ProductBadgeSnapshot> {
  if (memory?.snapshot.ready && Date.now() - memory.at < CACHE_MS) {
    return memory.snapshot;
  }
  if (!proxyConfig().proxyUrl) {
    const cached = await readBlobSnapshot();
    if (cached?.products && Object.keys(cached.products).length > 0) {
      const snapshot = rankSnapshot(
        cached.products,
        "blob-cache",
        Boolean(cached.complete),
      );
      if (snapshot.ready) memory = { at: Date.now(), snapshot };
      return snapshot;
    }
  }
  if (!inflight) {
    inflight = buildSnapshot()
      .then((snapshot) => {
        if (snapshot.ready) memory = { at: Date.now(), snapshot };
        return snapshot;
      })
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

/** Public card payload — product ids and counts only. */
export function toPublicBadgePayload(snapshot: ProductBadgeSnapshot) {
  return {
    ok: true,
    ready: snapshot.ready,
    source: snapshot.source,
    updatedAt: snapshot.updatedAt,
    bestsellers: snapshot.bestsellers,
    reviews: snapshot.reviews,
    purchaseProducts: snapshot.purchaseProducts,
    reviewProducts: snapshot.reviewProducts,
    bestsellerLimit: BESTSELLER_BADGE_LIMIT,
  };
}
