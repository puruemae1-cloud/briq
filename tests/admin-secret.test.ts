import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { describe, it, beforeEach, afterEach } from "node:test";
import {
  adminPasswordMatches,
  adminSessionCookieHeader,
  adminSessionValid,
  createAdminSessionValue,
  isAdminSessionRequest,
  readAdminPassword,
} from "../src/lib/admin-secret.ts";

const DUMMY = "dummy-admin-secret-for-tests";

function isStaffRequest(req: Request) {
  if (!readAdminPassword()) return false;
  if (isAdminSessionRequest(req)) return true;
  const sent = req.headers.get("x-briq-staff")?.trim() ?? "";
  if (!sent) return false;
  return adminPasswordMatches(sent);
}

describe("admin secret", () => {
  const original = process.env.ADMIN_PASSWORD;

  beforeEach(() => {
    process.env.ADMIN_PASSWORD = DUMMY;
  });

  afterEach(() => {
    if (original === undefined) delete process.env.ADMIN_PASSWORD;
    else process.env.ADMIN_PASSWORD = original;
  });

  it("fails closed when ADMIN_PASSWORD is missing", () => {
    delete process.env.ADMIN_PASSWORD;
    assert.equal(readAdminPassword(), null);
    assert.equal(adminPasswordMatches(DUMMY), false);
    assert.equal(createAdminSessionValue(), null);
    const req = new Request("https://example.test/api/qa", {
      headers: { "x-briq-staff": DUMMY },
    });
    assert.equal(isStaffRequest(req), false);
  });

  it("accepts the dummy password and rejects a wrong one", () => {
    assert.equal(adminPasswordMatches(DUMMY), true);
    assert.equal(adminPasswordMatches("wrong-dummy-password"), false);
    assert.equal(adminPasswordMatches(""), false);
  });

  it("round-trips a signed admin session cookie", () => {
    const token = createAdminSessionValue();
    assert.ok(token);
    assert.equal(adminSessionValid(token!), true);
    assert.equal(adminSessionValid("v1.1.abcd.deadbeef"), false);
    const cookie = adminSessionCookieHeader(token!);
    assert.match(cookie, /HttpOnly/);
    assert.match(cookie, /SameSite=Lax/);
    const req = new Request("https://example.test/api/admin/session", {
      headers: { cookie: `briq-admin-session=${encodeURIComponent(token!)}` },
    });
    assert.equal(isAdminSessionRequest(req), true);
    assert.equal(isStaffRequest(req), true);
  });

  it("accepts the staff header only when it matches ADMIN_PASSWORD", () => {
    const ok = new Request("https://example.test/api/qa", {
      headers: { "x-briq-staff": DUMMY },
    });
    const bad = new Request("https://example.test/api/qa", {
      headers: { "x-briq-staff": "wrong-dummy-password" },
    });
    const hashed = new Request("https://example.test/api/qa", {
      headers: { "x-briq-staff": "demo_deadbeef" },
    });
    assert.equal(isStaffRequest(ok), true);
    assert.equal(isStaffRequest(bad), false);
    assert.equal(isStaffRequest(hashed), false);
  });
});

describe("admin secret guard", () => {
  it("passes on the current repository", () => {
    const result = spawnSync(
      "python3",
      ["scripts/check-admin-secret.py", "--fail"],
      { cwd: path.resolve("."), encoding: "utf8" },
    );
    assert.equal(result.status, 0, result.stdout + result.stderr);
  });

  it("keeps qa-staff fail-closed and free of source fallbacks", () => {
    const staff = readFileSync("src/lib/qa-staff.ts", "utf8");
    assert.match(staff, /readAdminPassword\(\)/);
    assert.match(staff, /adminPasswordMatches/);
    assert.doesNotMatch(staff, /\|\|\s*["'][^"']+["']/);
    const clientAuth = readFileSync("src/lib/auth-store.ts", "utf8");
    const clientQa = readFileSync("src/lib/qa-store.ts", "utf8");
    assert.doesNotMatch(clientAuth, /process\.env\.(?:NEXT_PUBLIC_)?ADMIN_PASSWORD/);
    assert.doesNotMatch(clientQa, /process\.env\.(?:NEXT_PUBLIC_)?ADMIN_PASSWORD|x-briq-staff/);
  });

  it("fails on a dummy hardcoded fallback fixture", () => {
    const dir = mkdtempSync(path.join(tmpdir(), "briq-admin-guard-"));
    mkdirSync(path.join(dir, "src"));
    writeFileSync(
      path.join(dir, "src", "leak.ts"),
      'export const ADMIN_PASSWORD = process.env.NEXT_PUBLIC_ADMIN_PASSWORD || "dummy-fixture-password";\n',
    );
    writeFileSync(path.join(dir, ".env.example"), "ADMIN_PASSWORD=dummy-fixture-password\n");
    const result = spawnSync(
      "python3",
      ["scripts/check-admin-secret.py", "--fail", "--root", dir],
      { cwd: path.resolve("."), encoding: "utf8" },
    );
    assert.notEqual(result.status, 0);
    assert.match(result.stdout, /NEXT_PUBLIC_ADMIN_PASSWORD|hardcoded fallback|must be empty/);
    assert.doesNotMatch(result.stdout, /BriqAdmin/);
  });
});
