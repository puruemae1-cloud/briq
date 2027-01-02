"use client";

import { useEffect, useState } from "react";
import { ErrorFallback } from "@/components/ErrorFallback";

const RELOAD_PREFIX = "briq-stale-js:";

function deploymentKey() {
  const dpl =
    document.documentElement.getAttribute("data-dpl-id") ||
    document.querySelector("html")?.getAttribute("data-dpl-id") ||
    "local";
  return `${RELOAD_PREFIX}${dpl}`;
}

function isStaleJsError(value: unknown): boolean {
  const text =
    value instanceof Error
      ? `${value.name} ${value.message}`
      : typeof value === "string"
        ? value
        : value && typeof value === "object" && "message" in value
          ? String((value as { message?: unknown }).message ?? "")
          : String(value ?? "");
  return /ChunkLoadError|Loading chunk [\w-]+ failed|Failed to fetch dynamically imported module|Importing a module script failed/i.test(
    text,
  );
}

/** Reloads once per deployment when a stale JS chunk fails; never loops. */
export function StaleJsRecovery() {
  const [blocked, setBlocked] = useState(false);

  useEffect(() => {
    const recover = (raw: unknown) => {
      if (!isStaleJsError(raw)) return;
      const key = deploymentKey();
      try {
        if (sessionStorage.getItem(key) === "1") {
          setBlocked(true);
          return;
        }
        sessionStorage.setItem(key, "1");
      } catch {
        setBlocked(true);
        return;
      }
      window.location.reload();
    };

    const onError = (event: ErrorEvent) => {
      recover(event.error ?? event.message);
    };
    const onRejection = (event: PromiseRejectionEvent) => {
      recover(event.reason);
    };

    window.addEventListener("error", onError);
    window.addEventListener("unhandledrejection", onRejection);
    return () => {
      window.removeEventListener("error", onError);
      window.removeEventListener("unhandledrejection", onRejection);
    };
  }, []);

  if (!blocked) return null;
  return (
    <div className="stale-js-recovery">
      <ErrorFallback stale />
    </div>
  );
}
