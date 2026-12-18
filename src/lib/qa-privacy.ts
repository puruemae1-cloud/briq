import type { QaItem } from "@/lib/qa-store";

/** Hide the front half of a mailbox id. The domain stays visible. */
export function maskInquiryEmail(email: string): string {
  const trimmed = email.trim();
  const at = trimmed.lastIndexOf("@");
  const local = at > 0 ? trimmed.slice(0, at) : trimmed;
  const domain = at > 0 ? trimmed.slice(at) : "";
  if (!local) return domain || trimmed;
  const hidden = Math.ceil(local.length / 2);
  return `${"*".repeat(hidden)}${local.slice(hidden)}${domain}`;
}

/** Placeholder copy shown to non-staff for secret inquiries. */
export const PRIVATE_QA_QUESTION = "비밀 문의입니다.";
export const PRIVATE_QA_ANSWER = "비밀 문의에 대한 답변이 등록되었습니다.";

/**
 * Keep secret rows visible so shoppers see interest, but hide body + contact.
 * Staff always get the original item.
 */
export function redactPrivateQaForPublic(item: QaItem): QaItem {
  const visibility = item.visibility === "private" ? "private" : "public";
  if (visibility !== "private") return { ...item, visibility };
  return {
    id: item.id,
    productId: item.productId,
    productName: item.productName,
    authorName: item.authorName,
    question: PRIVATE_QA_QUESTION,
    visibility: "private",
    createdAt: item.createdAt,
    answer: item.answer?.trim() ? PRIVATE_QA_ANSWER : undefined,
    answeredAt: item.answeredAt,
  };
}
