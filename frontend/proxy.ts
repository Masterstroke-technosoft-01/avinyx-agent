// SINGLE-PAGE MODE: every page route except "/", "/login/superadmin" and "/superadmin" redirects to "/" (the AI Vision upload scanner).
// Backend proxy (/api/backend), uploaded media (/uploads), Next internals and static files are untouched.
// Delete this file to re-enable all other pages (login, citizen, department, superadmin, vms, ai-vision).
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  return NextResponse.redirect(new URL("/", request.url));
}

export const config = {
  // /widget, /login/superadmin and /superadmin stay open
  matcher: ["/((?!$|api|uploads|_next|widget$|login/superadmin$|superadmin$|docs$|favicon\\.ico|.*\\..*).+)"],
};
