"use client";

import { useEffect, useId, useRef, useState } from "react";
import {
  getNaverPayButtonKey,
  getNaverPaySiteOrigin,
  getNaverPayUrls,
  isNaverPayOrderEnabled,
  isNaverPayTesterOnly,
  NAVERPAY_TEST_COOKIE,
  NAVERPAY_TEST_PARAM,
} from "@/lib/naverpay/config";
import {
  customsCodeForNaver,
  isNaverCustomsCode,
  productRequiresNaverCustoms,
} from "@/lib/naverpay/customs";

/** False until mounted so SSR never renders the button for the public. */
function useNaverPayTesterAccess(): boolean {
  const [allowed, setAllowed] = useState(false);
  useEffect(() => {
    if (!isNaverPayTesterOnly()) {
      setAllowed(true);
      return;
    }
    const flag = new URLSearchParams(window.location.search).get(NAVERPAY_TEST_PARAM);
    if (flag === "1") {
      document.cookie = `${NAVERPAY_TEST_COOKIE}=1; path=/; max-age=${60 * 60 * 24 * 30}; samesite=lax; secure`;
    } else if (flag === "0") {
      document.cookie = `${NAVERPAY_TEST_COOKIE}=; path=/; max-age=0`;
    }
    setAllowed(document.cookie.split("; ").includes(`${NAVERPAY_TEST_COOKIE}=1`));
  }, []);
  return allowed;
}

type OrderItem = {
  productId: string;
  variantId?: string;
  braceletCm?: string;
  qty: number;
};

type Props = {
  /** product = PDP dock/inline, cart = cart page, dock = sticky bar (unique container). */
  page: "product" | "cart" | "dock";
  items: OrderItem[];
  /** When false (OOS), button is not rendered. */
  enabled?: boolean;
  /** Prefer current page as backUrl. */
  backUrl?: string;
  className?: string;
  /** Shared across the inline and dock buttons on a product page. */
  customsCode?: string;
  onCustomsCodeChange?: (value: string) => void;
};

type NpayBuyResult = { key: string; merchantNo: string };
type NpayWishlistResult = { merchantId: string; payProductId: string };

type NpaySdk = {
  order: {
    create: (opts: Record<string, unknown>) => void | Promise<unknown>;
  };
};

declare global {
  interface Window {
    Npay?: NpaySdk;
    wcs?: {
      inflow: (domain?: string) => void;
      checkoutWhitelist?: string[];
    };
    wcs_add?: Record<string, string>;
    wcs_do?: () => void;
  }
}

function loadButtonScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(
      `script[data-briq-npay-button="1"]`,
    );
    if (existing && window.Npay) {
      resolve();
      return;
    }
    if (existing) {
      existing.addEventListener("load", () => resolve(), { once: true });
      existing.addEventListener(
        "error",
        () => reject(new Error("Npay button SDK failed to load")),
        { once: true },
      );
      return;
    }
    const script = document.createElement("script");
    script.src = src;
    script.async = true;
    script.dataset.briqNpayButton = "1";
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Npay button SDK failed to load"));
    document.body.appendChild(script);
  });
}

function waitForLayout(el: HTMLElement, minWidth = 120, timeoutMs = 5000) {
  return new Promise<void>((resolve) => {
    const start = Date.now();
    const tick = () => {
      const w = el.getBoundingClientRect().width || el.clientWidth;
      if (w >= minWidth) {
        resolve();
        return;
      }
      if (Date.now() - start > timeoutMs) {
        resolve();
        return;
      }
      requestAnimationFrame(tick);
    };
    tick();
  });
}

/**
 * 주문형 V2.1 template button from the Naver Pay partner center.
 * Buy, wishlist, TalkTalk, and the benefit line are all shown.
 * onBuyClick → POST /api/naverpay/order → { key, merchantNo }.
 * onWishlistClick → POST /api/naverpay/wishlist → { merchantId, payProductId }.
 * TalkTalk opens the channel linked on the pay merchant account.
 */
export function NaverPayOrderButton({
  page,
  items,
  enabled = true,
  backUrl,
  className,
  customsCode,
  onCustomsCodeChange,
}: Props) {
  const reactId = useId().replace(/:/g, "");
  const containerId = `npay-btn-${page}-${reactId}`;
  const itemsRef = useRef(items);
  itemsRef.current = items;
  const itemsKey = JSON.stringify(items);
  const testerAccess = useNaverPayTesterAccess();
  const backUrlRef = useRef(backUrl);
  backUrlRef.current = backUrl;
  const needsCustoms = items.some((item) =>
    productRequiresNaverCustoms(item.productId),
  );
  const controlled = customsCode !== undefined;
  const [internalCustoms, setInternalCustoms] = useState("");
  const customsValue = controlled ? customsCode || "" : internalCustoms;
  const customsRef = useRef(customsValue);
  customsRef.current = customsValue;
  const customsInputRef = useRef<HTMLInputElement>(null);

  function setCustomsValue(next: string) {
    const cleaned = next.replace(/\s+/g, "").toUpperCase().slice(0, 13);
    onCustomsCodeChange?.(cleaned);
    if (!controlled) setInternalCustoms(cleaned);
  }

  const show =
    testerAccess &&
    isNaverPayOrderEnabled() &&
    enabled &&
    items.length > 0 &&
    Boolean(getNaverPayButtonKey());

  useEffect(() => {
    if (!show) return;
    let cancelled = false;
    const mountEl = document.getElementById(containerId);
    if (mountEl) mountEl.innerHTML = "";

    async function mount() {
      const buttonKey = getNaverPayButtonKey();
      const { buttonScript } = getNaverPayUrls();
      try {
        await loadButtonScript(buttonScript);
      } catch {
        return;
      }
      if (cancelled || !window.Npay) return;

      const root = document.getElementById(containerId);
      if (!root || cancelled) return;

      // SDK sizes from container width. Give it room so the buy image is not clipped.
      root.style.minWidth = "200px";
      root.style.width = "100%";
      root.style.height = "auto";
      root.style.display = "block";
      root.style.overflow = "visible";
      await waitForLayout(root, 200);
      if (cancelled) return;

      try {
        if (window.wcs) {
          window.wcs.checkoutWhitelist = ["briq.kr", "www.briq.kr"];
          window.wcs.inflow("briq.kr");
        }
      } catch {
        /* ignore */
      }

      const origin = getNaverPaySiteOrigin();

      await Promise.resolve(
        window.Npay.order.create({
          buttonKey,
          containerId,
          orderRegistrationVersion: "2.1",
          type: "template",
          colorTheme: "green",
          enable: true,
          components: {
            talkTalk: true,
            wishlist: true,
            benefitMessage: true,
            benefitCoachMark: true,
          },
          onBuyClick: async (): Promise<NpayBuyResult | null> => {
            const resolvedBack =
              backUrlRef.current ||
              (typeof window !== "undefined"
                ? window.location.href
                : `${origin}/cart`);
            const orderNeedsCustoms = itemsRef.current.some((item) =>
              productRequiresNaverCustoms(item.productId),
            );
            const customs = orderNeedsCustoms
              ? customsCodeForNaver(customsRef.current)
              : undefined;
            if (orderNeedsCustoms && !isNaverCustomsCode(customs)) {
              customsInputRef.current?.focus();
              alert(
                "개인통관고유부호는 P로 시작하는 13자리(예: P123456789012)로 입력해 주세요.",
              );
              return null;
            }
            try {
              const res = await fetch("/api/naverpay/order", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  items: itemsRef.current,
                  backUrl: resolvedBack,
                  customsCode: customs,
                }),
              });
              const data = (await res.json()) as {
                ok?: boolean;
                key?: string;
                merchantNo?: string;
                message?: string;
              };
              if (!res.ok || !data.ok || !data.key || !data.merchantNo) {
                alert(data.message || "네이버페이 주문 등록에 실패했습니다.");
                return null;
              }
              return { key: data.key, merchantNo: data.merchantNo };
            } catch {
              alert("네이버페이 주문 등록 중 오류가 발생했습니다.");
              return null;
            }
          },
          onWishlistClick: async (): Promise<NpayWishlistResult | null> => {
            const item = itemsRef.current[0];
            if (!item) {
              alert("찜할 상품이 없습니다.");
              return null;
            }
            if (itemsRef.current.length > 1) {
              alert("상품 페이지에서 하나씩 찜할 수 있습니다.");
              return null;
            }
            try {
              const res = await fetch("/api/naverpay/wishlist", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  productId: item.productId,
                  variantId: item.variantId,
                  braceletCm: item.braceletCm,
                }),
              });
              const data = (await res.json()) as {
                ok?: boolean;
                merchantId?: string;
                payProductId?: string;
                message?: string;
              };
              if (!res.ok || !data.ok || !data.merchantId || !data.payProductId) {
                alert(data.message || "네이버 찜 등록에 실패했습니다.");
                return null;
              }
              return {
                merchantId: data.merchantId,
                payProductId: data.payProductId,
              };
            } catch {
              alert("네이버 찜 등록 중 오류가 발생했습니다.");
              return null;
            }
          },
        }),
      );
    }

    void mount();
    return () => {
      cancelled = true;
    };
  }, [show, containerId, itemsKey, page]);

  if (!show) return null;

  return (
    <div className={className ?? "npay-order-button"}>
      {needsCustoms ? (
        <label className="npay-customs">
          <span className="npay-customs__label">개인통관고유부호</span>
          <input
            ref={customsInputRef}
            value={customsValue}
            onChange={(event) => setCustomsValue(event.target.value)}
            inputMode="text"
            autoCapitalize="characters"
            autoComplete="off"
            spellCheck={false}
            maxLength={13}
            placeholder="P123456789012"
            aria-label="개인통관고유부호"
          />
        </label>
      ) : null}
      <div
        id={containerId}
        className="npay-order-button__mount"
        aria-label="네이버페이 구매"
      />
    </div>
  );
}
