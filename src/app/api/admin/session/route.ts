import { NextResponse } from "next/server";
import { adminEmail, isAdminSessionRequest, readAdminPassword } from "@/lib/admin-secret";

export const runtime = "nodejs";

export async function GET(req: Request) {
  if (!readAdminPassword() || !isAdminSessionRequest(req)) {
    return NextResponse.json({ ok: true, admin: false });
  }
  return NextResponse.json({
    ok: true,
    admin: true,
    user: { id: "admin_briq", email: adminEmail(), name: "Briq Admin", role: "admin" },
  });
}
