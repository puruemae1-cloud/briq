/** Resumable Naver Pay badge scan helpers. No catalogue imports. */

export type CountRow = { buyerCount: number; reviewCount: number };

export type BlobSnapshot = {
  updatedAt: string;
  complete: boolean;
  cursor: number;
  catalogSize: number;
  products: Record<string, CountRow>;
  scannedIds?: string[];
};

export const SCAN_CONCURRENCY = 24;
export const SCAN_DEADLINE_MS = 12_000;

export function mergeCountRow(
  prev: CountRow | undefined,
  next: CountRow,
): CountRow {
  return {
    buyerCount: Math.max(prev?.buyerCount ?? 0, next.buyerCount),
    reviewCount: Math.max(prev?.reviewCount ?? 0, next.reviewCount),
  };
}

export function mergeCounts(
  target: Record<string, CountRow>,
  briqId: string,
  row: CountRow,
) {
  target[briqId] = mergeCountRow(target[briqId], row);
}

export function snapshotScore(snapshot: BlobSnapshot | null | undefined): number {
  if (!snapshot?.products) return 0;
  let buyers = 0;
  let reviews = 0;
  for (const row of Object.values(snapshot.products)) {
    if (row.buyerCount > 0) buyers += 1;
    if (row.reviewCount > 0) reviews += 1;
  }
  const scanned = snapshot.scannedIds?.length || snapshot.cursor || 0;
  return (
    (snapshot.complete ? 1_000_000_000 : 0) +
    buyers * 10_000 +
    reviews * 100 +
    scanned
  );
}

/** Keep the richer snapshot; never drop known purchase/review counts. */
export function mergeSnapshots(
  existing: BlobSnapshot | null | undefined,
  incoming: BlobSnapshot,
  catalogIds: string[],
): BlobSnapshot {
  const idSet = new Set(catalogIds);
  const products: Record<string, CountRow> = {};
  for (const source of [existing?.products, incoming.products]) {
    if (!source) continue;
    for (const [id, row] of Object.entries(source)) {
      if (!idSet.has(id) && catalogIds.length > 0) continue;
      mergeCounts(products, id, row);
    }
  }

  const scanned = new Set<string>();
  for (const id of existing?.scannedIds || []) {
    if (idSet.has(id)) scanned.add(id);
  }
  for (const id of incoming.scannedIds || []) {
    if (idSet.has(id)) scanned.add(id);
  }
  if (existing?.complete && existing.catalogSize === catalogIds.length) {
    for (const id of catalogIds) scanned.add(id);
  }
  if (incoming.complete && incoming.catalogSize === catalogIds.length) {
    for (const id of catalogIds) scanned.add(id);
  }

  const complete =
    catalogIds.length > 0 && catalogIds.every((id) => scanned.has(id));
  const cursor = catalogIds.findIndex((id) => !scanned.has(id));

  return {
    updatedAt: incoming.updatedAt || existing?.updatedAt || new Date().toISOString(),
    complete,
    cursor: cursor < 0 ? catalogIds.length : cursor,
    catalogSize: catalogIds.length,
    products,
    scannedIds: catalogIds.filter((id) => scanned.has(id)),
  };
}

export function preferBetterSnapshot(
  existing: BlobSnapshot | null | undefined,
  incoming: BlobSnapshot,
  catalogIds: string[],
): BlobSnapshot {
  const merged = mergeSnapshots(existing, incoming, catalogIds);
  if (!existing) return merged;
  // A complete snapshot must not be replaced by a weaker incomplete write.
  if (existing.complete && !merged.complete) {
    return mergeSnapshots(existing, { ...incoming, complete: false }, catalogIds);
  }
  if (snapshotScore(merged) >= snapshotScore(existing)) return merged;
  return mergeSnapshots(incoming, existing, catalogIds);
}

export type ScanProductFn = (
  productId: string,
) => Promise<{ ready: boolean; row: CountRow | null } | null>;

export async function scanCatalogResumable(options: {
  ids: string[];
  resume?: BlobSnapshot | null;
  scanProduct: ScanProductFn;
  deadlineMs?: number;
  concurrency?: number;
  now?: () => number;
}): Promise<BlobSnapshot> {
  const ids = options.ids;
  const now = options.now ?? Date.now;
  const deadline = now() + (options.deadlineMs ?? SCAN_DEADLINE_MS);
  const concurrency = Math.max(
    1,
    Math.min(options.concurrency ?? SCAN_CONCURRENCY, ids.length || 1),
  );

  const resume = options.resume;
  const products: Record<string, CountRow> = { ...(resume?.products || {}) };
  const scanned = new Set<string>();
  if (resume?.scannedIds?.length) {
    for (const id of resume.scannedIds) scanned.add(id);
  }
  // Incomplete legacy snapshots only stored a racy cursor. Keep their counts,
  // but rescan every id so a timed-out worker cannot skip products forever.
  if (resume?.complete && resume.catalogSize === ids.length) {
    for (const id of ids) scanned.add(id);
  }

  const pending = ids.filter((id) => !scanned.has(id));
  let nextIndex = 0;

  async function worker() {
    while (now() < deadline) {
      const index = nextIndex;
      nextIndex += 1;
      if (index >= pending.length) return;
      const id = pending[index];
      let result = await options.scanProduct(id);
      if (!result) result = await options.scanProduct(id);
      // Timeouts stay unscanned so the next run retries them.
      if (!result) continue;
      scanned.add(id);
      if (result.row) mergeCounts(products, id, result.row);
    }
  }

  if (pending.length > 0) {
    await Promise.all(Array.from({ length: concurrency }, () => worker()));
  }

  const scannedIds = ids.filter((id) => scanned.has(id));
  const complete = ids.length > 0 && scannedIds.length === ids.length;
  const cursor = ids.findIndex((id) => !scanned.has(id));
  return {
    updatedAt: new Date().toISOString(),
    complete,
    cursor: cursor < 0 ? ids.length : cursor,
    catalogSize: ids.length,
    products,
    scannedIds,
  };
}
