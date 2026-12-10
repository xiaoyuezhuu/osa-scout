"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, fmt } from "@/lib/api";
import type { Parcel } from "@/lib/types";
import { CATEGORY_LABELS } from "@/lib/types";
import { ScoreRing } from "@/components/Score";

const STATUSES = ["all", "shortlist", "watching", "visited", "rejected"] as const;

export default function Collection() {
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [status, setStatus] = useState<(typeof STATUSES)[number]>("all");
  const [sort, setSort] = useState<"score" | "price" | "perm2" | "newest">("score");

  useEffect(() => { api.parcels().then(setParcels).catch(() => {}); }, []);

  const rows = useMemo(() => {
    let r = parcels.filter((p) => status === "all" || p.status === status);
    const key = (p: Parcel) => sort === "score" ? -(p.risk?.overall.score ?? -1) : sort === "price" ? (p.price_usd ?? Infinity) : sort === "perm2" ? (p.price_usd && p.area_m2 ? p.price_usd / p.area_m2 : Infinity) : -Date.parse(p.created_at);
    r = [...r].sort((a, b) => key(a) - key(b));
    return r;
  }, [parcels, status, sort]);

  return (
    <div className="flex-1 overflow-y-auto scroll-thin">
      <div className="max-w-6xl mx-auto px-6 py-10">
        <p className="eyebrow">The collection</p>
        <div className="flex items-end justify-between gap-6 flex-wrap">
          <h1 className="font-display text-5xl font-light text-beige mt-2">{parcels.length} parcel{parcels.length === 1 ? "" : "s"} under consideration</h1>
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
            return (
              <Link key={p.id} href={`/parcels/${p.id}`} className="panel rounded-xl p-5 hover:border-sage/60 transition group">
                <div className="flex items-start gap-4">
                  <ScoreRing score={r?.overall.score ?? null} level={r?.overall.level ?? "none"} size={64} />
                  <div className="min-w-0 flex-1">
                    <p className="eyebrow">{p.status}{r?.place?.locality ? ` · ${r.place.locality}` : ""}</p>
                    <h2 className="font-display text-2xl leading-tight text-beige group-hover:text-chartreuse transition truncate">{p.name}</h2>
                    <p className="text-[12px] text-mist mt-1">{fmt.usd(p.price_usd)} · {fmt.ha(p.area_m2)} · {fmt.perM2(p.price_usd, p.area_m2)}</p>
                  </div>
                </div>
                <div className="mt-4 flex flex-wrap gap-1.5">
                  {r?.overall.red.map((k) => <span key={k} className="text-[10px] tracking-[0.12em] uppercase px-2 py-0.5 rounded-full border border-risk-red/50 text-risk-red">{CATEGORY_LABELS[k]}</span>)}
                  {r?.overall.amber.map((k) => <span key={k} className="text-[10px] tracking-[0.12em] uppercase px-2 py-0.5 rounded-full border border-risk-amber/40 text-risk-amber">{CATEGORY_LABELS[k]}</span>)}
                  {r && !r.overall.red.length && !r.overall.amber.length && <span className="text-[10px] tracking-[0.12em] uppercase px-2 py-0.5 rounded-full border border-risk-green/40 text-risk-green">clean</span>}
                </div>
                {r && (
                  <p className="mt-3 text-[12px] text-mist">
                    {r.categories.elevation?.data.elevation_m as number} m · {r.categories.slope?.data.slope_pct as number}% slope · {(r.categories.flood?.data.nearest_waterway as { distance_m?: number } | null)?.distance_m ?? "—"} m to water
                  </p>
                )}
                {p.notes && <p className="mt-2 text-[12px] text-dust line-clamp-2 italic">{p.notes}</p>}
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}
