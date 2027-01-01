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

  useEffect(() => {
    const mq = window.matchMedia(DESKTOP_QUERY);
    const sync = () => {
      if (!mq.matches) setOverlayOpen(false);
    };
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const q = query.trim();
    if (!q) {
      inputRef.current?.focus();
      return;
    }
    router.push(buildShopSearchHref(q));
  }

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className="icon-btn header-search-desktop"
        aria-label="검색 열기"
        aria-haspopup="dialog"
        aria-expanded={overlayOpen}
        onClick={() => setOverlayOpen(true)}
      >
        <Search size={20} aria-hidden />
      </button>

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
          type="button"
          className="header-search__trigger"
          aria-label="검색 열기"
          onClick={() => inputRef.current?.focus()}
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
          className="header-search__input"
          placeholder="검색"
          enterKeyHint="search"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
        />
        {query ? (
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

      <SearchOverlay
        open={overlayOpen}
        initialQuery=""
        onClose={() => {
          setOverlayOpen(false);
          triggerRef.current?.focus();
        }}
      />
    </>
  );
}
