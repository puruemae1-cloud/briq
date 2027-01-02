import { NextResponse } from "next/server";
import {
  adminEmail,
  adminPasswordMatches,
  adminSessionCookieHeader,
  createAdminSessionValue,
  readAdminPassword,
} from "@/lib/admin-secret";

export const runtime = "nodejs";

export async function POST(req: Request) {
  if (!readAdminPassword()) {
    return NextResponse.json(
      { ok: false, message: "관리자 로그인을 사용할 수 없습니다." },
      { status: 503 },
    );
  }

  let body: { email?: string; password?: string };
  try {
    body = (await req.json()) as typeof body;
  } catch {
    return NextResponse.json({ ok: false, message: "잘못된 요청입니다." }, { status: 400 });
  }

  const email = body.email?.trim().toLowerCase() ?? "";
  const password = body.password ?? "";
  if (email !== adminEmail() || !adminPasswordMatches(password)) {
    return NextResponse.json(
      { ok: false, message: "이메일 또는 비밀번호가 올바르지 않습니다." },
      { status: 401 },
    );
  }

  const session = createAdminSessionValue();
  if (!session) {
    return NextResponse.json(
      { ok: false, message: "관리자 로그인을 사용할 수 없습니다." },
      { status: 503 },
    );
  }

  const res = NextResponse.json({
    ok: true,
    user: { id: "admin_briq", email: adminEmail(), name: "Briq Admin", role: "admin" },
  });
  res.headers.set("Set-Cookie", adminSessionCookieHeader(session));
  return res;
}
