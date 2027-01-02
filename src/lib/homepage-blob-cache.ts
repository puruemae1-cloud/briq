import { get, put } from "@vercel/blob";

type HomepageCachePayload = {
  rails: Record<string, unknown>;
  bicester?: unknown;
  flannels?: unknown;
  ssense?: unknown;
  signature?: unknown;
  newItems?: unknown;
  rotationDay?: string;
  deployKey?: string;
};

function blobEnabled() {
  return Boolean(process.env.BLOB_READ_WRITE_TOKEN);
}

export function homepageBlobPath(deployKey: string, rotationDay: string) {
  const safeDeploy = deployKey.replace(/[^a-zA-Z0-9._-]/g, "_") || "local";
  const safeDay = rotationDay.replace(/[^0-9-]/g, "") || "day";
  return `home/cards-${safeDeploy}-${safeDay}.json`;
}

export async function readHomepageBlobCache(
  deployKey: string,
  rotationDay: string,
): Promise<HomepageCachePayload | null> {
  if (!blobEnabled()) return null;
  try {
    const result = await get(homepageBlobPath(deployKey, rotationDay), {
      access: "private",
      useCache: true,
    });
    if (!result || result.statusCode !== 200 || !result.stream) return null;
    const parsed = JSON.parse(
      await new Response(result.stream).text(),
    ) as HomepageCachePayload;
    if (!parsed || typeof parsed !== "object" || !parsed.rails) return null;
    return parsed;
  } catch {
    return null;
  }
}

export async function writeHomepageBlobCache(
  deployKey: string,
  rotationDay: string,
  data: HomepageCachePayload,
) {
  if (!blobEnabled()) return;
  try {
    await put(
      homepageBlobPath(deployKey, rotationDay),
      JSON.stringify(data),
      {
        access: "private",
        addRandomSuffix: false,
        allowOverwrite: true,
        contentType: "application/json",
        cacheControlMaxAge: 60,
      },
    );
  } catch {
    /* homepage still serves from the function memo / CDN */
  }
}
