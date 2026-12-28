"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { BraceletResizeControls } from "@/components/BraceletResizeControls";
import { ProductEngagement } from "@/components/ProductEngagement";
import { ProductGallery } from "@/components/ProductGallery";
import { ProductImage } from "@/components/ProductImage";
import { ProductPurchaseNotice } from "@/components/ProductPurchaseNotice";
import { ProductReviews, ReviewRewardNote } from "@/components/ProductSocial";
import { ProductStorySections } from "@/components/ProductStorySections";
import { ProductTechSpecs } from "@/components/ProductTechSpecs";
import { SizeChartControl } from "@/components/SizeChartControl";
import { ShareLinkButton } from "@/components/ShareLinkButton";
import { NaverPayOrderButton } from "@/components/NaverPayOrderButton";
import type { Product, ProductVariant } from "@/data/product-types";
import type { QaItem } from "@/lib/qa-store";
import {
  formatKrw,
  isProductInStock,
  isVariantInStock,
  productOfficialEnglishName,
  productSalePercent,
} from "@/data/product-utils";
import { cartUnitPrice } from "@/lib/cart-price";
import { needsChanelMobilePackshotZoom, needsChanelPcPackshotZoom } from "@/lib/ch-packshot-zoom";
import { mediaUrl, resolveProductImage } from "@/lib/product-image";
import { compareAxSizes } from "@/lib/ax-size-order";
import { productShoppingFace } from "@/lib/search-snippet";

type ColorGroup = {
  key: string;
  nameKo: string;
  image: string;
  variants: ProductVariant[];
  inStock: boolean;
};

function ColorSwatches({
  productId,
  colors,
  selectedKey,
  size,
  idPrefix,
}: {
  productId: string;
  colors: ColorGroup[];
  selectedKey?: string;
  size?: string;
  idPrefix: string;
}) {
  return (
    <div className="variant-grid">
      {colors.map((c) => {
        const active = c.key === selectedKey;
        const soldOut = !c.inStock;
        const href = size
          ? `/product/${productId}?color=${encodeURIComponent(c.key)}&size=${encodeURIComponent(size)}`
          : `/product/${productId}?color=${encodeURIComponent(c.key)}`;
        return (
          <Link
            key={`${idPrefix}-${c.key}`}
            href={href}
            scroll={false}
            replace
            aria-current={active ? "true" : undefined}
            aria-disabled={soldOut ? true : undefined}
            className={`variant-swatch${active ? " is-active" : ""}${soldOut ? " is-sold-out" : ""}`}
            title={soldOut ? `${c.nameKo} · Sold Out` : c.nameKo}
          >
            <ProductImage src={c.image} alt={c.nameKo} tone="swatch" />
            <span>{c.nameKo}</span>
            {soldOut ? (
              <span className="variant-swatch__sold">Sold Out</span>
            ) : null}
          </Link>
        );
      })}
    </div>
  );
}

function sizeTrack(labels: string[]) {
  const longest = labels.reduce((n, label) => Math.max(n, label.trim().length), 0);
  // 5.75rem fits labels such as "IT 38.5" and "One Size". Longer copy grows
  // every box on that product together so they stay the same size.
  return `repeat(auto-fill, max(5.75rem, ${longest}ch + 1.15rem))`;
}

function SizePicker({
  productId,
  colorKey,
  sizes,
  selectedSize,
  sizeLabel,
}: {
  productId: string;
  colorKey: string;
  sizes: ProductVariant[];
  selectedSize?: string;
  /** Chip label override — defaults to variant.size / name. */
  sizeLabel?: (v: ProductVariant) => string;
}) {
  const labels = sizes.map((v) => (sizeLabel ? sizeLabel(v) : v.size || v.name));
  return (
    <div className="size-grid" role="list" style={{ gridTemplateColumns: sizeTrack(labels) }}>
      {sizes.map((v) => {
        const size = v.size || v.name;
        const label = sizeLabel ? sizeLabel(v) : size;
        const active = size === selectedSize;
        const soldOut = !v.inStock;
        const hrefColor = v.colorKey || colorKey;
        return (
          <Link
            key={v.id}
            href={`/product/${productId}?color=${encodeURIComponent(hrefColor)}&size=${encodeURIComponent(size)}`}
            scroll={false}
            replace
            role="listitem"
            aria-current={active ? "true" : undefined}
            aria-disabled={soldOut ? true : undefined}
            className={`size-chip${active ? " is-active" : ""}${soldOut ? " is-sold-out" : ""}`}
            title={soldOut ? `${label} · Sold Out` : label}
          >
            {label}
            {soldOut ? <span className="size-chip__sold">품절</span> : null}
          </Link>
        );
      })}
    </div>
  );
}

/**
 * Product detail with optional bracelet resize + multi-image gallery.
 * Add-to-cart / buy-now use Server Actions.
 */
const DUTY_INCLUDED = "관부가세가 포함된 제품입니다.";
const DUTY_EXCLUDED = "관부가세가 미포함된 제품입니다.";

/** Capacity options whose duty differs per size, listed small → large. */
const CAPACITY_DUTY: Record<string, Record<string, "in" | "out">> = {
  "bo-acqua-di-parma-13978566212": { "50ml": "in", "100ml": "out", "180ml": "out" },
};

function productDutyKind(description?: string): "in" | "out" | null {
  if (!description) return null;
  if (description.includes(DUTY_EXCLUDED)) return "out";
  if (description.includes(DUTY_INCLUDED)) return "in";
  return null;
}

function withoutDutyLine(description: string): string {
  return description
    .split("\n")
    .filter((line) => {
      const text = line.trim();
      return text !== DUTY_INCLUDED && text !== DUTY_EXCLUDED;
    })
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

export function ProductDetail({
  product,
  colorId: colorIdProp,
  sizeId: sizeIdProp,
  initialInquiries = [],
}: {
  product: Product;
  colorId?: string;
  sizeId?: string;
  initialInquiries?: QaItem[];
}) {
  // Read colour/size from the URL on the client so the server page can stay
  // cacheable (no searchParams) — critical for Naver download-time.
  // Query string MUST win over SSR path props: CW parent ids are
  // `cw-{primaryVariantId}`, so path props always looked like the default
  // strap and ignored every `?color=` click (options appeared stuck).
  const searchParams = useSearchParams();
  const pathname = usePathname();
  const colorId =
    searchParams.get("color") ||
    colorIdProp ||
    undefined;
  const sizeId = searchParams.get("size") || sizeIdProp || undefined;

  // A click from a long listing keeps the old scroll offset. On a shorter
  // product page that offset lands on the footer. Open on the product top.
  useLayoutEffect(() => {
    const toTop = () => window.scrollTo(0, 0);
    toTop();
    const id = requestAnimationFrame(toTop);
    return () => cancelAnimationFrame(id);
  }, [pathname]);

  const dockPanelRef = useRef<HTMLDivElement>(null);
  const dockCollapseRef = useRef<HTMLLabelElement>(null);

  useEffect(() => {
    const handle = dockCollapseRef.current;
    const panel = dockPanelRef.current;
    const input = document.getElementById("pdp-dock-options");
    if (!handle || !panel || !(input instanceof HTMLInputElement)) return;

    let startY = 0;
    let dy = 0;
    let dragging = false;

    const onStart = (event: TouchEvent) => {
      if (event.touches.length !== 1) return;
      startY = event.touches[0].clientY;
      dy = 0;
      dragging = false;
      panel.style.transition = "none";
    };

    const onMove = (event: TouchEvent) => {
      if (event.touches.length !== 1) return;
      const next = event.touches[0].clientY - startY;
      if (next > 8) dragging = true;
      if (!dragging) return;
      dy = next;
      event.preventDefault();
      panel.style.transform = `translateY(${dy}px)`;
    };

    const finish = () => {
      if (!dragging) {
        panel.style.transition = "";
        return;
      }
      const close = dy > 48;
      dragging = false;
      dy = 0;
      panel.style.transition = "transform 0.22s ease";
      panel.style.transform = close ? "translateY(100%)" : "translateY(0px)";
      const blockClick = (event: Event) => {
        event.preventDefault();
        event.stopPropagation();
      };
      handle.addEventListener("click", blockClick, true);
      window.setTimeout(() => handle.removeEventListener("click", blockClick, true), 500);
      let settled = false;
      const settle = () => {
        if (settled) return;
        settled = true;
        panel.removeEventListener("transitionend", settle);
        if (close) input.checked = false;
        panel.style.transition = "none";
        panel.style.transform = "";
        window.requestAnimationFrame(() => {
          panel.style.transition = "";
        });
      };
      panel.addEventListener("transitionend", settle);
      window.setTimeout(settle, 280);
    };

    handle.addEventListener("touchstart", onStart, { passive: true });
    handle.addEventListener("touchmove", onMove, { passive: false });
    handle.addEventListener("touchend", finish);
    handle.addEventListener("touchcancel", finish);
    return () => {
      handle.removeEventListener("touchstart", onStart);
      handle.removeEventListener("touchmove", onMove);
      handle.removeEventListener("touchend", finish);
      handle.removeEventListener("touchcancel", finish);
      panel.style.transform = "";
      panel.style.transition = "";
    };
  }, [pathname]);

  useLayoutEffect(() => {
    const bar = document.querySelector(".pdp-dock__bar");
    if (!bar) return;
    const root = document.documentElement;
    const apply = () => {
      root.style.setProperty("--pdp-dock-h", `${bar.getBoundingClientRect().height}px`);
    };
    apply();
    const observer = new ResizeObserver(apply);
    observer.observe(bar);
    return () => {
      observer.disconnect();
      root.style.removeProperty("--pdp-dock-h");
    };
  }, [pathname]);

  const allVariants = product.variants ?? [];
  const hasSizes = allVariants.some((v) => Boolean(v.size));
  const isCw = product.brand === "Christopher Ward";
  const productAvailable = isProductInStock(product);
  // CE/VW historically omitted colorKey — without this, each size becomes its own
  // "컬러" image swatch. Collapse to one colourway when no colorKey exists.
  const hasExplicitColorKeys = allVariants.some((v) => Boolean(v.colorKey));

  const colorGroups: ColorGroup[] = useMemo(() => {
    if (!hasSizes) {
      return allVariants.map((v) => ({
        key: v.id,
        nameKo: v.nameKo,
        image: v.swatchImage || v.image,
        variants: [v],
        inStock: v.inStock,
      }));
    }
    const map = new Map<string, ColorGroup>();
    for (const v of allVariants) {
      const key =
        v.colorKey ||
        (hasExplicitColorKeys ? v.id : product.id);
      const existing = map.get(key);
      if (!existing) {
        map.set(key, {
          key,
          nameKo: v.colorNameKo || (hasExplicitColorKeys ? v.nameKo : "기본"),
          image: v.swatchImage || v.image,
          variants: [v],
          inStock: v.inStock,
        });
      } else {
        existing.variants.push(v);
        if (v.inStock) existing.inStock = true;
        if (!existing.image && (v.swatchImage || v.image)) {
          existing.image = v.swatchImage || v.image;
        }
      }
    }
    const groups = Array.from(map.values());
    // Always sort size chips small→large (letter + numeric). Catalog scrape
    // order is often wrong (e.g. Dior L/M/S/XL/XS…); AX inseam rules still apply.
    // Collapse duplicate size labels (e.g. Chanel B/C fittings) to one chip.
    for (const g of groups) {
      const bySize = new Map<string, ProductVariant>();
      for (const v of g.variants) {
        const key = v.size || v.id;
        const prev = bySize.get(key);
        if (!prev || (!prev.inStock && v.inStock)) bySize.set(key, v);
      }
      const capacityOrder = Object.keys(CAPACITY_DUTY[product.id] ?? {});
      g.variants = [...bySize.values()].sort((a, b) =>
        capacityOrder.length
          ? capacityOrder.indexOf(a.size || "") - capacityOrder.indexOf(b.size || "")
          : compareAxSizes(a.size || "", b.size || ""),
      );
    }
    if (isCw) {
      for (const g of groups) {
        g.variants = [...g.variants].sort((a, b) => {
          const na = Number.parseInt(a.size || "", 10) || 0;
          const nb = Number.parseInt(b.size || "", 10) || 0;
          return na - nb;
        });
      }
    }
    return groups;
  }, [allVariants, hasSizes, hasExplicitColorKeys, product, isCw]);

  // CW: pick case size first (official WSize), then strap swatches for that size.
  const cwCaseSizeOptions = useMemo(() => {
    if (!isCw || !hasSizes) return [] as ProductVariant[];
    const bySize = new Map<string, ProductVariant>();
    for (const v of allVariants) {
      if (!v.size) continue;
      const prev = bySize.get(v.size);
      if (!prev) {
        bySize.set(v.size, v);
        continue;
      }
      // Prefer matching the requested strap colour when building the chip set later.
      if (!prev.inStock && v.inStock) bySize.set(v.size, v);
    }
    return Array.from(bySize.values()).sort((a, b) => {
      const na = Number.parseInt(a.size || "", 10) || 0;
      const nb = Number.parseInt(b.size || "", 10) || 0;
      return na - nb;
    });
  }, [allVariants, hasSizes, isCw]);

  const preferredCwSize =
    (sizeId && cwCaseSizeOptions.some((v) => v.size === sizeId) ? sizeId : undefined) ||
    cwCaseSizeOptions.find((v) => v.inStock)?.size ||
    cwCaseSizeOptions[0]?.size;

  const colorGroupsForUi = useMemo(() => {
    if (!isCw || !hasSizes || !preferredCwSize) return colorGroups;
    return colorGroups
      .map((g) => {
        const variants = g.variants.filter((v) => v.size === preferredCwSize);
        if (variants.length === 0) return null;
        return {
          ...g,
          variants,
          image: variants[0]?.image || g.image,
          inStock: variants.some((v) => v.inStock),
        };
      })
      .filter((g): g is ColorGroup => Boolean(g));
  }, [colorGroups, hasSizes, isCw, preferredCwSize]);

  const selectedColor =
    colorGroupsForUi.find((c) => c.key === colorId) ??
    // Legacy CW links used full variant ids as ?color=
    colorGroupsForUi.find((c) =>
      c.variants.some((v) => v.id === colorId || `cw-${v.id}` === colorId),
    ) ??
    colorGroupsForUi.find((c) => c.inStock) ??
    colorGroupsForUi[0];

  const sizeOptions = isCw && hasSizes
    ? // One chip per case diameter; prefer current strap when available.
      cwCaseSizeOptions.map((chip) => {
        const match =
          (selectedColor &&
            allVariants.find(
              (v) =>
                v.size === chip.size &&
                v.colorKey === selectedColor.key &&
                v.inStock,
            )) ||
          (selectedColor &&
            allVariants.find(
              (v) => v.size === chip.size && v.colorKey === selectedColor.key,
            )) ||
          allVariants.find((v) => v.size === chip.size && v.inStock) ||
          allVariants.find((v) => v.size === chip.size) ||
          chip;
        return match;
      })
    : (selectedColor?.variants ?? []);

  const legacyVariant =
    colorId
      ? allVariants.find((v) => v.id === colorId || `cw-${v.id}` === colorId)
      : undefined;

  const selected =
    (hasSizes
      ? (legacyVariant &&
          (!sizeId || legacyVariant.size === sizeId) &&
          legacyVariant) ||
        sizeOptions.find((v) => v.size === sizeId && v.inStock) ||
        sizeOptions.find((v) => v.size === sizeId) ||
        (isCw && preferredCwSize
          ? selectedColor?.variants.find((v) => v.size === preferredCwSize && v.inStock) ||
            selectedColor?.variants.find((v) => v.size === preferredCwSize) ||
            selectedColor?.variants.find((v) => v.inStock) ||
            selectedColor?.variants[0]
          : undefined) ||
        sizeOptions.find((v) => v.inStock) ||
        sizeOptions[0]
      : allVariants.find((v) => v.id === colorId) ||
        allVariants.find((v) => v.inStock) ||
        allVariants[0]) ?? undefined;

  const selectedAvailable = selected
    ? isVariantInStock(product, selected.id)
    : productAvailable;

  const [braceletCm, setBraceletCm] = useState("no");
  const unitPrice = cartUnitPrice(product, selected, braceletCm);
  const officialEnglishName = productOfficialEnglishName(product);
  const sizeChartImages = (product.sizeChartImages ?? []).filter(Boolean);
  const sizeChartSet = new Set(sizeChartImages);
  const blogDetail = /blog\.naver\.com/i.test(product.sourceUrl ?? "");
  const blogPhotos = blogDetail
    ? (product.images ?? []).filter((src) => src && !sizeChartSet.has(src))
    : [];
  const primaryImage = resolveProductImage(product.image, selected?.image);
  const galleryImages = (() => {
    // Keep the watch packshot gallery on option change. Buckle/hardware
    // distinction lives in the option chips via `swatchImage`, not the hero.
    // Size charts stay off this strip; they render at the bottom of the page.
    const variantGallery = selected?.images?.filter(Boolean) ?? [];
    const productGallery = product.images?.filter(Boolean) ?? [];
    let list: string[];
    if (variantGallery.length > 0) list = variantGallery;
    else if (selected?.image) {
      const rest = productGallery.filter((src) => src !== selected.image);
      list = [selected.image, ...rest];
    } else if (productGallery.length > 0) list = productGallery;
    else list = [primaryImage];
    const photos = list.filter((src) => src && !sizeChartSet.has(src));
    return photos.length ? photos : list;
  })();
  const soldOut = !selectedAvailable;
  const face = productShoppingFace(product);
  const salePct = productSalePercent(product, selected);
  const displayCompareAt = selected?.compareAtPrice ?? (
    selected ? undefined : product.compareAtPrice
  );
  const onSale = Boolean(salePct && displayCompareAt);

  // One colourway → size chips only (no repeated identical swatches).
  const showColorSwatches = colorGroupsForUi.length > 1;

  const optionLabel = selected
    ? hasSizes
      ? isCw
        ? `${selected.size || ""} · ${selected.colorNameKo || selectedColor?.nameKo || ""}`.trim()
        : showColorSwatches
          ? `${selected.colorNameKo || selectedColor?.nameKo || ""} · ${selected.size || ""}`.trim()
          : `${selected.size || ""}`.trim()
      : selected.nameKo
    : "";

  const buckleOnlyOptions =
    product.brand === "NORQAIN" &&
    !hasSizes &&
    allVariants.length > 1 &&
    allVariants.every((v) => Boolean(v.swatchImage));
  const variantLabel =
    product.brand === "Christopher Ward"
      ? "스트랩"
      : buckleOnlyOptions
        ? "버클"
        : "컬러";

  const sizeAxisLabel = isCw ? "케이스 사이즈" : "사이즈";

  const braceletBlock = product.braceletResize ? (
    <BraceletResizeControls
      config={product.braceletResize}
      value={braceletCm}
      onChange={setBraceletCm}
    />
  ) : null;

  const colorBlock =
    showColorSwatches ? (
      <div className="variant-block">
        <p className="variant-block__label">
          {variantLabel} ·{" "}
          <strong>{selectedColor?.nameKo ?? selected?.nameKo}</strong>
          {selectedColor && !selectedColor.inStock ? (
            <span className="product-detail__stock"> · Sold Out</span>
          ) : null}
        </p>
        {buckleOnlyOptions ? (
          <p className="variant-block__hint">
            시계 사진은 동일합니다. 아래 칩 사진으로 버클(잠금장치) 옵션을 구분하세요.
          </p>
        ) : null}
        <ColorSwatches
          productId={product.id}
          colors={colorGroupsForUi}
          selectedKey={selectedColor?.key}
          size={hasSizes ? selected?.size : undefined}
          idPrefix="main"
        />
      </div>
    ) : null;

  const dutyKind =
    CAPACITY_DUTY[product.id]?.[selected?.size ?? ""] ??
    productDutyKind(product.descriptionKo);
  const dutyNote =
    dutyKind === "in" || dutyKind === "out" ? (
      <p className={`product-duty-note product-duty-note--${dutyKind}`}>
        {dutyKind === "in" ? DUTY_INCLUDED : DUTY_EXCLUDED}
      </p>
    ) : null;
  const buyDescription = product.descriptionKo
    ? withoutDutyLine(product.descriptionKo)
    : "";

  const sizeBlock =
    hasSizes && sizeOptions.length > 0 && (selectedColor || isCw) ? (
      <div className="variant-block">
        <p className="variant-block__label">
          {sizeAxisLabel} · <strong>{selected?.size ?? "선택"}</strong>
          {selected && !selected.inStock ? (
            <span className="product-detail__stock"> · Sold Out</span>
          ) : null}
        </p>
        <SizePicker
          productId={product.id}
          colorKey={selectedColor?.key || selected?.colorKey || ""}
          sizes={sizeOptions}
          selectedSize={selected?.size}
        />
        {product.sizeChart ? <SizeChartControl chart={product.sizeChart} /> : null}
      </div>
    ) : null;

  const optionBlocks =
    isCw && hasSizes ? (
      <>
        {sizeBlock}
        {colorBlock}
      </>
    ) : (
      <>
        {colorBlock}
        {sizeBlock}
      </>
    );

  const chPackshotZoom = needsChanelMobilePackshotZoom(product);
  const chPackshotZoomPc = needsChanelPcPackshotZoom(product);

  return (
    <div
      className={`product-page${soldOut ? " product-page--sold-out" : ""}${
        blogDetail ? " product-page--blog" : ""
      }${
        chPackshotZoom ? " product-page--ch-packshot-zoom" : ""
      }${chPackshotZoomPc ? " product-page--ch-packshot-zoom-pc" : ""}`}
    >
      <article className="product-detail">
        <ProductGallery
          images={galleryImages}
          alt={`${product.nameKo} ${optionLabel}`}
          soldOut={soldOut}
          badge={optionLabel || selected?.nameKo}
          resetKey={selected?.id ?? product.id}
          productId={product.id}
          frameModifier={
            [
              chPackshotZoom ? "product-frame--ch-packshot-zoom" : "",
              chPackshotZoomPc ? "product-frame--ch-packshot-zoom-pc" : "",
            ]
              .filter(Boolean)
              .join(" ") || undefined
          }
        />

        <div className="product-detail__info">
          <p className="product-card__brand">{face.brand}</p>
          <div className="product-detail__title-row">
            <h1>{product.nameKo}</h1>
            <ShareLinkButton
              title={`${face.brand} · ${product.nameKo}`}
              url={`/product/${product.id}`}
              compact
              className="product-detail__share"
            />
          </div>
          {officialEnglishName ? (
            <p className="product-detail__official-name">
              {officialEnglishName}
              {product.productCode ? (
                <span className="product-detail__product-code">{product.productCode}</span>
              ) : null}
            </p>
          ) : null}
          {selected ? (
            <p className="product-detail__color-name">
              {optionLabel}
              {soldOut ? (
                <span className="product-detail__stock"> · Sold Out</span>
              ) : null}
            </p>
          ) : soldOut ? (
            <p className="product-detail__color-name">
              <span className="product-detail__stock">Sold Out</span>
            </p>
          ) : null}
          <p
            className={`product-detail__price${onSale ? " product-detail__price--sale" : ""}`}
          >
            {soldOut ? (
              "Sold Out"
            ) : onSale && displayCompareAt ? (
              <>
                <span className="product-detail__price-now">
                  {formatKrw(unitPrice)}
                </span>
                <span className="product-detail__price-was">
                  {formatKrw(displayCompareAt)}
                </span>
                <span className="product-detail__price-pct">{salePct}% OFF</span>
              </>
            ) : (
              formatKrw(unitPrice)
            )}
          </p>
          {product.braceletResize && braceletCm !== "no" ? (
            <p className="product-detail__price-note">
              기본가 {formatKrw(selected?.price ?? product.price)} + 리사이즈{" "}
              {formatKrw(product.braceletResize.feeKrw)}
            </p>
          ) : null}

          {buyDescription ? (
            <div className="product-detail__desc">
              {buyDescription
                .split(/\n\n+/)
                .map((para) => para.trim())
                .filter(Boolean)
                .map((para, idx) => {
                  const lines = para
                    .split(/\n+/)
                    .map((l) => l.trim())
                    .filter(Boolean);
                  const bullets = lines.filter((l) => /^[•\-\*·]/.test(l));
                  if (bullets.length >= 2 && bullets.length === lines.length) {
                    return (
                      <ul key={`desc-bullets-${idx}`} className="product-detail__desc-list">
                        {bullets.map((line) => (
                          <li key={line}>{line.replace(/^[•\-\*·]\s*/, "")}</li>
                        ))}
                      </ul>
                    );
                  }
                  return (
                    <p key={`desc-${idx}`} style={{ whiteSpace: "pre-line" }}>
                      {para}
                    </p>
                  );
                })}
            </div>
          ) : null}

          {dutyNote}
          {optionBlocks}

          {!soldOut ? braceletBlock : null}

          {soldOut ? (
            <div className="product-detail__sold-panel" role="status">
              <p className="product-detail__sold-mark">Sold Out</p>
              <p className="product-detail__sold-copy">
                현재 선택하신 옵션은 품절입니다. 다른 컬러·사이즈를 확인해
                주시거나, 재입고 시 다시 안내드릴 예정입니다.
              </p>
            </div>
          ) : (
            <div className="product-detail__actions">
              <NaverPayOrderButton
                page="product"
                enabled={!soldOut}
                className="npay-order-button npay-order-button--pdp"
                items={[
                  {
                    productId: product.id,
                    variantId: selected?.id,
                    braceletCm:
                      product.braceletResize && braceletCm !== "no"
                        ? braceletCm
                        : undefined,
                    qty: 1,
                  },
                ]}
              />
            </div>
          )}
          <ReviewRewardNote compact />
        </div>
      </article>

      {/* Blog imports: the buy box stays the summary. The detail body below
          repeats the description and every product photo, in blog order. */}
      {blogPhotos.length ? (
        <section className="product-blog-detail" aria-label="상품 상세">
          {product.descriptionKo ? (
            <div className="product-detail__desc product-blog-detail__copy">
              {product.descriptionKo
                .split(/\n\n+/)
                .map((para) => para.trim())
                .filter(Boolean)
                .map((para, idx) => (
                  <p key={`blog-desc-${idx}`} style={{ whiteSpace: "pre-line" }}>
                    {para}
                  </p>
                ))}
            </div>
          ) : null}
          {blogPhotos.map((src) => (
            <img
              key={src}
              className="product-blog-detail__img"
              src={mediaUrl(src)}
              alt={product.nameKo}
              loading="lazy"
            />
          ))}
        </section>
      ) : null}

      {product.storySections?.length ? (
        <ProductStorySections sections={product.storySections} />
      ) : null}

      <ProductReviews productId={product.id} />

      <ProductTechSpecs specs={product.techSpecs} features={product.featuresKo} />

      {sizeChartImages.length ? (
        <section className="product-size-sheet" aria-label="사이즈 표">
          <h2 className="product-size-sheet__title">사이즈 표</h2>
          {sizeChartImages.map((src) => (
            <img
              key={src}
              className="product-size-sheet__img"
              src={mediaUrl(src)}
              alt="사이즈 표"
            />
          ))}
        </section>
      ) : null}

      <ProductPurchaseNotice />

      <ProductEngagement
        productId={product.id}
        productName={product.nameKo}
        initialItems={initialInquiries}
      />

      <div className="pdp-dock" aria-label="구매 옵션">
        <input
          type="checkbox"
          id="pdp-dock-options"
          className="pdp-dock__toggle"
          aria-hidden="true"
          tabIndex={-1}
        />

        <div className="pdp-dock__panel" ref={dockPanelRef}>
          <div className="pdp-dock__panel-inner">
            <label
              ref={dockCollapseRef}
              htmlFor="pdp-dock-options"
              className="pdp-dock__collapse"
              aria-label="옵션 접기"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path
                  d="M5 9.5 12 16.5 19 9.5"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.35"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </label>
            <p className="pdp-dock__panel-title">
              옵션 선택
              {selected ? (
                <>
                  {" "}
                  · <strong>{optionLabel}</strong>
                </>
              ) : null}
            </p>
            {isCw && hasSizes && sizeOptions.length > 0 ? (
              <SizePicker
                productId={product.id}
                colorKey={selectedColor?.key || selected?.colorKey || ""}
                sizes={sizeOptions}
                selectedSize={selected?.size}
              />
            ) : null}
            {showColorSwatches ? (
              <ColorSwatches
                productId={product.id}
                colors={colorGroupsForUi}
                selectedKey={selectedColor?.key}
                size={hasSizes ? selected?.size : undefined}
                idPrefix="dock"
              />
            ) : colorGroupsForUi.length === 0 &&
              !hasSizes &&
              !product.braceletResize ? (
              <p className="pdp-dock__empty">선택 가능한 옵션이 없습니다.</p>
            ) : null}
            {!isCw && hasSizes && sizeOptions.length > 0 && selectedColor ? (
              <>
                <SizePicker
                  productId={product.id}
                  colorKey={selectedColor.key}
                  sizes={sizeOptions}
                  selectedSize={selected?.size}
                />
                {product.sizeChart ? (
                  <SizeChartControl chart={product.sizeChart} />
                ) : null}
              </>
            ) : null}
            {isCw && hasSizes && product.sizeChart ? (
              <SizeChartControl chart={product.sizeChart} />
            ) : null}
            {!soldOut && product.braceletResize ? (
              <BraceletResizeControls
                config={product.braceletResize}
                value={braceletCm}
                onChange={setBraceletCm}
                idPrefix="dock-bracelet"
              />
            ) : null}
            <label htmlFor="pdp-dock-options" className="pdp-dock__close">
              닫기
            </label>
          </div>
        </div>

        <div className="pdp-dock__bar">
          {allVariants.length > 0 || product.braceletResize ? (
            <label htmlFor="pdp-dock-options" className="pdp-dock__opt">
              옵션 선택
            </label>
          ) : (
            <span className="pdp-dock__opt pdp-dock__opt--disabled">옵션 없음</span>
          )}
          <div className="pdp-dock__summary">
            <p className="pdp-dock__name">{product.nameKo}</p>
            {officialEnglishName ? (
              <p className="pdp-dock__official-name">{officialEnglishName}</p>
            ) : null}
            <p className="pdp-dock__meta">
              {selected ? <span>{optionLabel}</span> : null}
              {product.braceletResize && braceletCm !== "no" ? (
                <span>{braceletCm}cm</span>
              ) : null}
              <strong>{soldOut ? "Sold Out" : formatKrw(unitPrice)}</strong>
            </p>
          </div>
          <div className="pdp-dock__actions">
            {soldOut ? (
              <button
                type="button"
                className="btn btn-solid pdp-dock__buy pdp-dock__buy--sold"
                disabled
                aria-disabled="true"
              >
                Sold Out
              </button>
            ) : (
              <NaverPayOrderButton
                page="dock"
                enabled={!soldOut}
                className="npay-order-button npay-order-button--dock"
                items={[
                  {
                    productId: product.id,
                    variantId: selected?.id,
                    braceletCm:
                      product.braceletResize && braceletCm !== "no"
                        ? braceletCm
                        : undefined,
                    qty: 1,
                  },
                ]}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
