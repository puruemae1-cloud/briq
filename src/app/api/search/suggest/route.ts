import { NextRequest, NextResponse } from "next/server";
import { formatKrw, productDisplayPrice } from "@/data/product-utils";
import { toCardProduct } from "@/lib/product-card-dto";
import { mediaUrl } from "@/lib/product-image";
import { getShopProductList } from "@/lib/shop-list";
import {
  SEARCH_QUERY_MAX,
  SEARCH_SUGGEST_LIMIT,
  SUGGESTED_SEARCH_TERMS,
  type SearchSuggestProduct,
  type SearchSuggestResponse,
} from "@/lib/search-suggest";

export const maxDuration = 60;
export const dynamic = "force-dynamic";

function productHref(id: string, colorKey?: string) {
  return colorKey
    ? `/product/${id}?color=${encodeURIComponent(colorKey)}`
    : `/product/${id}`;
}

export async function GET(req: NextRequest) {
  const q = (req.nextUrl.searchParams.get("q") || "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, SEARCH_QUERY_MAX);

  const empty: SearchSuggestResponse = {
    q,
    suggestions: [...SUGGESTED_SEARCH_TERMS],
    products: [],
    total: 0,
  };

  if (!q) {
    return NextResponse.json(empty, {
      headers: {
        "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600",
      },
    });
  }

  try {
    const list = getShopProductList({ q, sort: "new" });
    const products: SearchSuggestProduct[] = list
      .slice(0, SEARCH_SUGGEST_LIMIT)
      .map(toCardProduct)
      .map((product) => ({
        id: product.id,
        name: product.name,
        nameKo: product.nameKo || product.name,
        brand: product.brand,
        priceLabel: formatKrw(productDisplayPrice(product)),
        imageUrl: mediaUrl(product.image),
        href: productHref(product.id, product.shopColorKey),
      }));

    const body: SearchSuggestResponse = {
      q,
      suggestions: SUGGESTED_SEARCH_TERMS.filter((term) =>
        term.toLowerCase().includes(q.toLowerCase()),
      ).slice(0, 6),
      products,
      total: list.length,
    };

    return NextResponse.json(body, {
      headers: {
        "Cache-Control": "public, s-maxage=60, stale-while-revalidate=300",
        "CDN-Cache-Control": "public, s-maxage=60, stale-while-revalidate=300",
        "Vercel-CDN-Cache-Control":
          "public, s-maxage=60, stale-while-revalidate=300",
      },
    });
  } catch (err) {
    console.error("[api/search/suggest]", err);
    return NextResponse.json(
      { ...empty, error: "suggest_unavailable" },
      { status: 503 },
    );
  }
}
