import type { CheckoutProfile } from "@/lib/checkout-profile";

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

/** Public staff mailbox. The admin secret stays on the server. */
export const ADMIN_EMAIL =
  (typeof process !== "undefined" &&
    process.env.NEXT_PUBLIC_ADMIN_EMAIL?.trim().toLowerCase()) ||
  "admin@briq.kr";

export function isAdminUser(user: BriqUser | null | undefined): boolean {
  return user?.role === "admin";
}

export function selectCurrentUser(state: {
  users: BriqUser[];
  sessionUserId: string | null;
}): BriqUser | null {
  if (!state.sessionUserId) return null;
  return state.users.find((u) => u.id === state.sessionUserId) ?? null;
}

export function buildAdminUser(): BriqUser {
  return {
    id: "admin_briq",
    email: ADMIN_EMAIL,
    name: "Briq Admin",
    role: "admin",
    passwordHash: "server-session",
    createdAt: "2026-01-01T00:00:00.000Z",
  };
}

function isAdminRecord(user: BriqUser): boolean {
  return user.role === "admin" || user.email === ADMIN_EMAIL || user.id === "admin_briq";
}

function sanitizedAdmin(user: BriqUser): BriqUser {
  const name = user.name || "Briq Admin";
  if (
    user.id === "admin_briq" &&
    user.email === ADMIN_EMAIL &&
    user.name === name &&
    user.role === "admin" &&
    user.passwordHash === "server-session"
  ) {
    return user;
  }
  return {
    ...user,
    id: "admin_briq",
    email: ADMIN_EMAIL,
    name,
    role: "admin" as const,
    passwordHash: "server-session",
  };
}

function withoutClientAdminSecrets(users: BriqUser[]): BriqUser[] {
  let changed = false;
  const next = users.map((user) => {
    if (!isAdminRecord(user)) return user;
    const cleaned = sanitizedAdmin(user);
    if (cleaned !== user) changed = true;
    return cleaned;
  });
  return changed ? next : users;
}

export function withAdminSeed(users: BriqUser[]): BriqUser[] {
  const cleaned = withoutClientAdminSecrets(users);
  const existingIdx = cleaned.findIndex(isAdminRecord);
  if (existingIdx === -1) return [buildAdminUser(), ...cleaned];
  return cleaned;
}
