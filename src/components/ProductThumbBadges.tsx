"use client";

import { useEffect, useState } from "react";

type BadgePayload = {
  ready: boolean;
  bestsellers: string[];
  reviews: Record<string, number>;
};

const EMPTY: BadgePayload = { ready: false, bestsellers: [], reviews: {} };
const REFRESH_MS = 5 * 60 * 1000;

let cache: BadgePayload = EMPTY;
let cacheAt = 0;
let inflight: Promise<BadgePayload> | null = null;
const listeners = new Set<(payload: BadgePayload) => void>();

function emit(payload: BadgePayload) {
  cache = payload;
  cacheAt = Date.now();
  for (const listener of listeners) listener(payload);
}

async function loadBadges(force = false): Promise<BadgePayload> {
  if (!force && cacheAt && Date.now() - cacheAt < REFRESH_MS) return cache;
  if (!inflight) {
    inflight = fetch("/api/product-badges", { cache: "no-store" })
      .then(async (res) => {
        if (!res.ok) return cacheAt ? cache : EMPTY;
        const data = (await res.json()) as Partial<BadgePayload>;
        const next: BadgePayload = {
          ready: Boolean(data.ready),
          bestsellers: Array.isArray(data.bestsellers) ? data.bestsellers : [],
          reviews:
            data.reviews && typeof data.reviews === "object" ? data.reviews : {},
        };
        emit(next);
        return next;
      })
      .catch(() => (cacheAt ? cache : EMPTY))
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

function useProductBadges(): BadgePayload {
  const [payload, setPayload] = useState<BadgePayload>(cacheAt ? cache : EMPTY);

  useEffect(() => {
    listeners.add(setPayload);
    void loadBadges().then(setPayload);

    const refresh = () => {
      void loadBadges(true).then(setPayload);
    };
    const poll = window.setInterval(() => {
      if (!cache.ready) refresh();
    }, 4000);
    const timer = window.setInterval(refresh, REFRESH_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      listeners.delete(setPayload);
      window.clearInterval(poll);
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);

  return payload;
}

export function ProductThumbBadges({ productId }: { productId: string }) {
  const { bestsellers, reviews } = useProductBadges();
  const bestseller = bestsellers.includes(productId);
  const reviewCount = reviews[productId] ?? 0;
  if (!bestseller && reviewCount < 1) return null;

  return (
    <div className="product-card__social-badges">
      {bestseller ? (
        <span className="product-card__badge product-card__badge--bestseller">
          베스트
        </span>
      ) : null}
      {reviewCount > 0 ? (
        <span className="product-card__badge product-card__badge--review">
          리뷰 {reviewCount}
        </span>
      ) : null}
    </div>
  );
}
