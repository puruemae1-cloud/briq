import type { CSSProperties } from "react";
import { BannerCarousel } from "@/components/BannerCarousel";
import { BannerImage } from "@/components/BannerImage";
import { LookBannerCopy } from "@/components/LookBannerCopy";
import { ShopFastLink } from "@/components/ShopFastLink";
import { pickBanner, type LookBanner } from "@/data/home-banners";
import { bannerFocalForSrc } from "@/lib/banner-focal";
import { mediaUrl } from "@/lib/product-image";

export function LookBannerBlock({ banner }: { banner: LookBanner }) {
  const align = banner.align ?? "left";
  const image = pickBanner(banner.images);
  const focal = bannerFocalForSrc(image, banner.focal);
  const slides = banner.slides?.map((slide) => {
    const slideImage = pickBanner(slide.images);
    return {
      id: slide.id,
      labelKo: slide.labelKo,
      href: slide.href,
      image: slideImage,
      focal: bannerFocalForSrc(slideImage, slide.focal),
      video: slide.videoSrc ? mediaUrl(slide.videoSrc) : undefined,
    };
  });

  return (
    <section
      className={`look-banner look-banner--${banner.id} look-banner--${align}${slides ? " look-banner--carousel" : ""}${banner.fullFrame ? " look-banner--fullframe" : ""}`}
      style={
        banner.fullFrame && banner.aspectRatio
          ? ({
              // Desktop only — mobile overrides via CSS (avoid inline aspect clipping CTAs).
              "--look-banner-aspect": banner.aspectRatio,
            } as CSSProperties)
          : undefined
      }
      aria-label={`${banner.titleKo} ${banner.eyebrow}`}
    >
      {slides ? (
        <>
          <BannerCarousel slides={slides} />
          <LookBannerCopy
            eyebrow={banner.eyebrow}
            title={banner.title}
            titleKo={banner.titleKo}
            support={banner.support}
            cta={
              <ShopFastLink href={banner.href} className="look-banner__cta">
                {banner.cta}
              </ShopFastLink>
            }
          />
        </>
      ) : (
        <ShopFastLink
          href={banner.href}
          className="look-banner__hit"
          aria-label={banner.cta}
        >
          <div className="look-banner__media">
            <BannerImage
              className="look-banner__img"
              src={image}
              alt={`${banner.titleKo} ${banner.eyebrow}`.trim()}
              style={focal ? { objectPosition: focal } : undefined}
              loading="lazy"
            />
            <div className="look-banner__shade" aria-hidden />
          </div>
          <LookBannerCopy
            eyebrow={banner.eyebrow}
            title={banner.title}
            titleKo={banner.titleKo}
            support={banner.support}
            cta={<span className="look-banner__cta">{banner.cta}</span>}
          />
        </ShopFastLink>
      )}
    </section>
  );
}
