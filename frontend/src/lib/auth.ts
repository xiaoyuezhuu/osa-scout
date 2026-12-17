// Single-password gate for a personal site. The session cookie carries an HMAC of the password with a
// server secret, so the password itself never lives in the browser. Both run on Web Crypto.
export const SESSION_COOKIE = "osa_session";

export function gateEnabled(): boolean {
  return Boolean(process.env.OSA_SITE_PASSWORD);
}

export async function sessionToken(): Promise<string> {
  const secret = process.env.OSA_SESSION_SECRET || process.env.OSA_SITE_PASSWORD || "";
  const data = new TextEncoder().encode(`osa-scout|${process.env.OSA_SITE_PASSWORD}`);
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, data);
  return Array.from(new Uint8Array(sig)).map((b) => b.toString(16).padStart(2, "0")).join("");
}
