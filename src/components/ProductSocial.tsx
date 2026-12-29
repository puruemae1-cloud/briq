"use client";

import { useEffect, useState } from "react";
import { MessageSquareText, Star } from "lucide-react";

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

export function ReviewRewardNote() {
  return (
    <p className="review-reward">
      리뷰 작성 시 텍스트 2,000원 · 사진·동영상 5,000원 네이버페이 포인트
    </p>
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
    month: "short",
    day: "numeric",
  }).format(date);
}

export function ProductReviews({ productId }: { productId: string }) {
  const { reviews } = useProductSocial(productId);
  return (
    <section className="product-engage product-reviews" aria-label="리뷰">
      <div className="product-engage__head">
        <p className="product-engage__eyebrow">Review</p>
        <h2>리뷰</h2>
        <p className="product-engage__lead">
          구매확정 후 네이버페이 주문 내역에서 리뷰를 남겨 주세요. 네이버페이에 등록된 리뷰는 이곳에 자동으로 표시됩니다.
        </p>
      </div>
      <div className="engage-panel">
        <div className="engage-panel__toolbar">
          <p className="engage-panel__count">
            <MessageSquareText size={16} aria-hidden />
            등록된 리뷰 {reviews.length}
          </p>
        </div>

        <div className="engage-form product-reviews__reward">
          <div className="product-reviews__tiers">
            <div className="engage-field">
              <span>텍스트 리뷰</span>
              <p className="product-reviews__tier">
                <strong>2,000원</strong> 네이버페이 포인트
              </p>
            </div>
            <div className="engage-field">
              <span>사진 · 동영상 리뷰</span>
              <p className="product-reviews__tier">
                <strong>5,000원</strong> 네이버페이 포인트
              </p>
            </div>
          </div>
          <p className="engage-form__note">
            구매확정 후 30일 이내에 리뷰를 작성하시면 네이버페이 포인트가 바로 적립됩니다.
          </p>
        </div>

        <ul className="engage-list">
          {reviews.length === 0 ? (
            <li className="engage-empty">아직 등록된 리뷰가 없습니다.</li>
          ) : (
            reviews.map((review) => {
              const date = review.createdAt ? formatReviewDate(review.createdAt) : "";
              return (
                <li
                  key={review.id || `${review.createdAt}-${review.writer}`}
                  className="engage-item review-card"
                >
                  <div className="engage-item__meta">
                    {review.score > 0 ? (
                      <span
                        className="review-card__stars"
                        role="img"
                        aria-label={`별점 ${review.score}점`}
                      >
                        {Array.from({ length: 5 }).map((_, i) => (
                          <Star
                            key={i}
                            size={13}
                            fill={i < review.score ? "currentColor" : "none"}
                            aria-hidden
                          />
                        ))}
                      </span>
                    ) : null}
                    <span className="engage-item__author">{review.writer}</span>
                    {date ? (
                      <>
                        <span className="engage-item__dot" aria-hidden>
                          ·
                        </span>
                        <time dateTime={review.createdAt}>{date}</time>
                      </>
                    ) : null}
                  </div>
                  {review.option ? <p className="engage-item__contact">{review.option}</p> : null}
                  {review.content ? <p className="engage-item__body">{review.content}</p> : null}
                  {review.photos.length ? (
                    <div className="review-media">
                      {review.photos.map((src) => (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          key={src}
                          src={src}
                          alt="리뷰 사진"
                          className="review-media__img"
                          loading="lazy"
                        />
                      ))}
                    </div>
                  ) : null}
                </li>
              );
            })
          )}
        </ul>
      </div>
    </section>
  );
}
