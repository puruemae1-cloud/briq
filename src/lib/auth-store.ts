"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { CheckoutProfile } from "@/lib/checkout-profile";
import { hashPassword } from "@/lib/password-hash";

export { hashPassword };

export type UserRole = "member" | "admin";

export type BriqUser = {
  id: string;
  email: string;
  name: string;
  phone?: string;
  role: UserRole;
  /** Demo password hash — replace with real auth server later */
  passwordHash: string;
  createdAt: string;
  profile?: CheckoutProfile;
};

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

/** Public staff mailbox. The password lives only in server env ADMIN_PASSWORD. */
export const ADMIN_EMAIL =
  (typeof process !== "undefined" &&
    process.env.NEXT_PUBLIC_ADMIN_EMAIL?.trim().toLowerCase()) ||
  "admin@briq.kr";

export function isAdminUser(user: BriqUser | null | undefined): boolean {
  return user?.role === "admin";
}

function newId() {
  return `u_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function buildAdminUser(): BriqUser {
  return {
    id: "admin_briq",
    email: ADMIN_EMAIL,
    name: "Briq Admin",
    role: "admin",
    passwordHash: "server-session",
    createdAt: "2026-01-01T00:00:00.000Z",
  };
}

function withoutClientAdminSecrets(users: BriqUser[]): BriqUser[] {
  return users.map((u) =>
    u.role === "admin" || u.email === ADMIN_EMAIL || u.id === "admin_briq"
      ? {
          ...u,
          id: "admin_briq",
          email: ADMIN_EMAIL,
          name: u.name || "Briq Admin",
          role: "admin" as const,
          passwordHash: "server-session",
        }
      : u,
  );
}

function withAdminSeed(users: BriqUser[]): BriqUser[] {
  const cleaned = withoutClientAdminSecrets(users);
  const existingIdx = cleaned.findIndex(
    (u) => u.role === "admin" || u.email === ADMIN_EMAIL || u.id === "admin_briq",
  );
  if (existingIdx === -1) return [buildAdminUser(), ...cleaned];
  return cleaned;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      users: [buildAdminUser()],
      sessionUserId: null,

      ensureAdminSeeded() {
        const { users } = get();
        const next = withAdminSeed(users);
        if (next !== users) set({ users: next });
        void get().restoreAdminSession();
      },

      async restoreAdminSession() {
        try {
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
            set({ users: nextUsers, sessionUserId: data.user.id });
            return;
          }
          const current = nextUsers.find((u) => u.id === sessionUserId);
          if (current?.role === "admin") {
            set({ users: nextUsers, sessionUserId: null });
            return;
          }
          if (nextUsers !== users) set({ users: nextUsers });
        } catch {
          /* keep the current member session if the check fails */
        }
      },

      currentUser() {
        const { users, sessionUserId } = get();
        if (!sessionUserId) return null;
        return users.find((u) => u.id === sessionUserId) ?? null;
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
