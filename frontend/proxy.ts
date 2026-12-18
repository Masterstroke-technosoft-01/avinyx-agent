// SINGLE-PAGE MODE: every page route except "/", "/login/superadmin" and "/superadmin" redirects to "/" (the AI Vision upload scanner).
// Backend proxy (/api/backend, /api/v1): passed through, with the visitor's address added for the backend's rate limits.
// Uploaded media (/uploads), Next internals and static files are untouched.
// Delete the redirect below to re-enable all other pages (login, citizen, department, superadmin, vms, ai-vision).
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

/** Visitor address. Cloudflare's header can't be faked through the tunnel; otherwise the last x-forwarded-for entry. */
function clientIp(request: NextRequest): string {
  const cf = request.headers.get("cf-connecting-ip")?.trim();
  if (cf) return cf;
  const forwarded = (request.headers.get("x-forwarded-for") || "").split(",").map((s) => s.trim()).filter(Boolean);
  return forwarded.at(-1) || "unknown";
}

export function proxy(request: NextRequest) {
  if (request.nextUrl.pathname.startsWith("/api/")) {
    const headers = new Headers(request.headers);
    headers.set("x-civic-client-ip", clientIp(request)); // replaces any value the browser sent
    return NextResponse.next({ request: { headers } });
  }
  return NextResponse.redirect(new URL("/", request.url));
}

export const config = {
  // /widget, /login/superadmin and /superadmin stay open
  matcher: [
    "/api/backend/:path*",
    "/api/v1/:path*",
    "/((?!$|api|uploads|_next|widget$|login/superadmin$|superadmin$|docs$|favicon\\.ico|.*\\..*).+)",
  ],
};
