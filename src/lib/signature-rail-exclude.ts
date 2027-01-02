import { isBicesterBlogProduct } from "@/lib/bicester-blog";
import { isFlannelsProduct } from "@/lib/flannels-product";
import { isSsenseProduct } from "@/lib/ssense-product";

/**
 * Homepage 시그니처 의류 컬렉션 must not repeat products that already have
 * their own Bicester, Flannels, or SSENSE banner and row.
 */
export function isExcludedFromSignatureRail(product: {
  id?: string;
  brand?: string;
  subcategory?: string;
  sourceUrl?: string;
  tags?: string[];
}): boolean {
  return (
    isBicesterBlogProduct(product) ||
    isFlannelsProduct(product) ||
    isSsenseProduct(product)
  );
}
