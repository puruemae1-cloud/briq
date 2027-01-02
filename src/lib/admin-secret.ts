import { createHash, createHmac, randomBytes, timingSafeEqual } from "crypto";

/** HttpOnly cookie that marks a verified admin browser session. */
export const ADMIN_SESSION_COOKIE = "briq-admin-session";

const SESSION_TTL_SEC = 60 * 60 * 12;

export function readAdminPassword(): string | null {
  const value = process.env.ADMIN_PASSWORD?.trim() ?? "";
  return value ? value : null;
}

export function adminEmail(): string {
  return (
    process.env.ADMIN_EMAIL?.trim().toLowerCase() ||
    process.env.NEXT_PUBLIC_ADMIN_EMAIL?.trim().toLowerCase() ||
    "admin@briq.kr"
  );
}

function sha256(value: string): Buffer {
  return createHash("sha256").update(value, "utf8").digest();
}

/** Constant-time compare. Missing ADMIN_PASSWORD never matches. */
export function adminPasswordMatches(sent: string): boolean {
  const expected = readAdminPassword();
  if (!expected || !sent) return false;
  return timingSafeEqual(sha256(sent), sha256(expected));
}

function sign(payload: string, secret: string): string {
  return createHmac("sha256", secret).update(payload).digest("hex");
}

export function createAdminSessionValue(nowMs = Date.now()): string | null {
  const secret = readAdminPassword();
  if (!secret) return null;
  const exp = Math.floor(nowMs / 1000) + SESSION_TTL_SEC;
  const nonce = randomBytes(16).toString("hex");
  const payload = `v1.${exp}.${nonce}`;
  return `${payload}.${sign(payload, secret)}`;
}

export function adminSessionValid(token: string, nowMs = Date.now()): boolean {
  const secret = readAdminPassword();
  if (!secret || !token) return false;
  const parts = token.split(".");
  if (parts.length !== 4 || parts[0] !== "v1") return false;
  const exp = Number(parts[1]);
  if (!Number.isFinite(exp) || exp * 1000 < nowMs) return false;
  const payload = `${parts[0]}.${parts[1]}.${parts[2]}`;
  const expected = sign(payload, secret);
  const a = Buffer.from(parts[3]);
  const b = Buffer.from(expected);
  if (a.length !== b.length) return false;
  return timingSafeEqual(a, b);
}

export function readCookie(req: Request, name: string): string {
  const raw = req.headers.get("cookie") ?? "";
  for (const part of raw.split(";")) {
    const trimmed = part.trim();
    if (!trimmed.startsWith(`${name}=`)) continue;
    return decodeURIComponent(trimmed.slice(name.length + 1));
  }
  return "";
}

export function adminSessionCookieHeader(value: string, maxAge = SESSION_TTL_SEC): string {
  const secure = process.env.NODE_ENV === "production" ? "; Secure" : "";
  return `${ADMIN_SESSION_COOKIE}=${encodeURIComponent(value)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}${secure}`;
}

export function clearAdminSessionCookieHeader(): string {
  const secure = process.env.NODE_ENV === "production" ? "; Secure" : "";
  return `${ADMIN_SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0${secure}`;
}

export function isAdminSessionRequest(req: Request): boolean {
  if (!readAdminPassword()) return false;
  return adminSessionValid(readCookie(req, ADMIN_SESSION_COOKIE));
}
