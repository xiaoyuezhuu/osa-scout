"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, fmt } from "@/lib/api";
import type { Level, Parcel, RiskReport } from "@/lib/types";
import { CATEGORY_LABELS } from "@/lib/types";
import { Dot } from "@/components/Score";

/* ---------- safe accessors: a saved report may be partial (an upstream call failed) ---------- */
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const cat = (r: RiskReport | null | undefined, k: string) => r?.categories?.[k];
const data = (r: RiskReport | null | undefined, k: string) => (cat(r, k)?.data ?? {}) as Record<string, unknown>;
const sub = (r: RiskReport | null | undefined, k: string, key: string): Record<string, unknown> => {
  const v = data(r, k)[key];
  return v && typeof v === "object" ? (v as Record<string, unknown>) : {};
};
const modelsWetter = (r: RiskReport | null | undefined) => {
  const c = r?.climate;
  if (!c || c.error || !c.models) return null;
  return `${c.models_wetter}/${Object.keys(c.models).length}`;
};

/* ---------- the owner's criteria, read from each report ---------- */
type Verdict = "yes" | "no" | "partly" | "unknown";
interface Criterion { label: string; target: string; value: (p: Parcel) => string; verdict: (p: Parcel) => Verdict }

const CRITERIA: Criterion[] = [
  { label: "Elevation", target: "200–400 m", value: (p) => { const z = num(data(p.risk, "elevation").elevation_m); return z == null ? "—" : `${Math.round(z)} m`; },
    verdict: (p) => { const z = num(data(p.risk, "elevation").elevation_m); return z == null ? "unknown" : z >= 200 && z <= 400 ? "yes" : z >= 100 && z <= 600 ? "partly" : "no"; } },
  { label: "Slope", target: "5–15 %", value: (p) => { const s = num(data(p.risk, "slope").slope_pct); return s == null ? "—" : `${Math.round(s)} %`; },
    verdict: (p) => { const s = num(data(p.risk, "slope").slope_pct); return s == null ? "unknown" : s >= 3 && s <= 15 ? "yes" : s <= 30 ? "partly" : "no"; } },
  { label: "Position", target: "ridge or convex", value: (p) => String(data(p.risk, "slope").landform ?? "—"),
    verdict: (p) => { const l = String(data(p.risk, "slope").landform ?? ""); return !l ? "unknown" : l.startsWith("ridge") ? "yes" : l.startsWith("valley") ? "no" : "partly"; } },
  { label: "Distance to water", target: "≥ 300 m", value: (p) => { const d = num(sub(p.risk, "flood", "nearest_waterway").distance_m); return d == null ? "—" : `${Math.round(d)} m`; },
    verdict: (p) => { const d = num(sub(p.risk, "flood", "nearest_waterway").distance_m); return d == null ? "unknown" : d >= 300 ? "yes" : d >= 100 ? "partly" : "no"; } },
  { label: "CNE flood mapping", target: "none", value: (p) => { const z = data(p.risk, "flood").cne_zones; return Array.isArray(z) && z.length ? `${z.length} zone${z.length > 1 ? "s" : ""}` : cat(p.risk, "flood") ? "none" : "—"; },
    verdict: (p) => { const z = data(p.risk, "flood").cne_zones; return !cat(p.risk, "flood") ? "unknown" : Array.isArray(z) && z.length ? "no" : "yes"; } },
  { label: "Landslide", target: "low", value: (p) => cat(p.risk, "landslide")?.headline ?? "—", verdict: (p) => lv(cat(p.risk, "landslide")?.level) },
  { label: "Soil", target: "< 30 % clay", value: (p) => { const c = num(data(p.risk, "soil").clay); return c == null ? "—" : `${c} % clay`; },
    verdict: (p) => { const c = num(data(p.risk, "soil").clay); return c == null ? "unknown" : c < 30 ? "yes" : c < 40 ? "partly" : "no"; } },
  { label: "Protected areas", target: "outside, > 500 m", value: (p) => cat(p.risk, "protected")?.headline ?? "—", verdict: (p) => lv(cat(p.risk, "protected")?.level) },
  { label: "Maritime zone", target: "outside 200 m", value: (p) => cat(p.risk, "coast")?.headline ?? "—", verdict: (p) => lv(cat(p.risk, "coast")?.level) },
  { label: "Main road", target: "≤ 2 km", value: (p) => { const d = num(sub(p.risk, "access", "main_road").distance_m); return d == null ? "—" : `${(d / 1000).toFixed(1)} km`; },
    verdict: (p) => { const d = num(sub(p.risk, "access", "main_road").distance_m); return d == null ? "unknown" : d <= 2000 ? "yes" : d <= 5000 ? "partly" : "no"; } },
  { label: "Named in CNE lists", target: "no", value: (p) => { const f = Array.from(new Set((p.risk?.named_zone_flags ?? []).map((x) => x.zone))); return f.length ? f.join(", ") : p.risk ? "no" : "—"; },
    verdict: (p) => (!p.risk ? "unknown" : (p.risk.named_zone_flags ?? []).length ? "no" : "yes") },
  { label: "Active fault", target: "> 10 km", value: (p) => { const d = num(sub(p.risk, "seismic", "nearest_active_fault").distance_km); return d == null ? "—" : `${d} km`; },
    verdict: (p) => { const d = num(sub(p.risk, "seismic", "nearest_active_fault").distance_km); return d == null ? "unknown" : d > 10 ? "yes" : d > 2 ? "partly" : "no"; } },
];
function lv(l: Level | undefined): Verdict { return !l || l === "none" ? "unknown" : l === "green" ? "yes" : l === "amber" ? "partly" : "no"; }
const VERDICT_GLYPH: Record<Verdict, { g: string; c: string }> = { yes: { g: "✓", c: "text-risk-green" }, partly: { g: "~", c: "text-risk-amber" }, no: { g: "✗", c: "text-risk-red" }, unknown: { g: "·", c: "text-dust" } };

/* ---------- numeric rows; lower is better unless flagged ---------- */
interface NumRow { label: string; get: (p: Parcel) => number | null; fmt: (v: number) => string; higherBetter?: boolean; neutral?: boolean }
const NUMBERS: NumRow[] = [
  { label: "Asking price", get: (p) => p.price_usd, fmt: (v) => fmt.usd(v) },
  { label: "Size", get: (p) => p.area_m2, fmt: (v) => fmt.ha(v), higherBetter: true },
  { label: "Price per m²", get: (p) => (p.price_usd && p.area_m2 ? p.price_usd / p.area_m2 : null), fmt: (v) => `$${v.toFixed(1)}` },
  { label: "Overall score", get: (p) => p.risk?.overall?.score ?? null, fmt: (v) => `${v} / 100`, higherBetter: true },
  { label: "Height above channel", get: (p) => num(data(p.risk, "flood").height_above_channel_m), fmt: (v) => `${v} m`, higherBetter: true },
  { label: "Canopy loss within 500 m", get: (p) => num(data(p.risk, "forest").lost_pct), fmt: (v) => `${v} %` },
  { label: "Nearest town", get: (p) => num(sub(p.risk, "access", "nearest_town").distance_km), fmt: (v) => `${v} km` },
  { label: "Rain per year", get: (p) => p.risk?.rainfall?.mean_annual_mm ?? null, fmt: (v) => `${v.toLocaleString()} mm`, neutral: true },
];
const CATS = ["flood", "landslide", "slope", "elevation", "seismic", "soil", "coast", "protected", "access"];

const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export";
const thumb = (p: Parcel) => { const d = 0.0025, dl = d * 4 / 3 / Math.cos((p.lat * Math.PI) / 180); return `${ESRI}?bbox=${p.lon - dl},${p.lat - d},${p.lon + dl},${p.lat + d}&bboxSR=4326&imageSR=4326&size=480,360&format=jpg&f=image`; };

export default function Compare() {
  const [parcels, setParcels] = useState<Parcel[] | null>(null);
  const [sel, setSel] = useState<number[]>([]);
  useEffect(() => { api.parcels().then((ps) => { setParcels(ps); setSel(ps.filter((p) => p.status !== "rejected").slice(0, 3).map((p) => p.id)); }).catch(() => setParcels([])); }, []);
  const cols = useMemo(() => (parcels ?? []).filter((p) => sel.includes(p.id)), [parcels, sel]);
  const toggle = (id: number) => setSel(sel.includes(id) ? sel.filter((x) => x !== id) : sel.length >= 3 ? [...sel.slice(1), id] : [...sel, id]);

  const best = (row: NumRow) => {
    if (row.neutral) return null;
    const vals = cols.map((p) => row.get(p)).filter((v): v is number => v != null);
    if (vals.length < 2) return null;
    return row.higherBetter ? Math.max(...vals) : Math.min(...vals);
  };

  return (
    <div className="flex-1 overflow-auto scroll-thin">
      <div className="max-w-6xl mx-auto px-4 md:px-8 py-6 md:py-10">
        <p className="eyebrow">Side by side</p>
        <h1 className="font-display text-3xl md:text-5xl font-light text-beige mt-2">Compare</h1>
        <p className="mt-3 text-[13px] text-mist max-w-2xl leading-relaxed">Up to three parcels. Rating out of ten: land 50 %, value 30 %, listing 20 %.</p>
        <div className="mt-5 flex flex-wrap gap-2">
          {(parcels ?? []).map((p) => (
            <button key={p.id} onClick={() => toggle(p.id)} className={`btn !py-1 ${sel.includes(p.id) ? "btn-solid" : ""}`}><Dot level={p.risk?.overall?.level ?? "none"} /> {p.name}</button>
          ))}
        </div>
        {parcels && parcels.length === 0 && <p className="mt-10 text-mist">Nothing saved yet. Save parcels from the <Link href="/" className="text-chartreuse">map</Link> or from a <Link href="/listings" className="text-chartreuse">listing</Link> first.</p>}

        {cols.length > 0 && (
          <div className="mt-8 overflow-x-auto scroll-thin"><table className="mx-auto border-collapse text-[12.5px] table-fixed" style={{ width: "100%", minWidth: 220 + cols.length * 240 }}>
            <thead>
              <tr>
                <th className="w-52 align-bottom text-left pb-3 pr-4"></th>
                {cols.map((p) => (
                  <th key={p.id} className="align-bottom text-left pb-3 px-3">
                    <Link href={`/parcels/${p.id}`} className="block relative aspect-[4/3] rounded-md overflow-hidden border hairline bg-ink-3">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={thumb(p)} alt="" className="w-full h-full object-cover" loading="lazy" />
                      <span className="absolute top-2 left-2 text-[10px] tracking-[0.12em] uppercase px-2 py-0.5 rounded-full bg-ink/70 text-mist">{p.status}</span>
                    </Link>
                    <Link href={`/parcels/${p.id}`} className="block mt-3 font-display text-lg leading-tight text-beige hover:text-chartreuse line-clamp-2 font-normal">{p.name}</Link>
                    <p className="text-[11px] text-mist font-normal mt-0.5">{p.risk?.place?.locality ?? p.risk?.place?.district ?? fmt.coord(p.lat, p.lon)} · {fmt.usd(p.price_usd)} · {fmt.ha(p.area_m2)}</p>
                    <div className="mt-3 flex items-end gap-3">
                      <span className="font-display text-5xl leading-none text-beige font-light">{p.rating?.overall ?? "–"}<span className="text-lg text-dust">/10</span></span>
                      <div className="flex-1 space-y-1 pb-1 font-normal">
                        {([["land", "Land"], ["value", "Value"], ["listing", "Listing"]] as const).map(([k, l]) => { const v = p.rating?.[k] ?? null; return (
                          <div key={k} className="flex items-center gap-2 text-[10px] tracking-[0.1em] uppercase text-dust" title={p.rating?.notes[k]}>
                            <span className="w-12">{l}</span>
                            <span className="flex-1 h-[3px] rounded bg-ink-3 overflow-hidden"><span className="block h-full rounded" style={{ width: `${v == null ? 0 : v * 10}%`, background: v == null ? "transparent" : v >= 7 ? "var(--risk-green)" : v >= 4.5 ? "var(--risk-amber)" : "var(--risk-red)" }} /></span>
                            <span className="w-6 text-right text-mist">{v ?? "–"}</span>
                          </div>); })}
                      </div>
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr><td colSpan={cols.length + 1} className="pt-6 pb-2"><span className="eyebrow">Why that rating</span></td></tr>
              {(["land", "value", "listing"] as const).map((k) => (
                <tr key={k} className="border-t hairline align-top">
                  <td className="py-2 pr-4 text-mist capitalize">{k} <span className="text-dust">· {Math.round((cols[0]?.rating?.weights[k] ?? 0) * 100)} %</span></td>
                  {cols.map((p) => <td key={p.id} className="py-2 px-3 text-[12px] text-beige/80 leading-snug"><span className="font-display text-lg text-beige mr-2">{p.rating?.[k] ?? "–"}</span>{p.rating?.notes[k]}</td>)}
                </tr>
              ))}
              <tr><td colSpan={cols.length + 1} className="pt-8 pb-2"><span className="eyebrow">Your deal-breakers</span></td></tr>
              {CRITERIA.map((c) => (
                <tr key={c.label} className="border-t hairline">
                  <td className="py-2 pr-4 text-mist">{c.label} <span className="text-dust">· {c.target}</span></td>
                  {cols.map((p) => { const v = c.verdict(p); return <td key={p.id} className="py-2 px-3"><span className={`font-display text-xl mr-2 ${VERDICT_GLYPH[v].c}`}>{VERDICT_GLYPH[v].g}</span><span className="text-beige/85">{c.value(p)}</span></td>; })}
                </tr>
              ))}
              <tr className="border-t hairline"><td className="py-2 pr-4 text-mist">Criteria met</td>
                {cols.map((p) => { const vs = CRITERIA.map((c) => c.verdict(p)); const y = vs.filter((v) => v === "yes").length, n = vs.filter((v) => v === "no").length, u = vs.filter((v) => v === "unknown").length; return <td key={p.id} className="py-2 px-3 font-display text-xl text-beige">{y} <span className="text-mist text-sm">of {CRITERIA.length - u}</span>{n ? <span className="text-risk-red text-sm"> · {n} failed</span> : null}</td>; })}
              </tr>

              <tr><td colSpan={cols.length + 1} className="pt-8 pb-2"><span className="eyebrow">Risk readings</span></td></tr>
              {CATS.map((k) => (
                <tr key={k} className="border-t hairline align-top">
                  <td className="py-2 pr-4 text-mist">{CATEGORY_LABELS[k]}</td>
                  {cols.map((p) => { const c = cat(p.risk, k); return <td key={p.id} className="py-2 px-3"><div className="flex items-start gap-2"><Dot level={c?.level ?? "none"} className="mt-1.5" /><div><p className="text-beige/90 leading-snug">{c?.headline ?? "no reading"}</p>{c?.reasons?.[0] && <p className="text-[11px] text-dust leading-snug mt-0.5">{c.reasons[0]}</p>}</div></div></td>; })}
                </tr>
              ))}

              <tr><td colSpan={cols.length + 1} className="pt-8 pb-2"><span className="eyebrow">Numbers</span> <span className="text-[11px] text-dust">· best in row underlined</span></td></tr>
              {NUMBERS.map((row) => { const b = best(row); return (
                <tr key={row.label} className="border-t hairline">
                  <td className="py-2 pr-4 text-mist">{row.label}</td>
                  {cols.map((p) => { const v = row.get(p); return <td key={p.id} className={`py-2 px-3 ${v != null && v === b ? "text-chartreuse underline decoration-chartreuse/60 underline-offset-4" : "text-beige/85"}`}>{v == null ? "—" : row.fmt(v)}</td>; })}
                </tr>
              ); })}
              <tr className="border-t hairline"><td className="py-2 pr-4 text-mist">Climate models wetter by 2050</td>{cols.map((p) => <td key={p.id} className="py-2 px-3 text-beige/85">{modelsWetter(p.risk) ?? <span className="text-dust">not available (re-assess)</span>}</td>)}</tr>
              <tr className="border-t hairline"><td className="py-2 pr-4 text-mist">Listing</td>{cols.map((p) => <td key={p.id} className="py-2 px-3">{p.listing_url ? <a href={p.listing_url} target="_blank" rel="noreferrer" className="text-chartreuse hover:underline">source ↗</a> : <span className="text-dust">—</span>}</td>)}</tr>
              <tr><td colSpan={cols.length + 1} className="pt-8 pb-2"><span className="eyebrow">Ask the broker</span></td></tr>
              <tr className="border-t hairline align-top"><td className="py-2 pr-4 text-mist">Before going further</td>
                {cols.map((p) => <td key={p.id} className="py-2 px-3 text-[12px] text-beige/85 leading-relaxed">{p.rating?.asks?.length ? <ul className="list-disc pl-4 space-y-0.5">{p.rating.asks.map((a) => <li key={a}>{a}</li>)}</ul> : <span className="text-dust">nothing obvious missing</span>}</td>)}
              </tr>
              <tr className="border-t hairline align-top"><td className="py-2 pr-4 text-mist">Your notes</td>{cols.map((p) => <td key={p.id} className="py-2 px-3 text-[12px] text-mist italic leading-relaxed">{p.notes || "—"}</td>)}</tr>
            </tbody>
          </table></div>
        )}
      </div>
    </div>
  );
}
