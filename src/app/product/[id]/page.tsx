import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { JsonLd } from "@/components/JsonLd";
import { ProductDetail } from "@/components/ProductDetail";
import { getProduct, isProductInStock } from "@/data/products";
import { mediaUrl } from "@/lib/product-image";
import { DEFAULT_OG_IMAGE } from "@/lib/seo-metadata";
import { productSearchSnippet } from "@/lib/search-snippet";
import { getSiteUrl } from "@/lib/site";

/** Catalogue HTML is deploy-stable; edge-cache for Naver Yeti download time. */
export const revalidate = 3600;

type Props = {
  params: Promise<{ id: string }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const product = getProduct(id);
  if (!product) {
    return {
      title: "상품을 찾을 수 없습니다",
      robots: { index: false, follow: false },
    };
  }

  const snippet = productSearchSnippet(product);
  const title = snippet.title;
  const description = snippet.description;
  const image = mediaUrl(product.image || product.images?.[0] || "");
  const url = `${getSiteUrl()}/product/${encodeURIComponent(product.id)}`;

  return {
    title,
    description,
    keywords: snippet.keywords,
    alternates: { canonical: url },
    openGraph: {
      title: title.absolute,
      description,
      url,
      type: "website",
      locale: "ko_KR",
      images: image
        ? [{ url: image, alt: snippet.searchName }]
        : [DEFAULT_OG_IMAGE],
    },
    other: {
      "product:price:amount": String(snippet.price),
      "product:price:currency": "KRW",
    },
  };
}

export default async function ProductPage({ params }: Props) {
  const { id } = await params;
  const product = getProduct(id);
  if (!product) notFound();

  // Path-variant deep links only (e.g. /product/cw-…-b0 → parent PDP).
  // Never treat the parent product id itself as a selected colour — CW ids are
  // `cw-{primarySku}`, so that wrongly locked every visit onto the default strap
  // and made `?color=` option clicks look broken.
  const pathVariant =
    id !== product.id
      ? product.variants?.find(
          (v) => v.id === id || `cw-${v.id}` === id || v.sku === id,
        )
      : undefined;
  const colorId = pathVariant?.colorKey || pathVariant?.id;
  const sizeId = pathVariant?.size;

  const site = getSiteUrl();
  const snippet = productSearchSnippet(product);
  const name = snippet.searchName;
  const brand = snippet.brand;
  const image = mediaUrl(product.image || product.images?.[0] || "");
  const listPrice = snippet.price;
  const productUrl = `${site}/product/${encodeURIComponent(product.id)}`;
  const inStock = isProductInStock(product);
  // Do not await listQa()/Blob or searchParams here — both forced private,
  // uncacheable HTML and ~0.6–0.7s waits (Naver "다운로드 소요시간").
  const productLd = {
    "@context": "https://schema.org",
    "@type": "Product",
    name,
    brand: {
      "@type": "Brand",
      name: brand,
    },
    description: snippet.description,
    sku: product.sku || product.id,
    image: image ? [image] : undefined,
    itemCondition: "https://schema.org/NewCondition",
    offers: {
      "@type": "Offer",
      url: productUrl,
      priceCurrency: "KRW",
      price: listPrice,
      priceValidUntil: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000)
        .toISOString()
        .slice(0, 10),
      availability: inStock
        ? "https://schema.org/InStock"
        : "https://schema.org/OutOfStock",
      itemCondition: "https://schema.org/NewCondition",
      seller: {
        "@type": "Organization",
        name: "Briq",
      },
    },
  };

  const breadcrumbLd = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: [
      {
        "@type": "ListItem",
        position: 1,
        name: "홈",
        item: site,
      },
      {
        "@type": "ListItem",
        position: 2,
        name: "쇼핑",
        item: `${site}/shop`,
      },
      {
        "@type": "ListItem",
        position: 3,
        name: brand,
        item: `${site}/shop?q=${encodeURIComponent(brand)}`,
      },
      {
        "@type": "ListItem",
        position: 4,
        name,
        item: productUrl,
      },
    ],
  };

  return (
    <>
      <JsonLd data={[productLd, breadcrumbLd]} />
      <Suspense
        fallback={
          <div
            className="route-loading"
            aria-hidden="true"
            data-route-loading=""
          />
        }
      >
        <ProductDetail product={product} colorId={colorId} sizeId={sizeId} />
      </Suspense>
    </>
  );
}
