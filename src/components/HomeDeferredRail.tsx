"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ProductCard } from "@/components/ProductCard";
import type { Product } from "@/data/product-types";

type HomeRailPayload = {
  bicester?: Product[];
  flannels?: Product[];
};

/**
 * Below-the-fold Bicester / Flannels rails. Fetched after paint so the
 * homepage HTML stays inside the Naver download-size budget.
 */
export function HomeDeferredRail({
  section,
  title,
  href,
}: {
  section: "bicester" | "flannels";
  title: string;
  href: string;
}) {
  const [products, setProducts] = useState<Product[]>([]);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/home-data", { cache: "force-cache" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data: HomeRailPayload | null) => {
        if (cancelled || !data) return;
        const list = section === "bicester" ? data.bicester : data.flannels;
        setProducts(Array.isArray(list) ? list : []);
      })
      .catch(() => {
        if (!cancelled) setProducts([]);
      });
    return () => {
      cancelled = true;
    };
  }, [section]);

  if (products.length === 0) return null;

  return (
    <section className="section lookbook__rail lookbook__rail--bleed">
      <div className="lookbook__rail-inner">
        <div className="section__head">
          <div>
            <h2>{title}</h2>
          </div>
          <Link href={href}>전체 보기</Link>
        </div>
        <div className="product-grid product-grid--lookbook">
          {products.map((product) => (
            <ProductCard key={product.id} product={product} />
          ))}
        </div>
      </div>
    </section>
  );
}
