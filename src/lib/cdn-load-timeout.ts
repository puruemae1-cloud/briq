"use client";

import { useEffect, useState } from "react";

/** If the primary CDN stalls, flip host. Keep this off lazy photos that have not started. */
export const CDN_LOAD_TIMEOUT_MS = 4500;

/**
 * Lazy PDP stills sit far below the fold. A mount-time stall timer treats
 * "browser has not started the lazy request" as a CDN failure, unmounts the
 * real image, and leaves only the Briq placeholder after the shopper scrolls.
 */
export function useCdnTimeoutArmed(
  loading: "lazy" | "eager",
  img: HTMLImageElement | null,
  watchKey: string,
) {
  const [armed, setArmed] = useState(loading === "eager");

  useEffect(() => {
    if (loading === "eager") {
      setArmed(true);
      return;
    }
    setArmed(false);
    if (!img) return;
    if (typeof IntersectionObserver === "undefined") {
      setArmed(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setArmed(true);
          io.disconnect();
        }
      },
      // Arm only once the photo is on screen. A large rootMargin can start
      // the stall timer before Safari begins a lazy request.
      { rootMargin: "80px 0px", threshold: 0 },
    );
    io.observe(img);
    return () => io.disconnect();
  }, [loading, img, watchKey]);

  return armed;
}
