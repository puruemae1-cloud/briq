"use client";

import { useEffect } from "react";
import { useAuthStore } from "@/lib/auth-store";

/** Restores the admin UI session from the HttpOnly cookie. */
export function AdminSessionBoot() {
  const restoreAdminSession = useAuthStore((s) => s.restoreAdminSession);
  useEffect(() => {
    void restoreAdminSession();
  }, [restoreAdminSession]);
  return null;
}
