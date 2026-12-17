"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, fmt } from "@/lib/api";
import { AREAS } from "@/lib/types";

interface Settings { max_price: number; min_ha: number; max_ha: number; areas: string[]; land_only: boolean; titled_only: boolean; min_rating: number; allow_repeats: boolean; top_n: number }
interface Pick { listing_id: number; rank: number; rating: number | null; why: string[]; near_miss: number; title: string; price_usd: number | null; area_m2: number | null; price_per_m2: number | null; image: string | null; url: string; area: string | null; place_name: string | null; locality: string | null; lat: number | null; lon: number | null; kind: string; tenure: string; rating_detail: { land: number | null; value: number | null; listing: number; asks: string[] } | null }
interface Edition { id: number; created_at: string; criteria: Settings; summary: { matched: number; located: number; village_only: number; read_now: number; rated: number; picked: number; min_rating: number; best_rating: number | null }; picks: Pick[] }
interface FeedData { settings: Settings; editions: Edition[]; status: { running: boolean; log: string[] } }

async function j<T>(u: string, init?: RequestInit): Promise<T> { const r = await fetch(u, { ...init, headers: { "Content-Type": "application/json" } }); if (!r.ok) throw new Error(await r.text()); return r.json(); }

export default function Feed() {
  const [data, setData] = useState<FeedData | null>(null);
  const [drawer, setDrawer] = useState(false);
  const [s, setS] = useState<Settings | null>(null);
  const [running, setRunning] = useState(false);
  const [log, setLog] = useState<string>("");
  const [saved, setSaved] = useState<Record<number, boolean>>({});
  const poll = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(() => Promise.all([j<FeedData>("/api/feed"), api.parcels().catch(() => [])]).then(([d, ps]) => {
    setData(d); setS((cur) => cur ?? d.settings); setRunning(d.status.running);
    // picks already in the collection show as Saved
    const urls = new Set(ps.map((p) => p.listing_url).filter(Boolean));
    const flags: Record<number, boolean> = {};
    for (const e of d.editions) for (const pk of e.picks) if (urls.has(pk.url)) flags[pk.listing_id] = true;
    setSaved(flags);
  }).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);

  const recommend = async () => {
    if (!s) return;
    setRunning(true); setLog("Starting…");
    await j("/api/feed/run", { method: "POST", body: JSON.stringify(s) });
    const tick = async () => {
      const st = await j<{ running: boolean; log: string[] }>("/api/feed/status");
      setLog(st.log[st.log.length - 1] ?? "");
      if (!st.running) { if (poll.current) clearInterval(poll.current); poll.current = null; setRunning(false); load(); }
    };
    poll.current = setInterval(tick, 3000);
  };

  const saveToCollection = async (p: Pick) => {
    if (p.lat == null || p.lon == null) return;
    await api.createParcel({ name: p.title, lat: p.lat, lon: p.lon, price_usd: p.price_usd, area_m2: p.area_m2, listing_url: p.url, notes: `Feed pick, rated ${p.rating}/10.` });
    setSaved({ ...saved, [p.listing_id]: true });
  };

  const latest = data?.editions[0];
  const picks = latest?.picks.filter((p) => !p.near_miss) ?? [];
  const near = latest?.picks.filter((p) => p.near_miss) ?? [];

  const Card = ({ p, muted = false }: { p: Pick; muted?: boolean }) => {
    const flags = p.why.filter((w) => w.startsWith("Red:") || w.startsWith("Watch:")).map((w) => w.replace(/^(Red|Watch): /, "")).slice(0, 2);
    const red = p.why.some((w) => w.startsWith("Red:"));
    return (
      <article className={`panel rounded-xl overflow-hidden flex flex-col ${muted ? "opacity-75" : ""}`}>
        <Link href={`/?listing=${p.listing_id}`} className="block relative aspect-[4/3] bg-cover bg-center" style={{ backgroundImage: "url(/osa-default.jpg)" }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {p.image && <img src={p.image} alt="" className="absolute inset-0 w-full h-full object-cover opacity-90" loading="lazy" onError={(e) => { e.currentTarget.style.display = "none"; }} />}
          <span className="absolute top-3 left-3 font-display text-4xl leading-none text-beige" style={{ textShadow: "0 1px 10px #000" }}>{p.rating ?? "–"}<span className="text-base text-beige/70">/10</span></span>
          {!muted && <span className="absolute top-3 right-3 text-[10px] tracking-[0.14em] uppercase px-2 py-0.5 rounded-full bg-chartreuse text-ink">#{p.rank}</span>}
        </Link>
        <div className="p-5 flex-1 flex flex-col">
          <p className="eyebrow truncate">{p.place_name || p.locality || p.area || ""}</p>
          <Link href={`/?listing=${p.listing_id}`} className="font-display text-2xl leading-tight text-beige hover:text-chartreuse mt-1 line-clamp-2">{p.title}</Link>
          <p className="text-[13px] text-mist mt-1.5">{fmt.usd(p.price_usd)} · {fmt.ha(p.area_m2)} · {p.price_per_m2 != null ? `$${p.price_per_m2}/m²` : "—"}</p>
          {flags.length > 0 && <p className={`mt-2 text-[12px] leading-snug ${red ? "text-risk-red" : "text-risk-amber"}`}>{flags.join(" · ")}</p>}
          <div className="mt-auto pt-4 flex items-center gap-3 text-[11px] tracking-[0.12em] uppercase">
            <Link href={`/?listing=${p.listing_id}`} className="btn btn-solid !py-1">Open</Link>
            <button onClick={() => saveToCollection(p)} disabled={saved[p.listing_id]} className="btn !py-1">{saved[p.listing_id] ? "Saved" : "Save"}</button>
            <a href={p.url} target="_blank" rel="noreferrer" className="ml-auto text-mist hover:text-chartreuse">Source ↗</a>
          </div>
        </div>
      </article>
    );
  };

  return (
    <div className="flex-1 min-h-0 flex">
      <aside className={`${drawer ? "fixed inset-0 z-30 bg-ink" : "hidden"} md:static md:block md:w-80 md:shrink-0 md:border-r hairline overflow-y-auto scroll-thin p-5 text-[12.5px]`}>
        <div className="flex items-center justify-between"><p className="eyebrow">What you are looking for</p><button className="md:hidden btn !py-0.5" onClick={() => setDrawer(false)}>Done</button></div>
        {s && (
          <div className="mt-3 space-y-4">
            <label className="block"><span className="text-dust">Budget, up to</span><input className="input mt-1" inputMode="numeric" value={s.max_price} onChange={(e) => setS({ ...s, max_price: Number(e.target.value) || 0 })} /></label>
            <div className="flex gap-2">
              <label className="block flex-1"><span className="text-dust">Min ha</span><input className="input mt-1" value={s.min_ha} onChange={(e) => setS({ ...s, min_ha: Number(e.target.value) || 0 })} /></label>
              <label className="block flex-1"><span className="text-dust">Max ha</span><input className="input mt-1" value={s.max_ha} onChange={(e) => setS({ ...s, max_ha: Number(e.target.value) || 0 })} /></label>
            </div>
            <div><span className="text-dust">Areas</span>
              <div className="mt-1.5 flex flex-wrap gap-1.5">{AREAS.map((a) => <button key={a} onClick={() => setS({ ...s, areas: s.areas.includes(a) ? s.areas.filter((x) => x !== a) : [...s.areas, a] })} className={`btn !py-0.5 !px-2.5 !text-[10px] ${s.areas.includes(a) ? "btn-solid" : ""}`}>{a}</button>)}</div>
            </div>
            <label className="flex items-center gap-2 text-mist cursor-pointer"><input type="checkbox" checked={s.land_only} onChange={(e) => setS({ ...s, land_only: e.target.checked })} className="accent-[#d8e27f]" /> land only, no buildings</label>
            <label className="flex items-center gap-2 text-mist cursor-pointer"><input type="checkbox" checked={s.titled_only} onChange={(e) => setS({ ...s, titled_only: e.target.checked })} className="accent-[#d8e27f]" /> only listings that say titled</label>
            <label className="block"><span className="text-dust">Minimum rating · {s.min_rating.toFixed(1)} / 10</span><input type="range" min={5} max={9.5} step={0.5} value={s.min_rating} onChange={(e) => setS({ ...s, min_rating: Number(e.target.value) })} className="w-full accent-[#d8e27f] mt-1" /></label>
            <label className="flex items-center gap-2 text-mist cursor-pointer"><input type="checkbox" checked={s.allow_repeats} onChange={(e) => setS({ ...s, allow_repeats: e.target.checked })} className="accent-[#d8e27f]" /> allow lots picked in earlier weeks</label>
            <button className="btn btn-solid w-full justify-center" onClick={recommend} disabled={running}>{running ? "Reading listings…" : "Recommend now"}</button>
            {running && <p className="text-[11px] text-dust breathe">{log}</p>}
            <p className="text-[11px] text-dust leading-relaxed">Runs every Monday morning, or now.</p>
          </div>
        )}
      </aside>

      <section className="flex-1 overflow-y-auto scroll-thin">
        <div className="max-w-6xl mx-auto px-4 md:px-6 py-6 md:py-8">
          <p className="eyebrow">Feed <button className="md:hidden btn !py-0.5 !px-2.5 ml-2" onClick={() => setDrawer(true)}>Criteria</button></p>
          <h1 className="font-display text-3xl md:text-4xl font-light text-beige mt-1">{latest ? (picks.length ? "This week's picks" : "Nothing cleared the bar this week") : "No picks yet"}</h1>
          {latest && <p className="mt-1 text-[12px] text-dust">{latest.created_at.slice(0, 10)}{latest.summary.village_only ? ` · ${latest.summary.village_only} matching listings have no exact position and were not rated` : ""}</p>}
          {!latest && <p className="mt-4 text-mist">Set your criteria on the left and press Recommend now.</p>}

          {picks.length > 0 && <div className="mt-8 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">{picks.map((p) => <Card key={p.listing_id} p={p} />)}</div>}

          {latest && near.length > 0 && (
            <>
              <p className="eyebrow mt-10">Next best</p>
              <div className="mt-3 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">{near.map((p) => <Card key={p.listing_id} p={p} muted />)}</div>
            </>
          )}

          {data && data.editions.length > 1 && (
            <div className="mt-12">
              <p className="eyebrow">Earlier weeks</p>
              <ul className="mt-2 divide-y divide-[var(--line)] text-[12.5px]">
                {data.editions.slice(1).map((e) => (
                  <li key={e.id} className="py-3">
                    <span className="text-mist">{e.created_at.replace("T", " ")}</span>

                    <span className="ml-3">{e.picks.filter((p) => !p.near_miss).map((p) => <Link key={p.listing_id} href={`/?listing=${p.listing_id}`} className="text-chartreuse hover:underline mr-3">{p.title.slice(0, 40)}{p.title.length > 40 ? "…" : ""} · {p.rating}</Link>)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
