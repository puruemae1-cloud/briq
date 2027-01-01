import { NextResponse } from "next/server";
import { formatKrw, products, productDisplayPrice } from "@/data/products";
import { mediaUrl } from "@/lib/product-image";
import { newestProductLastmod, SITEMAP_FALLBACK_LASTMOD } from "@/lib/sitemap-chunks";
import { getSiteUrl } from "@/lib/site";
import { sortProducts } from "@/lib/product-sort";

/** RSS for Naver Search Advisor feed submission (fuller item bodies). */
export async function GET() {
  const site = getSiteUrl();
  const newest = sortProducts([...products], "new").slice(0, 40);
  const items = newest
    .map((p) => {
      const name = p.nameKo || p.name;
      const brand = p.brand || "";
      const title = `${brand ? `${brand} ` : ""}${name}`.trim();
      const link = `${site}/product/${encodeURIComponent(p.id)}`;
      const price = formatKrw(productDisplayPrice(p));
      const desc = [
        `${title}.`,
        `가격 ${price}.`,
        "Briq 영국 명품직구·구매대행, 항공배송·관부가세 포함.",
        p.compareAtPrice ? "세일 상품입니다." : "",
      ]
        .filter(Boolean)
        .join(" ");
      const date = p.registeredAt
        ? new Date(p.registeredAt).toUTCString()
        : new Date(SITEMAP_FALLBACK_LASTMOD).toUTCString();
      const image = mediaUrl(p.image || p.images?.[0] || "");
      const enclosure = image
        ? `\n  <enclosure url="${image}" type="image/jpeg" length="0"/>`
        : "";
      return `<item>
  <title><![CDATA[${title}]]></title>
  <link>${link}</link>
  <guid isPermaLink="true">${link}</guid>
  <pubDate>${date}</pubDate>
  <description><![CDATA[${desc}]]></description>${enclosure}
</item>`;
    })
    .join("\n");

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>브릭 briq — 명품의류·명품직구 신상품</title>
  <link>${site}</link>
  <atom:link href="${site}/feed.xml" rel="self" type="application/rss+xml"/>
  <description>영국 셀렉트숍 브릭(briq)의 명품의류·가방·시계·악세서리 신상품 피드. 명품직구·명품구매대행.</description>
  <language>ko</language>
  <lastBuildDate>${newestProductLastmod().toUTCString()}</lastBuildDate>
${items}
</channel>
</rss>`;

  return new NextResponse(xml, {
    headers: {
      "Content-Type": "application/rss+xml; charset=utf-8",
      "Cache-Control": "public, s-maxage=3600, stale-while-revalidate=86400",
    },
  });
}
