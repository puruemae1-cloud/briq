"use client";

import { ErrorFallback } from "@/components/ErrorFallback";

export default function GlobalError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="ko">
      <body>
        <ErrorFallback reset={reset} />
      </body>
    </html>
  );
}
