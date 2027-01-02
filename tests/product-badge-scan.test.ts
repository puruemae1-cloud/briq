import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  mergeSnapshots,
  preferBetterSnapshot,
  scanCatalogResumable,
  type BlobSnapshot,
  type CountRow,
} from "../src/lib/product-badge-scan.ts";

const IDS = ["a", "b", "c", "d", "e", "f"];

function row(buyerCount: number, reviewCount = 0): CountRow {
  return { buyerCount, reviewCount };
}

describe("resumable badge scan", () => {
  it("keeps partial progress across timed-out scans and completes later", async () => {
    const counts: Record<string, CountRow> = {
      a: row(4, 1),
      c: row(2, 0),
      e: row(0, 3),
      f: row(1, 1),
    };
    let calls = 0;
    const scanProduct = async (id: string) => {
      calls += 1;
      await new Promise((resolve) => setTimeout(resolve, 15));
      return { ready: true, row: counts[id] ?? null };
    };

    const first = await scanCatalogResumable({
      ids: IDS,
      scanProduct,
      deadlineMs: 20,
      concurrency: 2,
    });
    assert.equal(first.complete, false);
    assert.ok((first.scannedIds?.length || 0) >= 1);
    assert.ok((first.scannedIds?.length || 0) < IDS.length);

    const second = await scanCatalogResumable({
      ids: IDS,
      resume: first,
      scanProduct,
      deadlineMs: 20,
      concurrency: 2,
    });
    const mergedSecond = mergeSnapshots(first, second, IDS);
    assert.ok((mergedSecond.scannedIds?.length || 0) > (first.scannedIds?.length || 0));
    assert.equal(mergedSecond.products.a?.buyerCount, 4);

    let guard = 0;
    let current: BlobSnapshot = mergedSecond;
    while (!current.complete && guard < 8) {
      const next = await scanCatalogResumable({
        ids: IDS,
        resume: current,
        scanProduct,
        deadlineMs: 80,
        concurrency: 3,
      });
      current = mergeSnapshots(current, next, IDS);
      guard += 1;
    }

    assert.equal(current.complete, true);
    assert.deepEqual(current.scannedIds, IDS);
    assert.equal(current.products.a?.buyerCount, 4);
    assert.equal(current.products.e?.reviewCount, 3);
    assert.equal(current.products.f?.buyerCount, 1);
    assert.ok(calls >= IDS.length);
  });

  it("does not drop a richer complete snapshot when a later scan is partial", () => {
    const complete: BlobSnapshot = {
      updatedAt: "2027-01-02T00:00:00.000Z",
      complete: true,
      cursor: IDS.length,
      catalogSize: IDS.length,
      products: { a: row(9, 2), b: row(3, 1) },
      scannedIds: IDS,
    };
    const partial: BlobSnapshot = {
      updatedAt: "2027-01-02T00:01:00.000Z",
      complete: false,
      cursor: 2,
      catalogSize: IDS.length,
      products: { a: row(1, 0) },
      scannedIds: ["a", "b"],
    };
    const kept = preferBetterSnapshot(complete, partial, IDS);
    assert.equal(kept.complete, true);
    assert.equal(kept.products.a?.buyerCount, 9);
    assert.equal(kept.products.b?.reviewCount, 1);
  });

  it("rescans only new catalogue ids after the catalogue grows", async () => {
    const resume: BlobSnapshot = {
      updatedAt: "2027-01-02T00:00:00.000Z",
      complete: true,
      cursor: 3,
      catalogSize: 3,
      products: { a: row(5, 1) },
      scannedIds: ["a", "b", "c"],
    };
    const seen: string[] = [];
    const next = await scanCatalogResumable({
      ids: ["a", "b", "c", "d"],
      resume,
      scanProduct: async (id) => {
        seen.push(id);
        return { ready: true, row: id === "d" ? row(2, 2) : null };
      },
      deadlineMs: 200,
      concurrency: 2,
    });
    const merged = mergeSnapshots(resume, next, ["a", "b", "c", "d"]);
    assert.deepEqual(seen, ["d"]);
    assert.equal(merged.complete, true);
    assert.equal(merged.products.a?.buyerCount, 5);
    assert.equal(merged.products.d?.reviewCount, 2);
  });
});
