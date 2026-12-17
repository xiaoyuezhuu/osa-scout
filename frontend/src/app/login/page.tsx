"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";

function LoginForm() {
  const params = useSearchParams();
  const [pw, setPw] = useState("");
  const [err, setErr] = useState(false);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(false);
    const r = await fetch("/api/auth", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: pw }) });
    setBusy(false);
    // full navigation so the new session cookie is used on a fresh request, not a cached client transition
    if (r.ok) window.location.assign(params.get("next") || "/"); else setErr(true);
  };
  return (
    <form onSubmit={submit} className="w-full max-w-sm">
      <p className="eyebrow">Osa Scout</p>
      <h1 className="font-display text-4xl font-light text-beige mt-2">Private.</h1>
      <input type="password" autoFocus value={pw} onChange={(e) => setPw(e.target.value)} placeholder="Password" className="input mt-6" />
      {err && <p className="mt-2 text-[12px] text-risk-red">That is not it.</p>}
      <button className="btn btn-solid w-full justify-center mt-4" disabled={busy || !pw}>{busy ? "…" : "Enter"}</button>
    </form>
  );
}

export default function Login() {
  return (
    <div className="flex-1 flex items-center justify-center p-6">
      <Suspense fallback={null}><LoginForm /></Suspense>
    </div>
  );
}
