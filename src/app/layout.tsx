import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { AdminSessionBoot } from "@/components/AdminSessionBoot";
import { StaleJsRecovery } from "@/components/StaleJsRecovery";
import { BackToTop } from "@/components/BackToTop";
import { BriqAnalytics } from "@/components/BriqAnalytics";
import { JsonLd } from "@/components/JsonLd";
import { NaverWcsScript } from "@/components/NaverWcsScript";
import { PretendardStylesheet } from "@/components/PretendardStylesheet";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { WelcomePopupGate } from "@/components/ArrivalPopups";
import { KEEP_SCROLL_RESTORE_SCRIPT } from "@/lib/keep-scroll";
import { rootMetadata } from "@/lib/seo-metadata";
import {
  DEFAULT_DESCRIPTION,
  SITE_DISPLAY_NAME,
  SITE_NAME_KO,
  getSiteUrl,
} from "@/lib/site";
import "./globals.css";

// Self-hosted OFL files. Fetching Google Fonts at build/dev time is unsafe:
// css2 sometimes returns extensionless /l/font?kit=&skey= URLs, and Next 16.2
// Turbopack then fails the font resolver ("queries have exactly one entry").
const display = localFont({
  src: "../fonts/fraunces-latin.woff2",
  variable: "--font-display",
  weight: "400 600",
  display: "swap",
  adjustFontFallback: "Times New Roman",
});

const classic = localFont({
  src: [
    {
      path: "../fonts/nanum-myeongjo-400.woff2",
      weight: "400",
      style: "normal",
    },
    {
      path: "../fonts/nanum-myeongjo-700.woff2",
      weight: "700",
      style: "normal",
    },
    {
      path: "../fonts/nanum-myeongjo-800.woff2",
      weight: "800",
      style: "normal",
    },
  ],
  variable: "--font-classic",
  display: "swap",
  // Full Korean faces are large. Preloading every weight bloated HTML for
  // Yeti/Naver crawl size. The browser still fetches the faces the page uses.
  preload: false,
  adjustFontFallback: "Times New Roman",
});

const body = localFont({
  src: "../fonts/outfit-latin.woff2",
  variable: "--font-body",
  weight: "400 700",
  display: "swap",
  adjustFontFallback: "Arial",
});

export const metadata: Metadata = rootMetadata;

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const site = getSiteUrl();

  const brandAlternateNames = ["briq", "Briq", "브릭 쇼핑몰"];

  const orgLd = {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: SITE_NAME_KO,
    alternateName: brandAlternateNames,
    url: site,
    logo: `${site}/icon-512.png`,
    description: DEFAULT_DESCRIPTION,
    email: "support@hjstoryltd.com",
    telephone: "+44-7897-535888",
    address: {
      "@type": "PostalAddress",
      streetAddress: "경기도 김포시 고촌읍 은행영사정로23번길 46",
      addressCountry: "KR",
    },
    sameAs: [site, "https://www.instagram.com/briq.kr/"],
  };

  const websiteLd = {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: SITE_NAME_KO,
    alternateName: brandAlternateNames,
    url: site,
    description: DEFAULT_DESCRIPTION,
    inLanguage: "ko-KR",
    potentialAction: {
      "@type": "SearchAction",
      target: {
        "@type": "EntryPoint",
        urlTemplate: `${site}/shop?q={search_term_string}`,
      },
      "query-input": "required name=search_term_string",
    },
  };

  const storeLd = {
    "@context": "https://schema.org",
    "@type": "OnlineStore",
    name: SITE_DISPLAY_NAME,
    alternateName: brandAlternateNames,
    url: site,
    description:
      "영국 명품의류·명품직구·명품구매대행 셀렉트숍. 샤넬·구찌·버버리 등.",
    priceRange: "₩₩₩₩",
    currenciesAccepted: "KRW",
    paymentAccepted: "Naver Pay, Credit Card",
  };

  return (
    <html lang="ko">
      <head>
        <link
          rel="alternate"
          type="application/rss+xml"
          title={`${SITE_DISPLAY_NAME} 신상품`}
          href={`${site}/feed.xml`}
        />
        <script dangerouslySetInnerHTML={{ __html: KEEP_SCROLL_RESTORE_SCRIPT }} />
      </head>
      <body
        className={`${display.variable} ${classic.variable} ${body.variable} antialiased`}
      >
        <JsonLd data={[orgLd, websiteLd, storeLd]} />
        <PretendardStylesheet />
        <div id="top" className="shell">
          <SiteHeader />
          <main className="shell__main">{children}</main>
          <SiteFooter />
        </div>
        <AdminSessionBoot />
        <StaleJsRecovery />
        <BackToTop />
        <WelcomePopupGate />
        <NaverWcsScript />
        <BriqAnalytics />
      </body>
    </html>
  );
}
