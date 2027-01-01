"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import { SearchOverlay } from "@/components/SearchOverlay";
import { buildShopSearchHref } from "@/lib/product-search";

const DESKTOP_QUERY = "(min-width: 900px)";

export function HeaderSearch() {
  const router = useRouter();
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const [query, setQuery] = useState("");
  const [overlayOpen, setOverlayOpen] = useState(false);
  const [isDesktop, setIsDesktop] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia(DESKTOP_QUERY);
    const sync = () => setIsDesktop(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  function openOverlay() {
    setOverlayOpen(true);
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (isDesktop) {
      openOverlay();
      return;
    }
    const q = query.trim();
    if (!q) {
      inputRef.current?.focus();
      return;
    }
    router.push(buildShopSearchHref(q));
  }

  return (
    <>
      <form
        className="header-search"
        onSubmit={submit}
        role="search"
        aria-label="상품 검색"
      >
        <label className="sr-only" htmlFor={inputId}>
          상품명, 브랜드, 키워드 검색
        </label>
        <button
          ref={triggerRef}
          type="button"
          className="header-search__trigger"
          aria-label="검색 열기"
          aria-haspopup={isDesktop ? "dialog" : undefined}
          aria-expanded={isDesktop ? overlayOpen : undefined}
          onClick={() => {
            if (isDesktop) {
              openOverlay();
              return;
            }
            inputRef.current?.focus();
          }}
        >
          <Search className="header-search__icon" size={18} aria-hidden />
        </button>
        <input
          ref={inputRef}
          id={inputId}
          type="search"
          name="q"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onClick={() => {
            if (isDesktop) openOverlay();
          }}
          className="header-search__input"
          placeholder="검색"
          enterKeyHint="search"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          readOnly={isDesktop}
        />
        {query && !isDesktop ? (
          <button
            type="button"
            className="header-search__clear"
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
      {isDesktop ? (
        <SearchOverlay
          open={overlayOpen}
          initialQuery={query}
          onClose={() => {
            setOverlayOpen(false);
            triggerRef.current?.focus();
          }}
        />
      ) : null}
    </>
  );
}
