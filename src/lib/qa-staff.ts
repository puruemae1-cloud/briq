import {
  adminPasswordMatches,
  isAdminSessionRequest,
  readAdminPassword,
} from "@/lib/admin-secret";

/**
 * Staff access for Q&A. Accepts either:
 * - HttpOnly admin session cookie from POST /api/admin/login
 * - x-briq-staff header equal to the server-only ADMIN_PASSWORD
 * Fails closed when ADMIN_PASSWORD is unset.
 */
export function isStaffRequest(req: Request) {
  if (!readAdminPassword()) return false;
  if (isAdminSessionRequest(req)) return true;
  const sent = req.headers.get("x-briq-staff")?.trim() ?? "";
  if (!sent) return false;
  return adminPasswordMatches(sent);
}
