"use client";

import { ProductQA } from "@/components/ProductQA";
import type { QaItem } from "@/lib/qa-store";

export function ProductEngagement({
  productId,
  productName,
  initialItems = [],
}: {
  productId: string;
  productName: string;
  initialItems?: QaItem[];
}) {
  return (
    <section className="product-engage" aria-label="상품문의">
      <div className="product-engage__head">
        <p className="product-engage__eyebrow">Inquiry</p>
        <h2>상품문의</h2>
        <p className="product-engage__lead">
          로그인 없이 궁금한 점을 남겨 주세요. 공개 문의는 누구나 내용을 볼 수 있고, 비밀 문의는 내용은 숨긴 채 등록 여부만 표시되며 작성하신 고객님만 답글을 확인할 수 있습니다.
        </p>
      </div>
      <ProductQA
        productId={productId}
        productName={productName}
        initialItems={initialItems}
      />
    </section>
  );
}
