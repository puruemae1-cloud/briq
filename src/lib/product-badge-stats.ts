import { get, put } from "@vercel/blob";
import { loadAllBrandCatalogs } from "@/data/brand-catalogs-lazy";
import { getYsCatalogProducts } from "@/data/ys/ys-catalog-lazy";
import { toNaverProductId } from "@/lib/naverpay/order-xml";

/** Roughly the top sellers shown with a purchase badge. */
export const BESTSELLER_BADGE_LIMIT = 30;

const CACHE_MS = 5 * 60 * 1000;
const BLOB_PATH = "badges/npay-summary.json";
const SCAN_CONCURRENCY = 16;
const SCAN_DEADLINE_MS = 45_000;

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

type CountRow = { buyerCount: number; reviewCount: number };

type BlobSnapshot = {
  updatedAt: string;
  products: Record<string, CountRow>;
};

let memory: { at: number; snapshot: ProductBadgeSnapshot } | null = null;
let inflight: Promise<ProductBadgeSnapshot> | null = null;
let idIndex: Map<string, string> | null = null;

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

function mergeCounts(
  target: Record<string, CountRow>,
  briqId: string,
  row: CountRow,
) {
  const prev = target[briqId] ?? { buyerCount: 0, reviewCount: 0 };
  target[briqId] = {
    buyerCount: Math.max(prev.buyerCount, row.buyerCount),
    reviewCount: Math.max(prev.reviewCount, row.reviewCount),
  };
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
    return await fetch(`${proxyUrl}${path}`, {
      headers: { Authorization: `Bearer ${proxySecret}` },
      cache: "no-store",
    });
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

async function scanCatalog(): Promise<{
  ready: boolean;
  products: Record<string, CountRow>;
}> {
  const ids = [
    ...loadAllBrandCatalogs().map((p) => p.id),
    ...getYsCatalogProducts().map((p) => p.id),
  ];
  const products: Record<string, CountRow> = {};
  let cursor = 0;
  let ready = false;
  const deadline = Date.now() + SCAN_DEADLINE_MS;

  async function worker() {
    while (cursor < ids.length && Date.now() < deadline) {
      const index = cursor;
      cursor += 1;
      const id = ids[index];
      const result = await scanProduct(id);
      if (!result) continue;
      if (result.ready) ready = true;
      if (result.row) mergeCounts(products, id, result.row);
    }
  }

  await Promise.all(
    Array.from({ length: Math.min(SCAN_CONCURRENCY, ids.length) }, () => worker()),
  );
  return { ready, products };
}

async function readBlobSnapshot(): Promise<BlobSnapshot | null> {
  if (!blobEnabled()) return null;
  try {
    const result = await get(BLOB_PATH, { access: "private", useCache: true });
    if (!result || result.statusCode !== 200 || !result.stream) return null;
    const parsed = JSON.parse(await new Response(result.stream).text()) as BlobSnapshot;
    if (!parsed || typeof parsed !== "object" || !parsed.products) return null;
    return parsed;
  } catch {
    return null;
  }
}

async function writeBlobSnapshot(products: Record<string, CountRow>) {
  if (!blobEnabled()) return;
  try {
    const body: BlobSnapshot = {
      updatedAt: new Date().toISOString(),
      products,
    };
    await put(BLOB_PATH, JSON.stringify(body), {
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

async function buildSnapshot(): Promise<ProductBadgeSnapshot> {
  const { proxyUrl, proxySecret } = proxyConfig();
  if (!proxyUrl || !proxySecret) {
    const cached = await readBlobSnapshot();
    if (cached) {
      return rankSnapshot(cached.products, "blob-cache", true);
    }
    return emptySnapshot("unavailable");
  }

  const summary = await readSummary();
  if (summary) {
    await writeBlobSnapshot(summary.products);
    return rankSnapshot(summary.products, "npay-summary", summary.ready);
  }

  const cached = await readBlobSnapshot();
  if (cached?.updatedAt && Date.now() - Date.parse(cached.updatedAt) < CACHE_MS) {
    return rankSnapshot(cached.products, "blob-cache", true);
  }

  const scanned = await scanCatalog();
  if (scanned.ready || Object.keys(scanned.products).length) {
    await writeBlobSnapshot(scanned.products);
    return rankSnapshot(scanned.products, "npay-scan", scanned.ready);
  }

  if (cached) return rankSnapshot(cached.products, "blob-cache", true);
  return emptySnapshot("unavailable");
}

export async function getProductBadgeSnapshot(): Promise<ProductBadgeSnapshot> {
  if (memory && Date.now() - memory.at < CACHE_MS) return memory.snapshot;
  if (!inflight) {
    inflight = buildSnapshot()
      .then((snapshot) => {
        memory = { at: Date.now(), snapshot };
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
