import type { CSSProperties } from "react";
import { BannerImage } from "@/components/BannerImage";
import { LookBannerCopy } from "@/components/LookBannerCopy";
import { ShopFastLink } from "@/components/ShopFastLink";
import { bannerFocalForSrc } from "@/lib/banner-focal";

/** SSENSE homepage interstitial — product photography from the sample import. */
const IMAGE = "/banners/ssense-home.jpg";
const HREF = "/shop?category=luxury&sub=ssense";
const FOCAL = "50% 42%";

/**
 * Interstitial under the Flannels rail.
 * Mobile lockup uses the shared home-banner typography; support copy has no
 * punctuation so the phone crop stays clean.
 */
export function SsenseHomeBanner() {
  const focal = bannerFocalForSrc(IMAGE, FOCAL);

  return (
    <section
      className="look-banner look-banner--ssense look-banner--left look-banner--fullframe"
      style={
        {
          "--look-banner-aspect": "4 / 3",
        } as CSSProperties
      }
      aria-label="SSENSE"
    >
      <ShopFastLink
        href={HREF}
        className="look-banner__hit"
        aria-label="센스 쇼핑하러 가기"
      >
        <div className="look-banner__media">
          <BannerImage
            className="look-banner__img"
            src={IMAGE}
            alt="SSENSE 디자이너 셀렉션"
            style={focal ? { objectPosition: focal } : undefined}
            loading="lazy"
          />
          <div className="look-banner__shade" aria-hidden />
        </div>
        <LookBannerCopy
          eyebrow="SSENSE EDIT"
          title="The Designer Floor"
          titleKo="디자이너 셀렉션"
          support="컨템포러리 하우스의 새로운 시즌을 한곳에서 만나보세요."
          cta={<span className="look-banner__cta">센스 쇼핑하러 가기</span>}
        />
      </ShopFastLink>
    </section>
  );
}
