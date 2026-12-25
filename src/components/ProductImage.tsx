"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { imageAlt } from "@/lib/image-alt";
import {
  CDN_LOAD_TIMEOUT_MS,
  useCdnTimeoutArmed,
} from "@/lib/cdn-load-timeout";
import {
  mediaUrl,
  mediaUrlFallback,
  type ProductImageTone,
} from "@/lib/product-image";

const toneClass: Record<ProductImageTone, string> = {
  card: "product-frame product-frame--card",
  detail: "product-frame product-frame--detail",
  cart: "product-frame product-frame--cart",
  swatch: "product-frame product-frame--swatch",
};

type ProductImageProps = {
  src: string;
  alt: string;
  /** Optional secondary image revealed on PC pointer hover (model / wrist). */
  hoverSrc?: string;
  /** Visual size / aspect context — keeps every surface on the same frame rules */
  tone?: ProductImageTone;
  className?: string;
  imgClassName?: string;
  loading?: "lazy" | "eager";
  children?: ReactNode;
};

function CdnImg({
  resolved,
  alt,
  className,
  loading,
  ariaHidden,
}: {
  resolved: string;
  alt: string;
  className: string;
  loading: "lazy" | "eager";
  ariaHidden?: boolean;
}) {
  const imgRef = useRef<HTMLImageElement | null>(null);
  const [imgEl, setImgEl] = useState<HTMLImageElement | null>(null);
  const [src, setSrc] = useState(resolved);
  const [status, setStatus] = useState<"loading" | "ready" | "failed">(
    "loading",
  );
  const timeoutArmed = useCdnTimeoutArmed(loading, imgEl, `${loading}:${src}`);
  useEffect(() => {
    setSrc(resolved);
    setStatus("loading");
  }, [resolved]);
  useLayoutEffect(() => {
    setImgEl(imgRef.current);
  }, [status, src, loading]);

  useEffect(() => {
    if (!timeoutArmed || status !== "loading" || !src) return;
    const t = window.setTimeout(() => {
      const altUrl = mediaUrlFallback(resolved);
      if (altUrl && altUrl !== src) {
        setSrc(altUrl);
        setStatus("loading");
        return;
      }
      // No alternate host — stop hiding behind opacity:0 forever.
      setStatus("failed");
    }, CDN_LOAD_TIMEOUT_MS);
    return () => window.clearTimeout(t);
  }, [timeoutArmed, status, src, resolved]);

  if (!resolved) return null;

  const markReady = (el: HTMLImageElement | null) => {
    imgRef.current = el;
    // Cached images often skip onLoad after hydration — check complete.
    if (!el) return;
    if (el.complete && el.naturalWidth > 0) {
      setStatus("ready");
      return;
    }
    // Blockers sometimes return a 0×0 "success" — treat as hard fail.
    if (el.complete && el.naturalWidth === 0) {
      const altUrl = mediaUrlFallback(resolved);
      if (altUrl && altUrl !== src) {
        setSrc(altUrl);
        setStatus("loading");
        return;
      }
      setStatus("failed");
    }
  };

  return (
    <>
      {status !== "ready" ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          className={`product-frame__placeholder ${className}`}
          src="/briq-mark.svg"
          alt="Briq"
          aria-hidden
          decoding="async"
        />
      ) : null}
      {status !== "failed" ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          ref={markReady}
          className={`${className}${status === "loading" ? " is-loading" : ""}`}
          src={src}
          alt={alt}
          aria-hidden={ariaHidden}
          loading={loading}
          decoding="async"
          referrerPolicy="no-referrer"
          onLoad={(e) => {
            const el = e.currentTarget;
            if (el.naturalWidth > 0) {
              setStatus("ready");
              return;
            }
            const altUrl = mediaUrlFallback(resolved);
            if (altUrl && altUrl !== src) {
              setSrc(altUrl);
              setStatus("loading");
              return;
            }
            setStatus("failed");
          }}
          onError={() => {
            const altUrl = mediaUrlFallback(resolved);
            if (altUrl && altUrl !== src) {
              setSrc(altUrl);
              setStatus("loading");
              return;
            }
            setStatus("failed");
          }}
        />
      ) : null}
    </>
  );
}

/**
 * Shared product photo frame. Always uses contain + fixed aspect so
 * newly uploaded catalog images stay aligned across the site.
 * When `hoverSrc` is set, fine-pointer hover crossfades to the lifestyle cut.
 */
export function ProductImage({
  src,
  alt,
  hoverSrc,
  tone = "card",
  className = "",
  imgClassName = "",
  loading = "lazy",
  children,
}: ProductImageProps) {
  const primary = mediaUrl(src);
  const hover = hoverSrc ? mediaUrl(hoverSrc) : undefined;
  const hasHover = Boolean(hover && hover !== primary);
  const resolvedAlt = imageAlt(alt);
  const frameClass = [
    toneClass[tone],
    hasHover ? "product-frame--has-hover" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");
  const imageClass = ["product-frame__img", imgClassName]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={frameClass}>
      <CdnImg
        resolved={primary}
        alt={resolvedAlt}
        className={`${imageClass} product-frame__img--primary`}
        loading={loading}
      />
      {hasHover ? (
        <CdnImg
          resolved={hover!}
          alt={resolvedAlt}
          className={`${imageClass} product-frame__img--hover`}
          loading="lazy"
          ariaHidden
        />
      ) : null}
      {children}
    </div>
  );
}
