import type { Metadata, Viewport } from "next";
import { Fraunces, Nanum_Myeongjo, Outfit } from "next/font/google";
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

const display = Fraunces({
  variable: "--font-display",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  display: "swap",
});

const classic = Nanum_Myeongjo({
  variable: "--font-classic",
  subsets: ["latin"],
  weight: ["400", "700", "800"],
  display: "swap",
  // Nanum Myeongjo ships ~276 unicode-range files. Preloading every file
  // bloated HTML (~30KB of <link rel=preload>) for Yeti/Naver crawl size.
  // The browser still fetches only the ranges used on the page.
  preload: false,
});

const body = Outfit({
  variable: "--font-body",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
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
