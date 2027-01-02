"use client";

import { useEffect } from "react";
import { useAuthStore } from "@/lib/auth-store";

/** Restores persisted auth after hydration, then the admin cookie session. */
export function AdminSessionBoot() {
  const restoreAdminSession = useAuthStore((s) => s.restoreAdminSession);
  useEffect(() => {
    void (async () => {
      if (!useAuthStore.persist.hasHydrated()) {
        await useAuthStore.persist.rehydrate();
      }
      await restoreAdminSession();
    })();
  }, [restoreAdminSession]);
  return null;
}
