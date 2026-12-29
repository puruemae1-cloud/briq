const TOKEN_KEY = "briq-qa-viewer";
const EMAIL_KEY = "briq-qa-email";

type TokenMap = Record<string, string>;

function readTokens(): TokenMap {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(TOKEN_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object") return {};
    return parsed as TokenMap;
  } catch {
    return {};
  }
}

function splitTokens(value: unknown): string[] {
  return typeof value === "string" ? value.split("|").filter(Boolean) : [];
}

/** Keep earlier keys for the same inquiry, so an old mail link cannot replace a valid one. */
export function rememberQaViewer(id: string, token: string) {
  if (typeof window === "undefined" || !id || !token) return;
  const saved = readTokens();
  const [first, ...rest] = splitTokens(saved[id]);
  if (first === token) return;
  const tokens = first
    ? [first, ...[...rest.filter((t) => t !== token), token].slice(-4)]
    : [token];
  try {
    window.localStorage.setItem(TOKEN_KEY, JSON.stringify({ ...saved, [id]: tokens.join("|") }));
  } catch {
    /* storage blocked */
  }
}

export function rememberQaEmail(email: string) {
  if (typeof window === "undefined") return;
  const value = email.trim().toLowerCase();
  if (!value) return;
  window.localStorage.setItem(EMAIL_KEY, value);
}

export function savedQaEmail(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(EMAIL_KEY)?.trim().toLowerCase() ?? "";
}

export function qaViewerHeaders(email?: string): HeadersInit {
  const headers: Record<string, string> = {};
  const tokens = readTokens();
  const packed = Object.entries(tokens)
    .filter(([id]) => id)
    .flatMap(([id, value]) => splitTokens(value).map((token) => `${id}:${token}`))
    .join(",");
  if (packed) headers["x-briq-qa-viewer"] = packed;
  const viewerEmail = (email || savedQaEmail()).trim().toLowerCase();
  if (viewerEmail) headers["x-briq-qa-email"] = viewerEmail;
  return headers;
}
