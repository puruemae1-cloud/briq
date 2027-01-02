"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { CheckoutProfile } from "@/lib/checkout-profile";
import {
  ADMIN_EMAIL,
  buildAdminUser,
  selectCurrentUser,
  withAdminSeed,
  type BriqUser,
} from "@/lib/auth-admin-seed";
import { hashPassword } from "@/lib/password-hash";

export { hashPassword };
export {
  ADMIN_EMAIL,
  isAdminUser,
  selectCurrentUser,
  withAdminSeed,
  type BriqUser,
  type UserRole,
} from "@/lib/auth-admin-seed";

type AuthState = {
  users: BriqUser[];
  sessionUserId: string | null;
  signup: (input: {
    email: string;
    password: string;
    name: string;
    phone?: string;
  }) => { ok: true } | { ok: false; message: string };
  login: (
    email: string,
    password: string,
  ) => { ok: true } | { ok: false; message: string };
  loginAdmin: (
    email: string,
    password: string,
  ) => Promise<{ ok: true } | { ok: false; message: string }>;
  logout: () => void;
  updateProfile: (profile: CheckoutProfile) => void;
  currentUser: () => BriqUser | null;
  ensureAdminSeeded: () => void;
  restoreAdminSession: () => Promise<void>;
};

export function useCurrentUser(): BriqUser | null {
  return useAuthStore(selectCurrentUser);
}

function newId() {
  return `u_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function usersPatch(
  users: BriqUser[],
  nextUsers: BriqUser[],
): { users: BriqUser[] } | null {
  return nextUsers !== users ? { users: nextUsers } : null;
}

let restoreInFlight: Promise<void> | null = null;

export async function ensureAuthHydrated() {
  if (typeof window === "undefined") return;
  if (useAuthStore.persist.hasHydrated()) return;
  await useAuthStore.persist.rehydrate();
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      users: [buildAdminUser()],
      sessionUserId: null,

      ensureAdminSeeded() {
        const applySeed = () => {
          const { users } = get();
          const next = withAdminSeed(users);
          const patch = usersPatch(users, next);
          if (patch) set(patch);
          void get().restoreAdminSession();
        };
        if (typeof window !== "undefined" && !useAuthStore.persist.hasHydrated()) {
          void ensureAuthHydrated().then(applySeed);
          return;
        }
        applySeed();
      },

      async restoreAdminSession() {
        if (restoreInFlight) return restoreInFlight;
        restoreInFlight = (async () => {
          try {
            await ensureAuthHydrated();
            const res = await fetch("/api/admin/session", {
              cache: "no-store",
              credentials: "include",
            });
            const data = (await res.json()) as {
              ok?: boolean;
              admin?: boolean;
              user?: { id: string; email: string; name: string; role: "admin" };
            };
            const { users, sessionUserId } = get();
            const nextUsers = withAdminSeed(users);
            if (data.ok && data.admin && data.user) {
              if (nextUsers !== users || sessionUserId !== data.user.id) {
                set({ users: nextUsers, sessionUserId: data.user.id });
              }
              return;
            }
            const current = nextUsers.find((u) => u.id === sessionUserId);
            if (current?.role === "admin") {
              set({ users: nextUsers, sessionUserId: null });
              return;
            }
            const patch = usersPatch(users, nextUsers);
            if (patch) set(patch);
          } catch {
            /* keep the current member session if the check fails */
          } finally {
            restoreInFlight = null;
          }
        })();
        return restoreInFlight;
      },

      currentUser() {
        return selectCurrentUser(get());
      },

      signup({ email, password, name, phone }) {
        get().ensureAdminSeeded();
        const normalized = email.trim().toLowerCase();
        if (!normalized || !normalized.includes("@")) {
          return { ok: false, message: "올바른 이메일을 입력해 주세요." };
        }
        if (normalized === ADMIN_EMAIL) {
          return { ok: false, message: "이 이메일은 사용할 수 없습니다." };
        }
        if (password.length < 6) {
          return { ok: false, message: "비밀번호는 6자 이상이어야 합니다." };
        }
        if (!name.trim()) {
          return { ok: false, message: "이름을 입력해 주세요." };
        }
        if (get().users.some((u) => u.email === normalized)) {
          return { ok: false, message: "이미 가입된 이메일입니다." };
        }

        const user: BriqUser = {
          id: newId(),
          email: normalized,
          name: name.trim(),
          phone: phone?.trim() || undefined,
          role: "member",
          passwordHash: hashPassword(password),
          createdAt: new Date().toISOString(),
        };

        set((s) => ({
          users: [...s.users, user],
          sessionUserId: user.id,
        }));
        return { ok: true };
      },

      login(email, password) {
        get().ensureAdminSeeded();
        const normalized = email.trim().toLowerCase();
        if (normalized === ADMIN_EMAIL) {
          return {
            ok: false,
            message: "관리자 로그인은 서버 확인이 필요합니다.",
          };
        }
        const user = get().users.find((u) => u.email === normalized);
        if (!user || user.passwordHash !== hashPassword(password)) {
          return { ok: false, message: "이메일 또는 비밀번호가 올바르지 않습니다." };
        }
        set({ sessionUserId: user.id });
        return { ok: true };
      },

      async loginAdmin(email, password) {
        const normalized = email.trim().toLowerCase();
        try {
          const res = await fetch("/api/admin/login", {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: normalized, password }),
          });
          const data = (await res.json()) as {
            ok?: boolean;
            message?: string;
            user?: { id: string };
          };
          if (!res.ok || !data.ok || !data.user) {
            return {
              ok: false,
              message: data.message || "이메일 또는 비밀번호가 올바르지 않습니다.",
            };
          }
          set((s) => ({
            users: withAdminSeed(s.users),
            sessionUserId: data.user!.id,
          }));
          return { ok: true };
        } catch {
          return { ok: false, message: "관리자 로그인에 실패했습니다." };
        }
      },

      logout() {
        const current = get().currentUser();
        set({ sessionUserId: null });
        if (current?.role === "admin") {
          void fetch("/api/admin/logout", {
            method: "POST",
            credentials: "include",
          });
        }
      },

      updateProfile(profile) {
        const id = get().sessionUserId;
        if (!id) return;
        set((s) => ({
          users: s.users.map((u) =>
            u.id === id
              ? {
                  ...u,
                  profile,
                  name: profile.name || u.name,
                  phone: profile.phone || u.phone,
                }
              : u,
          ),
        }));
      },
    }),
    {
      name: "briq-auth-v1",
      skipHydration: true,
      merge: (persisted, current) => {
        const p = (persisted ?? {}) as Partial<AuthState>;
        const users = withAdminSeed(
          (p.users ?? current.users).map((u) => ({
            ...u,
            role: u.role ?? (u.email === ADMIN_EMAIL ? "admin" : "member"),
          })),
        );
        return {
          ...current,
          ...p,
          users,
          sessionUserId: p.sessionUserId ?? current.sessionUserId,
        };
      },
    },
  ),
);
