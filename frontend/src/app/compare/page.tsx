"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, fmt } from "@/lib/api";
import type { Parcel } from "@/lib/types";
import { CATEGORY_LABELS, CATEGORY_ORDER } from "@/lib/types";
import { Dot } from "@/components/Score";

type Col = { key: string; label: string; get: (p: Parcel) => string | number | null; num?: boolean };

const num = (v: unknown) => (typeof v === "number" ? v : null);

const COLS: Col[] = [
  { key: "score", label: "Score", get: (p) => p.risk?.overall.score ?? null, num: true },
  { key: "price", label: "Price", get: (p) => p.price_usd, num: true },
  { key: "ha", label: "Area ha", get: (p) => (p.area_m2 ? +(p.area_m2 / 1e4).toFixed(2) : null), num: true },
  { key: "perm2", label: "$/m²", get: (p) => (p.price_usd && p.area_m2 ? +(p.price_usd / p.area_m2).toFixed(1) : null), num: true },
  { key: "elev", label: "Elev m", get: (p) => num(p.risk?.categories.elevation?.data.elevation_m), num: true },
  { key: "slope", label: "Slope %", get: (p) => num(p.risk?.categories.slope?.data.slope_pct), num: true },
  { key: "landform", label: "Landform", get: (p) => (p.risk?.categories.slope?.data.landform as string) ?? null },
  { key: "water", label: "Water m", get: (p) => num((p.risk?.categories.flood?.data.nearest_waterway as { distance_m?: number } | null)?.distance_m), num: true },
  { key: "hand", label: "Above channel m", get: (p) => num(p.risk?.categories.flood?.data.height_above_channel_m), num: true },
  { key: "fault", label: "Active fault km", get: (p) => num((p.risk?.categories.seismic?.data.nearest_active_fault as { distance_km?: number } | undefined)?.distance_km), num: true },
  { key: "clay", label: "Clay %", get: (p) => num(p.risk?.categories.soil?.data.clay), num: true },
  { key: "forest", label: "Canopy loss %", get: (p) => num(p.risk?.categories.forest?.data.lost_pct), num: true },
  { key: "coast", label: "Coast m", get: (p) => num(p.risk?.categories.coast?.data.distance_m), num: true },
  { key: "mainroad", label: "Main road km", get: (p) => { const m = num((p.risk?.categories.access?.data.main_road as { distance_m?: number } | undefined)?.distance_m); return m == null ? null : +(m / 1000).toFixed(1); }, num: true },
  { key: "road", label: "Road m", get: (p) => num((p.risk?.categories.access?.data.drivable_road as { distance_m?: number } | undefined)?.distance_m), num: true },
  { key: "town", label: "Town km", get: (p) => num((p.risk?.categories.access?.data.nearest_town as { distance_km?: number } | undefined)?.distance_km), num: true },
  { key: "rain", label: "Rain mm/yr", get: (p) => p.risk?.rainfall?.mean_annual_mm ?? null, num: true },
  { key: "wetter", label: "Models wetter", get: (p) => (p.risk?.climate ? `${p.risk.climate.models_wetter}/${Object.keys(p.risk.climate.models).length}` : null) },
];

export default function Compare() {
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 }>({ key: "score", dir: -1 });
  useEffect(() => { api.parcels().then((ps) => { setParcels(ps); setSel(new Set(ps.filter((p) => p.status !== "rejected").map((p) => p.id))); }).catch(() => {}); }, []);

  const rows = useMemo(() => {
    const col = COLS.find((c) => c.key === sort.key);
    const r = parcels.filter((p) => sel.has(p.id));
    if (!col) return r;
    return [...r].sort((a, b) => { const va = col.get(a), vb = col.get(b); if (va == null) return 1; if (vb == null) return -1; return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir; });
  }, [parcels, sel, sort]);

  return (
    <div className="flex-1 overflow-auto scroll-thin">
      <div className="px-8 py-10 min-w-[1100px]">
        <p className="eyebrow">Side by side</p>
        <h1 className="font-display text-5xl font-light text-beige mt-2">Compare</h1>
        <div className="mt-4 flex flex-wrap gap-2 text-[11px]">
          {parcels.map((p) => (
            <label key={p.id} className={`btn !py-1 cursor-pointer ${sel.has(p.id) ? "btn-solid" : ""}`}>
              <input type="checkbox" className="hidden" checked={sel.has(p.id)} onChange={(e) => { const s = new Set(sel); if (e.target.checked) s.add(p.id); else s.delete(p.id); setSel(s); }} />{p.name}
            </label>
          ))}
        </div>
        {parcels.length === 0 && <p className="mt-10 text-mist">Save parcels from the <Link href="/" className="text-chartreuse">map</Link> first.</p>}
        {rows.length > 0 && (
          <table className="mt-8 w-full text-[12.5px] border-collapse">
            <thead>
              <tr className="text-left">
                <th className="eyebrow font-normal py-2 pr-4">Parcel</th>
                {CATEGORY_ORDER.map((k) => <th key={k} className="eyebrow font-normal py-2 px-2 text-center" title={CATEGORY_LABELS[k]}>{CATEGORY_LABELS[k].split(" ")[0]}</th>)}
                {COLS.map((c) => (
                  <th key={c.key} className="eyebrow font-normal py-2 px-2 text-right cursor-pointer hover:text-chartreuse whitespace-nowrap" onClick={() => setSort({ key: c.key, dir: sort.key === c.key ? (sort.dir === 1 ? -1 : 1) : -1 })}>
                    {c.label}{sort.key === c.key ? (sort.dir === 1 ? " ↑" : " ↓") : ""}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} className="border-t hairline hover:bg-ink-3/60">
                  <td className="py-3 pr-6 min-w-[220px]"><Link href={`/parcels/${p.id}`} className="font-display text-lg text-beige hover:text-chartreuse whitespace-nowrap">{p.name}</Link><div className="text-[11px] text-dust">{p.status}</div></td>
                  {CATEGORY_ORDER.map((k) => <td key={k} className="text-center px-2"><Dot level={p.risk?.categories[k]?.level ?? "none"} /></td>)}
                  {COLS.map((c) => { const v = c.get(p); return <td key={c.key} className="text-right px-2 text-mist whitespace-nowrap">{v == null ? "—" : c.key === "price" ? fmt.usd(v as number) : typeof v === "number" ? v.toLocaleString() : v}</td>; })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
