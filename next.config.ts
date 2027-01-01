import type { NextConfig } from "next";
import mediaManifest from "./src/data/product-images-manifest.json";

/**
 * Product + banner media live on the `product-images` git tag.
 * On Vercel we do NOT proxy them (that burned Fast Origin Transfer / Hobby
 * fair-use). Point browsers at GitHub raw — jsDelivr 403s under PLP load and
 * once the tag tree exceeds its package limit (broken Flannels thumbs in KR).
 * Pin to the published tip so force-pushes and jsDelivr stay in sync.
 */
const MEDIA_REV =
  (mediaManifest as { tagRev?: string }).tagRev?.replace(/[^a-zA-Z0-9]/g, "").slice(0, 12) ||
  "product-images";
const MEDIA_ORIGIN =
  process.env.MEDIA_ORIGIN ||
  `https://raw.githubusercontent.com/puruemae1-cloud/briq/${MEDIA_REV}/public`;

const nextConfig: NextConfig = {
  // mobile/ is a separate Expo app
  turbopack: {},
  // Native TLS impersonation. Bundling it breaks the platform binary.
  serverExternalPackages: ["impit"],
  // Hide the "N" dev tools badge (dev server only; production never shows it)
  devIndicators: false,
  experimental: {
    optimizePackageImports: ["lucide-react"],
  },
  // Catalogue JSON is read from disk at runtime (src/data/catalog-json.ts).
  outputFileTracingIncludes: {
    "/": ["./catalog-dist/**/*.json.gz"],
    "/**/*": ["./catalog-dist/**/*.json.gz"],
    "/api/qa": [
      "./node_modules/impit/**/*",
      "./node_modules/impit-linux-x64-gnu/**/*",
    ],
    "/api/qa/auto-reply": [
      "./node_modules/impit/**/*",
      "./node_modules/impit-linux-x64-gnu/**/*",
    ],
  },
  // Shop/product HTML only changes with a deploy (catalogue is bundled, cart badge
  // is client-side) and Vercel purges the CDN on deploy, so serve it from the edge
  // instead of waking a cold function that has to load every catalogue.
  // Sets Cache-Control + CDN variants — Vercel-CDN alone was ignored when the
  // route was dynamic (Naver "다운로드 소요시간" from cold PDP Blob/QA waits).
  async headers() {
    const edgeCache = [
      {
        key: "Cache-Control",
        value: "public, s-maxage=3600, stale-while-revalidate=86400",
      },
      {
        key: "CDN-Cache-Control",
        value: "public, s-maxage=3600, stale-while-revalidate=86400",
      },
      {
        key: "Vercel-CDN-Cache-Control",
        value: "public, s-maxage=3600, stale-while-revalidate=86400",
      },
    ];
    return [
      { source: "/shop", headers: edgeCache },
      { source: "/shop/:path*", headers: edgeCache },
      { source: "/product/:id", headers: edgeCache },
      { source: "/brands", headers: edgeCache },
      { source: "/brands/:path*", headers: edgeCache },
      { source: "/guide/:path*", headers: edgeCache },
    ];
  },
  // Serve the index at /sitemap.xml with no redirect.
  // (Naver download-size: keep sitemap 200, no 3xx.) Naver/Google drop
  // sitemap URLs that 3xx (see getSiteUrl comment in site.ts).
  async rewrites() {
    return [{ source: "/sitemap.xml", destination: "/sitemap-index.xml" }];
  },
  async redirects() {
    return [
      // Banners/products are not in the Vercel deploy (product-images tag).
      // Redirect so crawlers hitting https://www.briq.kr/banners/... get 308→CDN
      // instead of 404/400 (Naver "접근 불가한 페이지").
      {
        // Preview homepage heroes stay on this deploy until they land on the
        // product-images tag. Every other banner still redirects to the CDN.
        source:
          "/banners/:path((?!hero-burberry-trench\\.jpg|hero-burberry-trench\\.webp|m/hero-burberry-trench\\.jpg|m/hero-burberry-trench\\.webp|t/hero-burberry-trench\\.jpg|t/hero-burberry-trench\\.webp).*)",
        destination: `${MEDIA_ORIGIN}/banners/:path*`,
        permanent: true,
      },
      {
        source: "/products/:path*",
        destination: `${MEDIA_ORIGIN}/products/:path*`,
        permanent: true,
      },
      // Official GB replaced these Arc'teryx pack SKUs; old shop links 404'd.
      {
        source: "/product/axg-x000008984",
        destination: "/product/axg-x000010348",
        permanent: true,
      },
      {
        source: "/product/axg-x000009581",
        destination: "/product/axg-x000010704",
        permanent: true,
      },
    ];
  },
  env: {
    // Empty locally so `public/` paths keep working in next dev.
    NEXT_PUBLIC_MEDIA_ORIGIN: process.env.VERCEL ? MEDIA_ORIGIN : "",
    NEXT_PUBLIC_VERCEL_ENV: process.env.VERCEL_ENV || "",
  },
};

export default nextConfig;
