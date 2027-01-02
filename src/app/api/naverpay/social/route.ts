import { NextResponse } from "next/server";
import { getProduct } from "@/data/products";
import { toNaverProductId } from "@/lib/naverpay/order-xml";
import { fetchNpayProxy } from "@/lib/npay-proxy-fetch";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type ProxyReview = {
  id?: string;
  score?: number;
  content?: string;
  createdAt?: string;
  option?: string;
  writer?: string;
  photos?: string[];
};

export async function GET(req: Request) {
  const productId = new URL(req.url).searchParams.get("productId")?.trim() || "";
  const product = productId ? getProduct(productId) : undefined;
  if (!product) {
    return NextResponse.json({ error: "unknown product" }, { status: 404 });
  }

  const proxyUrl = process.env.NPAY_PROXY_URL?.replace(/\/$/, "") || "";
  const proxySecret = process.env.NPAY_PROXY_SECRET?.trim() || "";
  if (!proxyUrl || !proxySecret) {
    return NextResponse.json(
      { ready: false, buyerCount: 0, reviews: [] },
      { headers: { "Cache-Control": "no-store" } },
    );
  }

  const query = new URLSearchParams({
    productId: product.id,
    naverProductId: toNaverProductId(product.id),
  });

  try {
    const res = await fetchNpayProxy(`${proxyUrl}/product?${query}`, {
      headers: { Authorization: `Bearer ${proxySecret}` },
    });
    if (!res.ok) {
      return NextResponse.json(
        { ready: false, buyerCount: 0, reviews: [] },
        { headers: { "Cache-Control": "public, s-maxage=60" } },
      );
    }
    const data = (await res.json()) as {
      ready?: boolean;
      buyerCount?: number;
      reviews?: ProxyReview[];
    };
    const reviews = (data.reviews || [])
      .filter((row) => row && (row.content || (row.photos && row.photos.length)))
      .slice(0, 20)
      .map((row) => ({
        id: String(row.id || ""),
        score: Number(row.score) || 0,
        content: String(row.content || ""),
        createdAt: String(row.createdAt || ""),
        option: String(row.option || ""),
        writer: String(row.writer || "구매자"),
        photos: (row.photos || []).filter((url) => url.startsWith("https://")).slice(0, 4),
      }));
    return NextResponse.json(
      {
        ready: Boolean(data.ready),
        buyerCount: Math.max(0, Number(data.buyerCount) || 0),
        reviews,
      },
      { headers: { "Cache-Control": "public, s-maxage=300, stale-while-revalidate=300" } },
    );
  } catch {
    return NextResponse.json(
      { ready: false, buyerCount: 0, reviews: [] },
      { headers: { "Cache-Control": "no-store" } },
    );
  }
}
