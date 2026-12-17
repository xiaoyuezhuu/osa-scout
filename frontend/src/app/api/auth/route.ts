import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE, gateEnabled, sessionToken } from "@/lib/auth";

export async function POST(request: NextRequest) {
  if (!gateEnabled()) return NextResponse.json({ ok: true, gate: false });
  const { password } = (await request.json().catch(() => ({}))) as { password?: string };
  if (!password || password !== process.env.OSA_SITE_PASSWORD) {
    await new Promise((r) => setTimeout(r, 800)); // slow down guessing
    return NextResponse.json({ ok: false }, { status: 401 });
  }
  // Secure only when the request really came over https (Railway terminates TLS and sets x-forwarded-proto)
  const secure = request.headers.get("x-forwarded-proto") === "https" || request.nextUrl.protocol === "https:";
  const res = NextResponse.json({ ok: true });
  res.cookies.set(SESSION_COOKIE, await sessionToken(), { httpOnly: true, sameSite: "lax", secure, path: "/", maxAge: 60 * 60 * 24 * 90 });
  return res;
}

export async function DELETE() {
  const res = NextResponse.json({ ok: true });
  res.cookies.set(SESSION_COOKIE, "", { path: "/", maxAge: 0 });
  return res;
}
