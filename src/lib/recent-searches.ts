export const RECENT_SEARCHES_KEY = "briq-recent-searches";
export const RECENT_SEARCHES_MAX = 8;

function normalizeTerm(value: string) {
  return value.replace(/\s+/g, " ").trim();
}

export function readRecentSearches(): string[] {
  try {
    const raw = localStorage.getItem(RECENT_SEARCHES_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    const seen = new Set<string>();
    const out: string[] = [];
    for (const item of parsed) {
      if (typeof item !== "string") continue;
      const term = normalizeTerm(item);
      if (!term) continue;
      const key = term.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(term);
      if (out.length >= RECENT_SEARCHES_MAX) break;
    }
    return out;
  } catch {
    return [];
  }
}

function writeRecentSearches(terms: string[]) {
  try {
    localStorage.setItem(
      RECENT_SEARCHES_KEY,
      JSON.stringify(terms.slice(0, RECENT_SEARCHES_MAX)),
    );
  } catch {
    /* private mode */
  }
}

export function rememberRecentSearch(value: string): string[] {
  const term = normalizeTerm(value);
  if (!term) return readRecentSearches();
  const next = [
    term,
    ...readRecentSearches().filter(
      (item) => item.toLowerCase() !== term.toLowerCase(),
    ),
  ].slice(0, RECENT_SEARCHES_MAX);
  writeRecentSearches(next);
  return next;
}

export function removeRecentSearch(value: string): string[] {
  const term = normalizeTerm(value).toLowerCase();
  const next = readRecentSearches().filter(
    (item) => item.toLowerCase() !== term,
  );
  writeRecentSearches(next);
  return next;
}

export function clearRecentSearches(): string[] {
  writeRecentSearches([]);
  return [];
}
