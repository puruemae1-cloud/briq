import { after, NextResponse } from "next/server";
import { buildHomepageData } from "@/lib/homepage-data";
import { CARD_DTO_VERSION, toCardProduct } from "@/lib/product-card-dto";
import { HOMEPAGE_DEPLOY_KEY } from "@/lib/homepage-feed";
import {
  readHomepageBlobCache,
  writeHomepageBlobCache,
} from "@/lib/homepage-blob-cache";
import {
  secondsUntilNextSeoulRotation,
  seoulRotationDay,
} from "@/lib/homepage-rails";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

function cacheHeaders() {
  const maxAge = Math.min(300, secondsUntilNextSeoulRotation());
  return {
    "Cache-Control": `public, s-maxage=${maxAge}, stale-while-revalidate=60`,
    "CDN-Cache-Control": `public, s-maxage=${maxAge}, stale-while-revalidate=60`,
    "Vercel-CDN-Cache-Control": `public, s-maxage=${maxAge}, stale-while-revalidate=60`,
  };
}

/**
 * Homepage product cards. Callers add `?v=<deployment>&day=<rotationDay>` so
 * each deploy and each 04:00 KST flip gets a fresh CDN / Data Cache entry.
 *
 * Re-apply `toCardProduct` at the edge so a stale memo / older build cannot
 * ship fat PDP variants into Yeti HTML (Naver download-size).
 *
 * Cold instances reuse a Blob snapshot of the card payload so Bicester /
 * Flannels / 100 Collection do not wait on a full catalogue parse.
 */
export async function GET() {
  const rotationDay = seoulRotationDay();
  const cached = await readHomepageBlobCache(HOMEPAGE_DEPLOY_KEY, rotationDay);
  if (cached?.rails && cached.signature && cached.newItems) {
    return NextResponse.json(cached, { headers: cacheHeaders() });
  }

  const built = buildHomepageData();
  const body = {
    rails: Object.fromEntries(
      Object.entries(built.rails).map(([id, list]) => [
        id,
        list.map(toCardProduct),
      ]),
    ),
    bicester: (built.bicester ?? []).map(toCardProduct),
    flannels: (built.flannels ?? []).map(toCardProduct),
    ssense: (built.ssense ?? []).map(toCardProduct),
    signature: built.signature.map(toCardProduct),
    newItems: built.newItems.map(toCardProduct),
    deployKey: HOMEPAGE_DEPLOY_KEY,
    rotationDay: built.rotationDay ?? rotationDay,
    dto: CARD_DTO_VERSION,
  };
  after(() =>
    writeHomepageBlobCache(HOMEPAGE_DEPLOY_KEY, rotationDay, body).catch(
      () => undefined,
    ),
  );
  return NextResponse.json(body, { headers: cacheHeaders() });
}
