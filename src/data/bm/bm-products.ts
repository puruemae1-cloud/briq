import type { Product } from "@/data/product-types";
import { readCatalogJson } from "@/data/catalog-json";

/** Bremont watches — JSON catalogue, loaded from catalog-dist at runtime. */
export const bmProducts: Product[] = readCatalogJson("bm/bm-catalog.json");
