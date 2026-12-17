import type { CSSProperties } from "react";
import { BannerImage } from "@/components/BannerImage";
import { ShopFastLink } from "@/components/ShopFastLink";
import { bannerFocalForSrc } from "@/lib/banner-focal";

/** Bicester Village — two shoppers in front of the Gucci store. */
const IMAGE = "/banners/bicester-village-gucci.jpg";
const HREF = "/shop?category=luxury&sub=bicester";
/** Full scene is already framed; keep the facade and both shoppers centered. */
const FOCAL = "50% 50%";

/**
 * Interstitial above the Flannels rail.
 * Desktop and tablet are 4:3. Phones use the 1:1 crop in /banners/m/.
 */
export function BicesterHomeBanner() {
  const focal = bannerFocalForSrc(IMAGE, FOCAL);

  return (
    <section
      className="look-banner look-banner--bicester look-banner--left look-banner--fullframe"
      style={
        {
          "--look-banner-aspect": "4 / 3",
        } as CSSProperties
      }
      aria-label="영국 비스터빌리지아울렛"
    >
      <ShopFastLink
        href={HREF}
        className="look-banner__hit"
        aria-label="비스터빌리지 쇼핑하러 가기"
      >
        <div className="look-banner__media">
          <BannerImage
            className="look-banner__img"
            src={IMAGE}
            alt="영국 비스터빌리지아울렛 구찌 매장 앞"
            style={focal ? { objectPosition: focal } : undefined}
            loading="lazy"
          />
          <div className="look-banner__shade" aria-hidden />
        </div>
        <div className="look-banner__content">
          <p className="look-banner__eyebrow">BICESTER VILLAGE</p>
          <h2 className="look-banner__title">
            <span className="look-banner__title-en">The Village Edit</span>
            <span className="look-banner__title-ko">영국 비스터빌리지아울렛</span>
          </h2>
          <p className="look-banner__support">
            <span className="look-banner__support-lead">
              관부가세 포함 여부는 상품마다 다릅니다.
            </span>
            <span>각 상품 설명에서 확인해 주세요.</span>
          </p>
          <span className="look-banner__cta">비스터빌리지 쇼핑하러 가기</span>
        </div>
      </ShopFastLink>
    </section>
  );
}
