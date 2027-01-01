import type { ReactNode } from "react";

type LookBannerCopyProps = {
  eyebrow: string;
  title: string;
  titleKo: string;
  support: ReactNode;
  cta: ReactNode;
};

/**
 * Shared homepage banner lockup. Desktop keeps the existing eyebrow → title →
 * support → CTA order. Phones restyle this block with the mobile hero treatment.
 */
export function LookBannerCopy({
  eyebrow,
  title,
  titleKo,
  support,
  cta,
}: LookBannerCopyProps) {
  return (
    <div className="look-banner__content home-banner-lockup">
      <p className="look-banner__eyebrow">{eyebrow}</p>
      <h2 className="look-banner__title">
        <span className="look-banner__title-en">{title}</span>
        <span className="look-banner__title-ko">{titleKo}</span>
      </h2>
      <span className="look-banner__rule" aria-hidden />
      <div className="look-banner__support">{support}</div>
      {cta}
    </div>
  );
}
