import { type NextRequest } from "next/server";

// Server-side pass-through to the Python API. The browser never sees the API's address or key.
const API = process.env.OSA_API_URL ?? "http://127.0.0.1:8000";

async function forward(request: NextRequest, path: string[]) {
  const url = new URL(`/api/${path.join("/")}`, API);
  url.search = request.nextUrl.search;
  const headers = new Headers();
  const ct = request.headers.get("content-type");
  if (ct) headers.set("content-type", ct);
  if (process.env.OSA_API_KEY) headers.set("x-osa-key", process.env.OSA_API_KEY);
  const body = request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer();
  let upstream: Response;
  try {
    upstream = await fetch(url, { method: request.method, headers, body, cache: "no-store" });
  } catch (e) {
    const reason = e instanceof Error ? `${e.message}${e.cause instanceof Error ? ` (${e.cause.message})` : ""}` : String(e);
    return Response.json({ detail: `API unreachable at ${API}: ${reason}` }, { status: 502 });
  }
  const out = new Headers();
  for (const k of ["content-type", "cache-control", "content-disposition"]) { const v = upstream.headers.get(k); if (v) out.set(k, v); }
  return new Response(upstream.body, { status: upstream.status, headers: out });
}

type Ctx = { params: Promise<{ path: string[] }> };
export async function GET(req: NextRequest, ctx: Ctx) { return forward(req, (await ctx.params).path); }
export async function POST(req: NextRequest, ctx: Ctx) { return forward(req, (await ctx.params).path); }
export async function PUT(req: NextRequest, ctx: Ctx) { return forward(req, (await ctx.params).path); }
export async function PATCH(req: NextRequest, ctx: Ctx) { return forward(req, (await ctx.params).path); }
export async function DELETE(req: NextRequest, ctx: Ctx) { return forward(req, (await ctx.params).path); }
