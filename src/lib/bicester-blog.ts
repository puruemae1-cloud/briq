/**
 * Bicester Village blog products (Naver blog europenewlove).
 * Identified by source + outlet flags, not a fixed id list, so later blog
 * updates stay off the signature clothing rail automatically.
 */
export function isBicesterBlogProduct(product: {
  id?: string;
  subcategory?: string;
  sourceUrl?: string;
  tags?: string[];
}): boolean {
  const source = product.sourceUrl ?? "";
  const blog = /blog\.naver\.com\/europenewlove/i.test(source);
  const sub = (product.subcategory ?? "").toLowerCase();
  const outlet =
    sub === "bicester" ||
    sub.startsWith("bicester-") ||
    (product.tags ?? []).some((tag) => /bicester|비스터/i.test(tag));
  const blogId = (product.id ?? "").toLowerCase().startsWith("bo-");
  return blog && (outlet || blogId);
}
