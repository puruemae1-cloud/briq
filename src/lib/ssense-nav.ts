import {
  expandSubcategoryFilter,
  type NavChild,
} from "@/data/categories";

/** Hide SSENSE chips that currently have no catalogue rows. */
export function filterStockedSsenseNav(
  nodes: NavChild[],
  stocked: Set<string>,
): NavChild[] {
  const out: NavChild[] = [];
  for (const node of nodes) {
    const isSsense =
      node.id === "ssense" || node.id.startsWith("ss-");
    if (!isSsense) {
      out.push(node);
      continue;
    }
    const expanded = expandSubcategoryFilter(node.id) ?? [node.id];
    const hasStock = expanded.some((id) => stocked.has(id));
    if (!hasStock) continue;
    const children = node.children
      ? filterStockedSsenseNav(node.children, stocked)
      : undefined;
    out.push(children ? { ...node, children } : node);
  }
  return out;
}

export function ssenseStockedIds(
  products: { subcategory?: string; ssCollections?: string[] }[],
): Set<string> {
  const ids = new Set<string>();
  for (const product of products) {
    if (product.subcategory) ids.add(product.subcategory);
    for (const col of product.ssCollections ?? []) ids.add(col);
  }
  return ids;
}
