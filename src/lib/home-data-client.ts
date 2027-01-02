import type { Product } from "@/data/product-types";

export type HomeDataPayload = {
  rails?: Record<string, Product[]>;
  bicester?: Product[];
  flannels?: Product[];
  ssense?: Product[];
  signature?: Product[];
  newItems?: Product[];
  deployKey?: string;
  rotationDay?: string;
};

const RETRY_DELAYS_MS = [0, 400, 1200, 2800];

let inflight: Promise<HomeDataPayload> | null = null;
let cached: HomeDataPayload | null = null;
let cachedAt = 0;
const CACHE_MS = 60_000;

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function fetchOnce(): Promise<HomeDataPayload> {
  const res = await fetch("/api/home-data", { cache: "force-cache" });
  if (!res.ok) {
    throw new Error(`home-data ${res.status}`);
  }
  return (await res.json()) as HomeDataPayload;
}

/** Shared homepage card fetch with retry. One in-flight request for every rail. */
export async function loadHomeData(force = false): Promise<HomeDataPayload> {
  if (!force && cached && Date.now() - cachedAt < CACHE_MS) return cached;
  if (!inflight) {
    inflight = (async () => {
      let lastError: unknown;
      for (const delay of RETRY_DELAYS_MS) {
        if (delay) await sleep(delay);
        try {
          const data = await fetchOnce();
          cached = data;
          cachedAt = Date.now();
          return data;
        } catch (err) {
          lastError = err;
        }
      }
      throw lastError instanceof Error
        ? lastError
        : new Error("home-data unavailable");
    })().finally(() => {
      inflight = null;
    });
  }
  return inflight;
}

export function resetHomeDataClientForTests() {
  inflight = null;
  cached = null;
  cachedAt = 0;
}
