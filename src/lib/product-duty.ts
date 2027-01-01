import type { Product } from "@/data/product-types";

export const DUTY_INCLUDED = "관부가세가 포함된 제품입니다.";
export const DUTY_EXCLUDED = "관부가세가 미포함된 제품입니다.";

/** Naver-blog products keep the duty line from the blog post. */
export function isBlogProduct(product: { sourceUrl?: string }): boolean {
  return /blog\.naver\.com/i.test(product.sourceUrl ?? "");
}

export function productDutyKind(description?: string): "in" | "out" | null {
  if (!description) return null;
  if (description.includes(DUTY_EXCLUDED)) return "out";
  if (description.includes(DUTY_INCLUDED)) return "in";
  return null;
}

export function withoutDutyLine(description: string): string {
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

export function withDutyIncludedDescription(description?: string): string {
  const body = withoutDutyLine(description ?? "");
  return body ? `${body}\n${DUTY_INCLUDED}` : DUTY_INCLUDED;
}

function needsDutyIncluded(description?: string): boolean {
  if (!description) return true;
  if (description.includes(DUTY_EXCLUDED)) return true;
  return !description.includes(DUTY_INCLUDED);
}

/** Herno sale listings keep the store duty split (£300). */
export function keepsCatalogDuty(product: { id?: string }): boolean {
  return (product.id ?? "").toLowerCase().startsWith("hr-");
}

/** Stamp 포함 on every non-blog product. Blog products stay unchanged. */
export function applyDutyIncluded(products: Product[]): Product[] {
  for (const product of products) {
    if (
      isBlogProduct(product) ||
      keepsCatalogDuty(product) ||
      !needsDutyIncluded(product.descriptionKo)
    ) {
      continue;
    }
    product.descriptionKo = withDutyIncludedDescription(product.descriptionKo);
  }
  return products;
}
