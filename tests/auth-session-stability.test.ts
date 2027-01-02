import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  ADMIN_EMAIL,
  buildAdminUser,
  selectCurrentUser,
  withAdminSeed,
} from "../src/lib/auth-admin-seed.ts";

describe("admin session store stability", () => {
  it("keeps the same users array when the admin seed is already clean", () => {
    const users = withAdminSeed([]);
    assert.equal(withAdminSeed(users), users);
    const admin = users.find((u) => u.role === "admin");
    assert.ok(admin);
    assert.equal(admin?.passwordHash, "server-session");
    assert.equal(admin?.email, ADMIN_EMAIL);
    assert.equal(withAdminSeed(users)[0], admin);
  });

  it("rewrites a dirty admin record once, then stays referentially stable", () => {
    const dirty = [
      {
        ...buildAdminUser(),
        passwordHash: "legacy-client-hash",
      },
    ];
    const cleaned = withAdminSeed(dirty);
    assert.notEqual(cleaned, dirty);
    assert.equal(cleaned[0]?.passwordHash, "server-session");
    assert.equal(withAdminSeed(cleaned), cleaned);
  });

  it("returns the same current-user object when the users array is unchanged", () => {
    const users = withAdminSeed([]);
    const state = { users, sessionUserId: "admin_briq" };
    const first = selectCurrentUser(state);
    const second = selectCurrentUser({
      users: withAdminSeed(users),
      sessionUserId: "admin_briq",
    });
    assert.equal(first, second);
    assert.equal(first?.role, "admin");
  });

  it("does not treat a logged-out session as an admin user", () => {
    const users = withAdminSeed([]);
    assert.equal(selectCurrentUser({ users, sessionUserId: null }), null);
  });
});
