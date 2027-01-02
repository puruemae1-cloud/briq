/**
 * Flannels mall products.
 * Identified by source + Flannels flags, not a fixed id list, so later
 * Flannels updates stay off the signature clothing rail automatically.
 */
export function isFlannelsProduct(product: {
  id?: string;
  brand?: string;
  subcategory?: string;
  sourceUrl?: string;
  tags?: string[];
}): boolean {
  const source = product.sourceUrl ?? "";
  const mall = /flannels\.com/i.test(source);
  const sub = (product.subcategory ?? "").toLowerCase();
  const flag =
    sub === "flannels" ||
    sub.startsWith("fl-") ||
    (product.tags ?? []).some((tag) => /^(flannels|fl-)/i.test(tag)) ||
    /flannels/i.test(product.brand ?? "");
  const flId = (product.id ?? "").toLowerCase().startsWith("fl-");
  return mall && (flag || flId);
}
