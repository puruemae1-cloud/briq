"use client";

import Link from "next/link";

export function ErrorFallback({
  reset,
  stale = false,
}: {
  reset?: () => void;
  stale?: boolean;
}) {
  return (
    <section className="section error-fallback" role="alert">
      <div className="panel error-fallback__panel">
        <p className="product-card__brand">Briq</p>
        <h1>페이지를 불러오지 못했습니다</h1>
        <p>
          {stale
            ? "사이트가 새로 배포되어 이전 화면 파일이 남아 있을 수 있습니다. 한 번만 다시 불러오거나 홈으로 이동해 주세요."
            : "일시적인 오류입니다. 다시 시도하거나 홈으로 이동해 주세요."}
        </p>
        <div className="error-fallback__actions">
          <button
            type="button"
            className="btn btn-solid"
            onClick={() => {
              if (reset) reset();
              else window.location.reload();
            }}
          >
            다시 시도
          </button>
          <Link href="/" className="btn btn-outline">
            홈으로
          </Link>
        </div>
      </div>
    </section>
  );
}
