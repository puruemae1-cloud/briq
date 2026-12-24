import { createHash, randomBytes, timingSafeEqual } from "crypto";
import type { QaItem } from "@/lib/qa-store";

export function newViewerToken(): string {
  return randomBytes(24).toString("hex");
}

export function hashViewerToken(token: string): string {
  return createHash("sha256").update(token).digest("hex");
}

function safeEqual(a: string, b: string): boolean {
  const left = Buffer.from(a);
  const right = Buffer.from(b);
  if (left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}

export function readViewerEmail(req: Request): string | undefined {
  const raw = req.headers.get("x-briq-qa-email")?.trim().toLowerCase() ?? "";
  if (!raw || raw.length > 200 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(raw)) {
    return undefined;
  }
  return raw;
}

export function readViewerTokens(req: Request): Map<string, string> {
  const raw = req.headers.get("x-briq-qa-viewer") ?? "";
  const map = new Map<string, string>();
  for (const part of raw.split(",")) {
    const trimmed = part.trim();
    const cut = trimmed.indexOf(":");
    if (cut <= 0) continue;
    const id = trimmed.slice(0, cut).trim();
    const token = trimmed.slice(cut + 1).trim();
    if (id && token) map.set(id, token);
  }
  return map;
}

/** The person who wrote a private inquiry may read their own question and reply. */
export function isQaAuthor(
  item: QaItem,
  email: string | undefined,
  tokens: Map<string, string>,
): boolean {
  if (email && item.authorEmail && email === item.authorEmail.trim().toLowerCase()) {
    return true;
  }
  const token = tokens.get(item.id);
  if (!token || !item.viewerTokenHash) return false;
  return safeEqual(hashViewerToken(token), item.viewerTokenHash);
}
