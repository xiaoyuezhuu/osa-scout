"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api, fmt } from "@/lib/api";
import type { Parcel } from "@/lib/types";
import { ScoreRing } from "@/components/Score";

const STATUSES = ["all", "shortlist", "watching", "visited", "rejected"] as const;

export default function Collection() {
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [status, setStatus] = useState<(typeof STATUSES)[number]>("all");
  const [sort, setSort] = useState<"score" | "price" | "perm2" | "newest">("score");
  const [menu, setMenu] = useState<number | null>(null);
  const [copied, setCopied] = useState<number | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => { api.parcels().then(setParcels).catch(() => {}); }, []);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(null); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const share = async (p: Parcel) => {
    // the link is built from wherever the site is served, so it keeps working once it is online
    const url = `${window.location.origin}/parcels/${p.id}`;
    const nav = navigator as Navigator & { share?: (d: { title: string; url: string }) => Promise<void> };
    try {
      const touch = window.matchMedia("(pointer: coarse)").matches;
      if (touch && nav.share) await nav.share({ title: `${p.name} · Osa Scout`, url });
      else await navigator.clipboard.writeText(url);
      setCopied(p.id); setTimeout(() => setCopied(null), 2000);
    } catch { /* user dismissed the share sheet */ }
    setMenu(null);
  };

  const remove = async (p: Parcel) => {
    if (!confirm(`Remove “${p.name}” from the collection?`)) return;
    await api.deleteParcel(p.id);
    setParcels((ps) => ps.filter((x) => x.id !== p.id));
    setMenu(null);
  };
  const changeStatus = async (p: Parcel, status: Parcel["status"]) => {
    const u = await api.patchParcel(p.id, { status });
    setParcels((ps) => ps.map((x) => (x.id === p.id ? u : x)));
    setMenu(null);
  };

  const rows = useMemo(() => {
    let r = parcels.filter((p) => status === "all" || p.status === status);
    const key = (p: Parcel) => sort === "score" ? -(p.risk?.overall.score ?? -1) : sort === "price" ? (p.price_usd ?? Infinity) : sort === "perm2" ? (p.price_usd && p.area_m2 ? p.price_usd / p.area_m2 : Infinity) : -Date.parse(p.created_at);
    r = [...r].sort((a, b) => key(a) - key(b));
    return r;
  }, [parcels, status, sort]);

  return (
    <div className="flex-1 overflow-y-auto scroll-thin">
      <div className="max-w-6xl mx-auto px-4 md:px-6 py-6 md:py-10">
        <p className="eyebrow">The collection</p>
        <div className="flex items-end justify-between gap-6 flex-wrap">
          <h1 className="font-display text-3xl md:text-5xl font-light text-beige mt-2">{parcels.length} parcel{parcels.length === 1 ? "" : "s"} under consideration</h1>
          <div className="flex gap-4 text-[11px] tracking-[0.14em] uppercase">
            <div className="flex gap-1">{STATUSES.map((s) => <button key={s} onClick={() => setStatus(s)} className={`px-2 py-1 ${status === s ? "text-chartreuse" : "text-dust hover:text-mist"}`}>{s}</button>)}</div>
            <select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} className="bg-transparent text-mist outline-none">
              <option value="score">by score</option><option value="price">by price</option><option value="perm2">by $/m²</option><option value="newest">newest</option>
            </select>
          </div>
        </div>

        {rows.length === 0 && <p className="mt-10 text-mist">Nothing here yet. <Link href="/" className="text-chartreuse">Open the map</Link> and save a parcel.</p>}

        <div className="mt-10 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {rows.map((p) => {
            const r = p.risk;
            const place = r?.place?.locality ?? r?.place?.district ?? fmt.coord(p.lat, p.lon);
            return (
              <div key={p.id} className={`panel rounded-xl p-5 relative hover:border-sage/60 transition group ${menu === p.id ? "z-30" : "z-0"}`}>
                {copied === p.id && <span className="absolute top-4 right-12 text-[10px] tracking-[0.14em] uppercase text-chartreuse">link copied</span>}
                <div className="absolute top-3 right-3" ref={menu === p.id ? menuRef : null}>
                  <button onClick={(e) => { e.preventDefault(); setMenu(menu === p.id ? null : p.id); }} aria-label="Parcel menu" className="w-8 h-8 rounded-full text-mist hover:text-beige hover:bg-ink-3 transition text-lg leading-none">⋯</button>
                  {menu === p.id && (
                    <div className="absolute right-0 mt-1 w-48 panel rounded-md py-1 text-[12px] z-40 shadow-[0_12px_30px_rgba(0,0,0,0.6)]">
                      <Link href={`/parcels/${p.id}`} className="block px-3 py-1.5 text-beige hover:bg-ink-3">Open</Link>
                      <button onClick={() => share(p)} className="w-full text-left px-3 py-1.5 text-beige hover:bg-ink-3">Share link</button>
                      <div className="border-t hairline my-1" />
                      {(["shortlist", "watching", "visited", "rejected"] as Parcel["status"][]).filter((st) => st !== p.status).map((st) => (
                        <button key={st} onClick={() => changeStatus(p, st)} className="w-full text-left px-3 py-1.5 text-mist hover:bg-ink-3 hover:text-beige capitalize">Mark {st}</button>
                      ))}
                      <div className="border-t hairline my-1" />
                      <button onClick={() => remove(p)} className="w-full text-left px-3 py-1.5 text-risk-red hover:bg-ink-3">Remove from collection</button>
                    </div>
                  )}
                </div>
                <Link href={`/parcels/${p.id}`} className="flex items-start gap-4 pr-8">
                  <ScoreRing score={r?.overall.score ?? null} level={r?.overall.level ?? "none"} size={64} />
                  <div className="min-w-0 flex-1">
                    <p className="eyebrow truncate">{p.status} · {place}</p>
                    <h2 className="font-display text-2xl leading-tight text-beige group-hover:text-chartreuse transition line-clamp-2">{p.name}</h2>
                    <p className="text-[12.5px] text-mist mt-1.5">{fmt.usd(p.price_usd)} · {fmt.ha(p.area_m2)} · {fmt.perM2(p.price_usd, p.area_m2)}</p>
                  </div>
                </Link>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
