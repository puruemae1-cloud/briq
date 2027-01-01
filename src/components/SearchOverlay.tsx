"use client";

import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import { ProductImage } from "@/components/ProductImage";
import { buildShopSearchHref } from "@/lib/product-search";
import {
  clearRecentSearches,
  readRecentSearches,
  rememberRecentSearch,
  removeRecentSearch,
} from "@/lib/recent-searches";
import {
  SEARCH_QUERY_MAX,
  SUGGESTED_SEARCH_TERMS,
  type SearchSuggestProduct,
  type SearchSuggestResponse,
} from "@/lib/search-suggest";

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])';

type OverlayItem =
  | { kind: "recent"; term: string }
  | { kind: "suggest"; term: string }
  | { kind: "product"; product: SearchSuggestProduct }
  | { kind: "all"; term: string };

export function SearchOverlay({
  open,
  initialQuery,
  onClose,
}: {
  open: boolean;
  initialQuery: string;
  onClose: () => void;
}) {
  const router = useRouter();
  const titleId = useId();
  const inputId = useId();
  const listId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [mounted, setMounted] = useState(false);
  const [query, setQuery] = useState(initialQuery);
  const [recent, setRecent] = useState<string[]>([]);
  const [products, setProducts] = useState<SearchSuggestProduct[]>([]);
  const [matchedTerms, setMatchedTerms] = useState<string[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!open) return;
    setQuery(initialQuery);
    setRecent(readRecentSearches());
    setProducts([]);
    setMatchedTerms([]);
    setTotal(0);
    setActiveIndex(-1);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const frame = window.requestAnimationFrame(() => {
      inputRef.current?.focus();
      inputRef.current?.select();
    });
    return () => {
      window.cancelAnimationFrame(frame);
      document.body.style.overflow = previousOverflow;
    };
  }, [open, initialQuery]);

  const trimmed = query.replace(/\s+/g, " ").trim();

  useEffect(() => {
    if (!open) return;
    if (!trimmed) {
      setProducts([]);
      setMatchedTerms([]);
      setTotal(0);
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await fetch(
          `/api/search/suggest?q=${encodeURIComponent(trimmed)}`,
          { signal: controller.signal },
        );
        if (!res.ok) throw new Error("suggest failed");
        const data = (await res.json()) as SearchSuggestResponse;
        setProducts(data.products ?? []);
        setMatchedTerms(data.suggestions ?? []);
        setTotal(data.total ?? 0);
      } catch (err) {
        if ((err as { name?: string }).name === "AbortError") return;
        setProducts([]);
        setMatchedTerms([]);
        setTotal(0);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 220);

    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [open, trimmed]);

  const items: OverlayItem[] = useMemo(() => {
    if (!trimmed) {
      return [
        ...recent.map((term) => ({ kind: "recent" as const, term })),
        ...SUGGESTED_SEARCH_TERMS.map((term) => ({
          kind: "suggest" as const,
          term,
        })),
      ];
    }
    return [
      ...matchedTerms.map((term) => ({ kind: "suggest" as const, term })),
      ...products.map((product) => ({ kind: "product" as const, product })),
      { kind: "all" as const, term: trimmed },
    ];
  }, [trimmed, recent, matchedTerms, products]);

  const goSearch = useCallback(
    (term: string) => {
      const q = term.replace(/\s+/g, " ").trim();
      if (!q) {
        inputRef.current?.focus();
        return;
      }
      rememberRecentSearch(q);
      onClose();
      router.push(buildShopSearchHref(q));
    },
    [onClose, router],
  );

  const activate = useCallback(
    (item: OverlayItem) => {
      if (item.kind === "product") {
        if (trimmed) rememberRecentSearch(trimmed);
        onClose();
        router.push(item.product.href);
        return;
      }
      goSearch(item.term);
    },
    [goSearch, onClose, router, trimmed],
  );

  useEffect(() => {
    if (!open) return;

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }

      if (event.key === "Tab") {
        const panel = panelRef.current;
        if (!panel) return;
        const nodes = [...panel.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
          (el) => el.offsetParent !== null || el === inputRef.current,
        );
        if (!nodes.length) return;
        const first = nodes[0];
        const last = nodes[nodes.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
        return;
      }

      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        if (!items.length) return;
        event.preventDefault();
        setActiveIndex((current) => {
          if (event.key === "ArrowDown") {
            return current < items.length - 1 ? current + 1 : 0;
          }
          return current > 0 ? current - 1 : items.length - 1;
        });
        return;
      }

      if (event.key === "Enter" && activeIndex >= 0 && items[activeIndex]) {
        event.preventDefault();
        activate(items[activeIndex]);
      }
    }

    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose, items, activeIndex, activate]);

  useEffect(() => {
    setActiveIndex(-1);
  }, [trimmed]);

  if (!mounted || !open) return null;

  const activeId =
    activeIndex >= 0 ? `${listId}-item-${activeIndex}` : undefined;

  return createPortal(
    <div className="search-overlay" role="presentation">
      <button
        type="button"
        className="search-overlay__backdrop"
        aria-label="검색 닫기"
        onClick={onClose}
      />
      <div
        ref={panelRef}
        className="search-overlay__panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <div className="search-overlay__top">
          <h2 id={titleId} className="search-overlay__title">
            검색
          </h2>
          <button
            type="button"
            className="search-overlay__close"
            aria-label="검색 닫기"
            onClick={onClose}
          >
            <X size={22} />
          </button>
        </div>

        <form
          className="search-overlay__form"
          role="search"
          onSubmit={(event) => {
            event.preventDefault();
            goSearch(query);
          }}
        >
          <Search className="search-overlay__form-icon" size={22} aria-hidden />
          <label className="sr-only" htmlFor={inputId}>
            상품명, 브랜드, 키워드 검색
          </label>
          <input
            ref={inputRef}
            id={inputId}
            className="search-overlay__input"
            type="search"
            value={query}
            maxLength={SEARCH_QUERY_MAX}
            placeholder="상품명, 브랜드, 키워드"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            enterKeyHint="search"
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={activeId}
            onChange={(event) => setQuery(event.target.value)}
          />
          {query ? (
            <button
              type="button"
              className="search-overlay__clear"
              aria-label="입력 지우기"
              onClick={() => {
                setQuery("");
                inputRef.current?.focus();
              }}
            >
              <X size={16} />
            </button>
          ) : null}
        </form>

        <div
          id={listId}
          className="search-overlay__results"
          role="listbox"
          aria-label="검색 제안"
        >
        <div className="search-overlay__body">
          {!trimmed ? (
            <>
              {recent.length ? (
                <section className="search-overlay__section">
                  <div className="search-overlay__section-head">
                    <h3>최근 검색어</h3>
                    <button
                      type="button"
                      className="search-overlay__text-btn"
                      onClick={() => setRecent(clearRecentSearches())}
                    >
                      전체 삭제
                    </button>
                  </div>
                  <ul className="search-overlay__terms">
                    {recent.map((term, index) => (
                      <li key={`recent-${term}`}>
                        <button
                          type="button"
                          id={`${listId}-item-${index}`}
                          role="option"
                          aria-selected={activeIndex === index}
                          className={
                            activeIndex === index
                              ? "search-overlay__term is-active"
                              : "search-overlay__term"
                          }
                          onClick={() => goSearch(term)}
                        >
                          {term}
                        </button>
                        <button
                          type="button"
                          className="search-overlay__term-remove"
                          aria-label={`${term} 최근 검색어 삭제`}
                          onClick={() => setRecent(removeRecentSearch(term))}
                        >
                          <X size={14} />
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}

              <section className="search-overlay__section">
                <div className="search-overlay__section-head">
                  <h3>추천 검색어</h3>
                </div>
                <div className="search-overlay__chips">
                  {SUGGESTED_SEARCH_TERMS.map((term, offset) => {
                    const index = recent.length + offset;
                    return (
                      <button
                        key={term}
                        type="button"
                        id={`${listId}-item-${index}`}
                        role="option"
                        aria-selected={activeIndex === index}
                        className={
                          activeIndex === index
                            ? "search-overlay__chip is-active"
                            : "search-overlay__chip"
                        }
                        onClick={() => goSearch(term)}
                      >
                        {term}
                      </button>
                    );
                  })}
                </div>
              </section>
            </>
          ) : (
            <>
              {matchedTerms.length ? (
                <section className="search-overlay__section">
                  <div className="search-overlay__section-head">
                    <h3>추천 검색어</h3>
                  </div>
                  <div className="search-overlay__chips">
                    {matchedTerms.map((term, index) => (
                      <button
                        key={term}
                        type="button"
                        id={`${listId}-item-${index}`}
                        role="option"
                        aria-selected={activeIndex === index}
                        className={
                          activeIndex === index
                            ? "search-overlay__chip is-active"
                            : "search-overlay__chip"
                        }
                        onClick={() => goSearch(term)}
                      >
                        {term}
                      </button>
                    ))}
                  </div>
                </section>
              ) : null}

              <section className="search-overlay__section">
                <div className="search-overlay__section-head">
                  <h3>상품</h3>
                  {loading ? (
                    <span className="search-overlay__status">찾는 중</span>
                  ) : (
                    <span className="search-overlay__status">
                      {total.toLocaleString("ko-KR")}개
                    </span>
                  )}
                </div>
                {products.length ? (
                  <ul className="search-overlay__products">
                    {products.map((product, offset) => {
                      const index = matchedTerms.length + offset;
                      return (
                        <li key={product.id}>
                          <a
                            href={product.href}
                            id={`${listId}-item-${index}`}
                            role="option"
                            aria-selected={activeIndex === index}
                            className={
                              activeIndex === index
                                ? "search-overlay__product is-active"
                                : "search-overlay__product"
                            }
                            onClick={(event) => {
                              event.preventDefault();
                              activate({ kind: "product", product });
                            }}
                          >
                            {product.imageUrl ? (
                              <ProductImage
                                src={product.imageUrl}
                                alt={product.nameKo}
                                tone="cart"
                              />
                            ) : (
                              <span
                                className="search-overlay__product-fallback"
                                aria-hidden
                              />
                            )}
                            <span className="search-overlay__product-copy">
                              <span className="search-overlay__product-brand">
                                {product.brand}
                              </span>
                              <span className="search-overlay__product-name">
                                {product.nameKo}
                              </span>
                              <span className="search-overlay__product-price">
                                {product.priceLabel}
                              </span>
                            </span>
                          </a>
                        </li>
                      );
                    })}
                  </ul>
                ) : !loading ? (
                  <p className="search-overlay__empty">
                    ‘{trimmed}’에 맞는 상품이 없습니다.
                  </p>
                ) : null}
              </section>

            </>
          )}
        </div>
        {trimmed ? (
          <a
            href={buildShopSearchHref(trimmed)}
            id={`${listId}-item-${matchedTerms.length + products.length}`}
            role="option"
            aria-selected={
              activeIndex === matchedTerms.length + products.length
            }
            className={
              activeIndex === matchedTerms.length + products.length
                ? "search-overlay__all is-active"
                : "search-overlay__all"
            }
            onClick={(event) => {
              event.preventDefault();
              goSearch(trimmed);
            }}
          >
            ‘{trimmed}’ 전체 결과 보기
          </a>
        ) : null}
        </div>
      </div>
    </div>,
    document.body,
  );
}
