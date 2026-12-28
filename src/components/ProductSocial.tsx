"use client";

import { useEffect, useState } from "react";

type Review = {
  id: string;
  score: number;
  content: string;
  createdAt: string;
  option: string;
  writer: string;
  photos: string[];
};

type Social = {
  buyerCount: number;
  reviews: Review[];
};

const EMPTY: Social = { buyerCount: 0, reviews: [] };

function useProductSocial(productId: string): Social {
  const [social, setSocial] = useState<Social>(EMPTY);

  useEffect(() => {
    if (!productId) return;
    let cancelled = false;
    fetch(`/api/naverpay/social?productId=${encodeURIComponent(productId)}`, {
      cache: "no-store",
    })
      .then((res) => (res.ok ? res.json() : EMPTY))
      .then((data: Social) => {
        if (!cancelled) {
          setSocial({
            buyerCount: Number(data.buyerCount) || 0,
            reviews: Array.isArray(data.reviews) ? data.reviews : [],
          });
        }
      })
      .catch(() => {
        if (!cancelled) setSocial(EMPTY);
      });
    return () => {
      cancelled = true;
    };
  }, [productId]);

  return social;
}

export function ReviewRewardNote({ compact = false }: { compact?: boolean }) {
  if (compact) {
    return (
      <p className="review-reward review-reward--compact">
        리뷰 작성 시 텍스트 2,000원 · 사진·동영상 5,000원 네이버페이 포인트
      </p>
    );
  }
  return (
    <div className="review-reward">
      <p>구매확정 후 네이버페이 주문 내역에서 리뷰를 남겨 주세요.</p>
      <p>텍스트 리뷰 2,000원, 사진 또는 동영상 리뷰 5,000원의 네이버페이 포인트를 드립니다.</p>
      <p>네이버페이에 등록된 리뷰는 이 칸에 바로 표시됩니다.</p>
    </div>
  );
}

export function PurchaseCountBadge({ productId }: { productId: string }) {
  const { buyerCount } = useProductSocial(productId);
  if (buyerCount < 1) return null;
  return (
    <p className="purchase-count">
      현재까지 <span>{buyerCount}</span>명의 고객이 이 제품을 구매하셨습니다
    </p>
  );
}

function formatReviewDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("ko-KR", {
    year: "numeric",
    month: "long",
    day: "numeric",
  }).format(date);
}

export function ProductReviews({ productId }: { productId: string }) {
  const { reviews } = useProductSocial(productId);
  return (
    <section className="product-reviews" aria-label="리뷰">
      <h2>리뷰</h2>
      <ReviewRewardNote />
      {reviews.length ? (
        <ul>
          {reviews.map((review) => (
            <li key={review.id || `${review.createdAt}-${review.writer}`}>
              <p className="product-reviews__meta">
                <span>{review.writer}</span>
                {review.score > 0 ? <span>별점 {review.score}</span> : null}
                {review.createdAt ? <span>{formatReviewDate(review.createdAt)}</span> : null}
              </p>
              {review.option ? <p className="product-reviews__option">{review.option}</p> : null}
              {review.content ? <p className="product-reviews__body">{review.content}</p> : null}
              {review.photos.length ? (
                <div className="product-reviews__photos">
                  {review.photos.map((src) => (
                    <img key={src} src={src} alt="리뷰 사진" loading="lazy" />
                  ))}
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="product-reviews__empty">아직 등록된 리뷰가 없습니다.</p>
      )}
    </section>
  );
}
