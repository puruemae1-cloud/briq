/** Popular desktop search chips — brands and categories shoppers already use. */
export const SUGGESTED_SEARCH_TERMS = [
  "버버리",
  "구찌",
  "샤넬",
  "디올",
  "프라다",
  "보테가 베네타",
  "시계",
  "가방",
  "슈즈",
  "아크테릭스",
] as const;

export const SEARCH_SUGGEST_LIMIT = 6;
export const SEARCH_QUERY_MAX = 80;

export type SearchSuggestProduct = {
  id: string;
  name: string;
  nameKo: string;
  brand: string;
  priceLabel: string;
  imageUrl: string;
  href: string;
};

export type SearchSuggestResponse = {
  q: string;
  suggestions: string[];
  products: SearchSuggestProduct[];
  total: number;
};
