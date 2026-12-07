// SINGLE-PAGE MODE: every page route except "/" redirects to "/" (the AI Vision upload scanner).
// Backend proxy (/api/backend), uploaded media (/uploads), Next internals and static files are untouched.
// Delete this file to re-enable all other pages (login, citizen, department, superadmin, vms, ai-vision).
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  return NextResponse.redirect(new URL("/", request.url));
}

export const config = {
  matcher: ["/((?!$|api|uploads|_next|favicon\\.ico|.*\\..*).+)"],
};
