import { after, NextResponse } from "next/server";
import {
  badgeScanNeedsContinue,
  continueBadgeScan,
  getProductBadgeSnapshot,
  toPublicBadgePayload,
} from "@/lib/product-badge-stats";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function GET() {
  try {
    const snapshot = await getProductBadgeSnapshot();
    if (badgeScanNeedsContinue(snapshot)) {
      after(() => continueBadgeScan().catch(() => undefined));
    }
    const cacheable = snapshot.ready;
    return NextResponse.json(toPublicBadgePayload(snapshot), {
      headers: cacheable
        ? {
            "Cache-Control": "public, s-maxage=60, stale-while-revalidate=240",
            "CDN-Cache-Control": "public, s-maxage=60, stale-while-revalidate=240",
          }
        : { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json(
      {
        ok: false,
        ready: false,
        source: "unavailable",
        bestsellers: [],
        reviews: {},
        purchaseProducts: 0,
        reviewProducts: 0,
      },
      {
        status: 200,
        headers: { "Cache-Control": "no-store" },
      },
    );
  }
}
