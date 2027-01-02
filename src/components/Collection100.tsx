"use client";

import { useCallback, useEffect, useState } from "react";
import { BannerImage } from "@/components/BannerImage";
import { CollectionBestsellerTier } from "@/components/CollectionReveal";
import { CollectionTierBlock } from "@/components/CollectionTierBlock";
import { ShopFastLink } from "@/components/ShopFastLink";
import { bannerFocalForSrc } from "@/lib/banner-focal";
import type { Product } from "@/data/product-types";
import { loadHomeData } from "@/lib/home-data-client";

/** Locked Gucci Primavera hero — not rotated weekly. */
const COLLECTION_100_BANNER = "/banners/collection-100-gucci.jpg";

export function Collection100() {
  const [signature, setSignature] = useState<Product[]>([]);
  const [newItems, setNewItems] = useState<Product[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  const load = useCallback((force = false) => {
    let cancelled = false;
    setStatus("loading");
    loadHomeData(force)
      .then((data) => {
        if (cancelled) return;
        setSignature(Array.isArray(data.signature) ? data.signature : []);
        setNewItems(Array.isArray(data.newItems) ? data.newItems : []);
        setStatus("ready");
      })
      .catch(() => {
        if (!cancelled) {
          setSignature([]);
          setNewItems([]);
          setStatus("error");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => load(), [load]);

  return (
    <section className="collection-100" id="collection-100" aria-label="Briq 100 컬렉션">
      <div className="collection-100__banner">
        <BannerImage
          className="collection-100__banner-img"
          src={COLLECTION_100_BANNER}
          alt="Briq 100 컬렉션 배너"
          loading="lazy"
          style={{
            objectPosition: bannerFocalForSrc(COLLECTION_100_BANNER, "center 40%"),
          }}
        />
        <div className="collection-100__banner-shade" aria-hidden />
        <div className="collection-100__banner-content">
          <p className="collection-100__eyebrow">Briq Edit</p>
          <h2 className="collection-100__title">
            가장 사랑받는 베스트셀러부터
            <br className="br-mobile" /> 플래그십 모델까지
          </h2>
        </div>
      </div>

      <div className="section collection-100__body">
        {status === "error" ? (
          <p className="home-rail-recover">
            컬렉션을 불러오지 못했습니다.{" "}
            <button type="button" onClick={() => load(true)}>
              다시 시도
            </button>
          </p>
        ) : null}
        <CollectionTierBlock tier="signature" products={signature} />
        <CollectionBestsellerTier />
        <CollectionTierBlock tier="new" products={newItems} />

        <div className="collection-100__sentinel">
          <ShopFastLink
            href="/shop?sort=new"
            className="btn btn-solid collection-100__more-btn"
          >
            신상 보러가기
          </ShopFastLink>
        </div>
      </div>
    </section>
  );
}
