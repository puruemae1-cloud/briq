/**
 * SSENSE mall products.
 * Identified by source + SSENSE flags, not a fixed id list, so later
 * SSENSE updates stay off the signature clothing rail automatically.
 */
export function isSsenseProduct(product: {
  id?: string;
  brand?: string;
  subcategory?: string;
  sourceUrl?: string;
  tags?: string[];
}): boolean {
  const source = product.sourceUrl ?? "";
  const mall = /ssense\.com/i.test(source);
  const sub = (product.subcategory ?? "").toLowerCase();
  const flag =
    sub === "ssense" ||
    sub.startsWith("ss-") ||
    (product.tags ?? []).some((tag) => /^(ssense|ss-)/i.test(tag)) ||
    /ssense/i.test(product.brand ?? "");
  const ssId = (product.id ?? "").toLowerCase().startsWith("ss-");
  return mall && (flag || ssId);
}
