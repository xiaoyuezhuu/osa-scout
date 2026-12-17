"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, fmt } from "@/lib/api";
import type { Listing, ListingFacets } from "@/lib/types";
import { AREAS, GRADE_LABELS, LAND_TYPES } from "@/lib/types";

const PRICE_BANDS: [string, number | undefined, number | undefined][] = [["any", undefined, undefined], ["≤ $100k", undefined, 100000], ["$100–250k", 100000, 250000], ["$250–500k", 250000, 500000], ["$500k–1M", 500000, 1000000], ["$1M+", 1000000, undefined]];
const AREA_BANDS: [string, number | undefined, number | undefined][] = [["any", undefined, undefined], ["< 0.5 ha", undefined, 5000], ["0.5–2 ha", 5000, 20000], ["2–10 ha", 20000, 100000], ["10 ha+", 100000, undefined]];

export default function Listings() {
  const [rows, setRows] = useState<Listing[] | null>(null);
  const [drawer, setDrawer] = useState(false);
  const [facets, setFacets] = useState<ListingFacets | null>(null);
  const [q, setQ] = useState("");
  const [areas, setAreas] = useState<string[]>(["Osa Peninsula", "Golfito & Pavones"]);
  const [price, setPrice] = useState(0);
  const [area, setArea] = useState(0);
  const [types, setTypes] = useState<string[]>([]);
  const [kind, setKind] = useState("");
  const [tenure, setTenure] = useState("");
  const [located, setLocated] = useState(false);
  const [newOnly, setNewOnly] = useState(false);
  const [source, setSource] = useState("");
  const [sort, setSort] = useState("newest");

  const load = useCallback(() => {
    api.listings({ q, area: areas.length && areas.length < AREAS.length ? areas.join("|") : "", min_price: PRICE_BANDS[price][1], max_price: PRICE_BANDS[price][2], min_m2: AREA_BANDS[area][1], max_m2: AREA_BANDS[area][2],
      land_type: types.join(","), kind, tenure, grade: located ? "parcel,manual" : "", source, sort, has_price: price > 0, new_days: newOnly ? 7 : undefined })
      .then(setRows).catch(() => setRows([]));
  }, [q, areas, price, area, types, kind, tenure, located, newOnly, source, sort]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { api.listingFacets().then(setFacets).catch(() => {}); }, []);

  const loading = rows === null;
  const list = useMemo(() => rows ?? [], [rows]);
  const stats = useMemo(() => ({ n: list.length, located: list.filter((r) => r.location_grade === "parcel" || r.location_grade === "manual").length }), [list]);

  return (
    <div className="flex-1 min-h-0 flex">
      {/* filters */}
      <aside className={`${drawer ? "fixed inset-0 z-30 bg-ink" : "hidden"} md:static md:block md:w-72 md:shrink-0 md:border-r hairline overflow-y-auto scroll-thin p-5 text-[12.5px]`}>
        <div className="flex items-center justify-between"><p className="eyebrow">Filters</p><button className="md:hidden btn !py-0.5" onClick={() => setDrawer(false)}>Done</button></div>
        <input className="input mt-3" placeholder="Search title, place, text" value={q} onChange={(e) => setQ(e.target.value)} />

        <p className="eyebrow mt-5 mb-1.5">Area</p>
        <div className="flex flex-wrap gap-1.5">
          {AREAS.map((a) => <button key={a} onClick={() => setAreas(areas.includes(a) ? areas.filter((x) => x !== a) : [...areas, a])} className={`btn !py-0.5 !px-2.5 !text-[10px] ${areas.includes(a) ? "btn-solid" : ""}`}>{a}{facets?.by_area[a] ? ` · ${facets.by_area[a]}` : ""}</button>)}
        </div>
        <p className="mt-1.5 text-[11px] text-dust">Costa Ballena (Uvita, Ojochal, Dominical) is the northern canton of Osa; off by default.</p>

        <p className="eyebrow mt-5 mb-1.5">Asking price</p>
        <div className="flex flex-wrap gap-1.5">{PRICE_BANDS.map((b, i) => <button key={b[0]} onClick={() => setPrice(i)} className={`btn !py-0.5 !px-2.5 !text-[10px] ${price === i ? "btn-solid" : ""}`}>{b[0]}</button>)}</div>

        <p className="eyebrow mt-5 mb-1.5">Size</p>
        <div className="flex flex-wrap gap-1.5">{AREA_BANDS.map((b, i) => <button key={b[0]} onClick={() => setArea(i)} className={`btn !py-0.5 !px-2.5 !text-[10px] ${area === i ? "btn-solid" : ""}`}>{b[0]}</button>)}</div>

        <p className="eyebrow mt-5 mb-1.5">Land type <span className="text-dust normal-case tracking-normal">· from the listing text</span></p>
        <div className="flex flex-wrap gap-1.5">
          {LAND_TYPES.map((t) => <button key={t} onClick={() => setTypes(types.includes(t) ? types.filter((x) => x !== t) : [...types, t])} className={`btn !py-0.5 !px-2.5 !text-[10px] ${types.includes(t) ? "btn-solid" : ""}`}>{t}{facets?.by_land_type[t] ? ` · ${facets.by_land_type[t]}` : ""}</button>)}
        </div>

        <p className="eyebrow mt-5 mb-1.5">What is on it</p>
        <div className="flex flex-wrap gap-1.5">
          {[["", "any"], ["land", "land only"], ["land+building", "land + building"]].map(([v, l]) => <button key={v} onClick={() => setKind(v)} className={`btn !py-0.5 !px-2.5 !text-[10px] ${kind === v ? "btn-solid" : ""}`}>{l}</button>)}
        </div>

        <p className="eyebrow mt-5 mb-1.5">Tenure <span className="text-dust normal-case tracking-normal">· as stated, verify at Registro</span></p>
        <div className="flex flex-wrap gap-1.5">
          {[["", "any"], ["titled", "titled"], ["concession", "concession / ZMT"], ["unknown", "not stated"]].map(([v, l]) => <button key={v} onClick={() => setTenure(v)} className={`btn !py-0.5 !px-2.5 !text-[10px] ${tenure === v ? "btn-solid" : ""}`}>{l}</button>)}
        </div>

        <label className="mt-5 flex items-center gap-2 text-mist cursor-pointer"><input type="checkbox" checked={newOnly} onChange={(e) => setNewOnly(e.target.checked)} className="accent-[#d8e27f]" /> new in the last 7 days{facets ? ` · ${facets.new_7d}` : ""}</label>
        <label className="mt-2 flex items-center gap-2 text-mist cursor-pointer"><input type="checkbox" checked={located} onChange={(e) => setLocated(e.target.checked)} className="accent-[#d8e27f]" /> only listings with a parcel position</label>

        <p className="eyebrow mt-5 mb-1.5">Source</p>
        <select className="input" value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="">all sources</option>
          {facets && Object.entries(facets.sources).map(([k, v]) => <option key={k} value={k}>{v}{facets.by_source[k] ? ` (${facets.by_source[k]})` : ""}</option>)}
        </select>

        <button className="btn mt-6 w-full justify-center" onClick={() => { setQ(""); setAreas(["Osa Peninsula", "Golfito & Pavones"]); setPrice(0); setArea(0); setTypes([]); setKind(""); setTenure(""); setLocated(false); setNewOnly(false); setSource(""); }}>Clear filters</button>
      </aside>

      {/* results */}
      <section className="flex-1 overflow-y-auto scroll-thin">
        <div className="max-w-6xl mx-auto px-4 md:px-6 py-6 md:py-8">
          <div className="flex items-end justify-between gap-6 flex-wrap">
            <div>
              <p className="eyebrow">Listings <button className="md:hidden btn !py-0.5 !px-2.5 ml-2" onClick={() => setDrawer(true)}>Filters</button></p>
              <h1 className="font-display text-3xl md:text-4xl font-light text-beige mt-1">{loading ? "Searching…" : `${stats.n} match${stats.n === 1 ? "" : "es"}`} <span className="text-mist text-xl md:text-2xl">· {stats.located} with a parcel position</span></h1>
            </div>
            <div className="flex items-center gap-3 text-[11px] tracking-[0.14em] uppercase">
              <select value={sort} onChange={(e) => setSort(e.target.value)} className="bg-transparent text-mist outline-none">
                <option value="newest">newest</option><option value="price">price ↑</option><option value="price_desc">price ↓</option><option value="ppm2">$/m² ↑</option><option value="area">largest</option>
              </select>
            </div>
          </div>
          {facets && facets.total === 0 && <p className="mt-8 text-mist">No listings on file yet. The nightly crawl fills this page; to run it now: <code className="text-beige/80">cd backend && .venv/bin/python -m osa.scrape</code></p>}

          <div className="mt-8 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5 auto-rows-fr">
            {list.map((l) => (
              <article key={l.id} className="panel rounded-xl overflow-hidden flex flex-col h-full">
                {/* fixed 4:3 frame; the default photo sits underneath so a slow or missing listing photo never leaves a blank box */}
                <Link href={`/?listing=${l.id}`} className="block relative aspect-[4/3] shrink-0 bg-ink-3 bg-cover bg-center" style={{ backgroundImage: "url(/osa-default.jpg)" }}>
                  {l.image && (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img src={l.image} alt="" className="absolute inset-0 w-full h-full object-cover opacity-90" loading="lazy"
                      onError={(e) => { e.currentTarget.style.display = "none"; }} />
                  )}
                  <span className="absolute inset-x-0 bottom-0 h-12 bg-gradient-to-t from-ink/70 to-transparent pointer-events-none" />
                  <span className={`absolute top-2 left-2 text-[10px] tracking-[0.12em] uppercase px-2 py-0.5 rounded-full bg-ink/70 ${l.location_grade === "parcel" || l.location_grade === "manual" ? "text-chartreuse" : l.location_grade === "locality" ? "text-risk-amber" : "text-dust"}`}>{GRADE_LABELS[l.location_grade]}</span>
                  {l.risk?.overall && <span className={`absolute top-2 right-2 dot dot-${l.risk.overall.level}`} />}
                  {l.is_new && <span className="absolute bottom-2 left-2 text-[10px] tracking-[0.14em] uppercase px-2 py-0.5 rounded-full bg-chartreuse text-ink">new</span>}
                  {!l.image && <span className="absolute bottom-2 right-2 text-[9px] tracking-[0.12em] uppercase text-beige/70 bg-ink/60 px-1.5 rounded">no photo in listing</span>}
                </Link>
                <div className="p-4 flex-1 flex flex-col min-h-0">
                  <p className="eyebrow truncate">{l.area ?? l.canton ?? "—"}{l.place_name ? ` · ${l.place_name}` : l.locality ? ` · ${l.locality}` : ""}</p>
                  <Link href={`/?listing=${l.id}`} className="font-display text-xl leading-tight text-beige hover:text-chartreuse transition mt-1 line-clamp-2 min-h-[2.5em]">{l.title}</Link>
                  <p className="text-[12.5px] text-mist mt-1.5 truncate">{fmt.usd(l.price_usd)} · {fmt.ha(l.area_m2)} · {fmt.perM2(l.price_usd, l.area_m2)}</p>
                  <div className="mt-2 flex flex-wrap gap-1 h-6 overflow-hidden">
                    <span className="text-[10px] tracking-[0.1em] uppercase px-1.5 py-0.5 rounded border border-line text-mist whitespace-nowrap">{l.kind === "land+building" ? "land + building" : l.kind}</span>
                    {l.tenure !== "unknown" && <span className={`text-[10px] tracking-[0.1em] uppercase px-1.5 py-0.5 rounded border whitespace-nowrap ${l.tenure === "titled" ? "border-risk-green/40 text-risk-green" : "border-risk-amber/40 text-risk-amber"}`}>{l.tenure}</span>}
                    {l.land_types.map((t) => <span key={t} className="text-[10px] tracking-[0.1em] uppercase px-1.5 py-0.5 rounded border border-line text-dust whitespace-nowrap">{t}</span>)}
                  </div>
                  <div className="mt-auto pt-3 flex items-center justify-between text-[11px] tracking-[0.12em] uppercase">
                    <span className="text-dust truncate">{facets?.sources[l.source] ?? l.source}</span>
                    <span className="flex gap-3 shrink-0"><Link href={`/?listing=${l.id}`} className="text-chartreuse hover:underline">Map</Link><a href={l.url} target="_blank" rel="noreferrer" className="text-mist hover:text-chartreuse">Source ↗</a></span>
                  </div>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
