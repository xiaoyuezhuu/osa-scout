import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE, gateEnabled, sessionToken } from "@/lib/auth";

// Everything is behind the password when OSA_SITE_PASSWORD is set; locally, with no password, nothing changes.
export async function proxy(request: NextRequest) {
  if (!gateEnabled()) return NextResponse.next();
  const { pathname } = request.nextUrl;
  if (pathname === "/login" || pathname === "/api/auth" || pathname.startsWith("/_next") || pathname === "/favicon.ico" || pathname.startsWith("/maplibre/") || pathname === "/osa-default.jpg") {
    return NextResponse.next();
  }
  const ok = request.cookies.get(SESSION_COOKIE)?.value === (await sessionToken());
  if (ok) return NextResponse.next();
  if (pathname.startsWith("/api/")) return NextResponse.json({ detail: "sign in first" }, { status: 401 });
  const url = request.nextUrl.clone();
  url.pathname = "/login";
  url.searchParams.set("next", pathname + request.nextUrl.search);
  return NextResponse.redirect(url);
}

export const config = { matcher: ["/((?!_next/static|_next/image).*)"] };
