import {
  isValidCustomsCode,
  normalizeCustomsCode,
} from "@/lib/checkout-profile";

/**
 * Naver Pay center locks "주문서에 노출함" for this domestic merchant.
 * Until they unlock it, these products collect the code on the product page
 * and send it as an order-type INPUT option.
 */
export const NAVERPAY_CUSTOMS_SAMPLE_PRODUCT_IDS = ["axo-x000010023"] as const;

/** Option name shared by product-info XML and order XML. Max 20 chars. */
export const NAVERPAY_CUSTOMS_OPTION_NAME = "개인통관고유부호";

export function productRequiresNaverCustoms(productId: string): boolean {
  return (NAVERPAY_CUSTOMS_SAMPLE_PRODUCT_IDS as readonly string[]).includes(
    productId,
  );
}

export function customsCodeForNaver(raw: string | undefined): string {
  return normalizeCustomsCode(raw || "");
}

export function isNaverCustomsCode(raw: string | undefined): boolean {
  return isValidCustomsCode(customsCodeForNaver(raw));
}
