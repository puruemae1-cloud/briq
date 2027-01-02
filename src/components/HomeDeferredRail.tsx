"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ProductCard } from "@/components/ProductCard";
import type { Product } from "@/data/product-types";
import { loadHomeData } from "@/lib/home-data-client";

/**
 * Below-the-fold Bicester / Flannels rails. Fetched after paint so the
 * homepage HTML stays inside the Naver download-size budget.
 */
export function HomeDeferredRail({
  section,
  title,
  href,
}: {
  section: "bicester" | "flannels" | "ssense";
  title: string;
  href: string;
}) {
  const [products, setProducts] = useState<Product[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  const load = useCallback(
    (force = false) => {
      let cancelled = false;
      setStatus("loading");
      loadHomeData(force)
        .then((data) => {
          if (cancelled) return;
          const list =
            section === "bicester"
              ? data.bicester
              : section === "ssense"
                ? data.ssense
                : data.flannels;
          setProducts(Array.isArray(list) ? list : []);
          setStatus("ready");
        })
        .catch(() => {
          if (!cancelled) {
            setProducts([]);
            setStatus("error");
          }
        });
      return () => {
        cancelled = true;
      };
    },
    [section],
  );

  useEffect(() => load(), [load]);

  if (status === "ready" && products.length === 0) return null;

  return (
    <section className="section lookbook__rail lookbook__rail--bleed">
      <div className="lookbook__rail-inner">
        <div className="section__head">
          <div>
            <h2>{title}</h2>
          </div>
          <Link href={href}>전체 보기</Link>
        </div>
        {status === "error" ? (
          <p className="home-rail-recover">
            상품을 불러오지 못했습니다.{" "}
            <button type="button" onClick={() => load(true)}>
              다시 시도
            </button>
          </p>
        ) : null}
        {status === "loading" && products.length === 0 ? (
          <p className="home-rail-recover home-rail-recover--pending">
            상품을 불러오는 중입니다.
          </p>
        ) : null}
        {products.length > 0 ? (
          <div className="product-grid product-grid--lookbook">
            {products.map((product) => (
              <ProductCard key={product.id} product={product} />
            ))}
          </div>
        ) : null}
      </div>
    </section>
  );
}
