const DEFAULT_TIMEOUT_MS = 5000;

/** Fetch the Naver Pay proxy with a hard timeout so a dead host cannot stall a route. */
export async function fetchNpayProxy(
  url: string,
  init: RequestInit = {},
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<Response> {
  return fetch(url, {
    ...init,
    cache: "no-store",
    signal: init.signal ?? AbortSignal.timeout(timeoutMs),
  });
}
