"use client";

import { useState } from "react";
import type { RiskReport as Report, Category, ClimateProjection } from "@/lib/types";
import { CATEGORY_LABELS, CATEGORY_ORDER, ZONE_CATEGORY_LABELS } from "@/lib/types";
import { Dot, LevelWord, ScoreRing } from "./Score";

function Detail({ data }: { data: Record<string, unknown> }) {
  const rows = Object.entries(data).filter(([k, v]) => v != null && v !== "" && !k.endsWith("_unit") && k !== "source" && k !== "by_year" && k !== "wrb_probabilities" && k !== "usgs" && k !== "waterway_source" && k !== "lhasa_source");
  const src = [data.source, data.waterway_source, data.lhasa_source].filter(Boolean) as string[];
  return (
    <div className="mt-3 text-[12px] text-mist space-y-1">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-4 border-b hairline py-1">
          <span className="text-dust">{k.replaceAll("_", " ")}</span>
          <span className="text-beige/80 text-right">{typeof v === "object" ? JSON.stringify(v).slice(0, 120) : String(v)}</span>
        </div>
      ))}
      {src.map((s) => <p key={s} className="text-[11px] text-dust pt-1 italic">{s}</p>)}
    </div>
  );
}

function CategoryRow({ k, c }: { k: string; c: Category }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="py-3 border-b hairline">
      <button onClick={() => setOpen(!open)} className="w-full text-left flex items-start gap-3">
        <Dot level={c.level} className="mt-1.5" />
        <div className="flex-1 min-w-0">
          <div className="flex items-baseline justify-between gap-3">
            <span className="eyebrow">{CATEGORY_LABELS[k] ?? k}{k === "forest" && <span className="text-dust normal-case tracking-normal"> · not in score</span>}</span>
            <LevelWord level={c.level} />
          </div>
          <p className="font-display text-lg leading-snug text-beige mt-0.5">{c.headline}</p>
          {c.data.pending === true && <p className="text-[12px] text-dust mt-0.5 breathe">Still asking SoilGrids in the background…</p>}
          {c.reasons.length > 0 && (
            <ul className="mt-1 space-y-0.5 text-[12.5px] text-mist leading-relaxed">
              {c.reasons.map((r, i) => <li key={i}>· {r}</li>)}
            </ul>
          )}
        </div>
      </button>
      {open && <Detail data={c.data} />}
    </li>
  );
}

export function ClimateBlock({ clim }: { clim: ClimateProjection | null | undefined }) {
  if (!clim) return null;
  if (clim.error) return <p className="text-xs text-dust">Climate projection unavailable: {clim.error}</p>;
  const models = Object.entries(clim.models);
  return (
    <div>
      <p className="font-display text-lg text-beige">
        {clim.models_wetter} of {models.length} models wetter by the 2040s
        {clim.precip_change_pct_range && (
          <span className="text-mist"> · {clim.precip_change_pct_range[0] > 0 ? "+" : ""}{clim.precip_change_pct_range[0]}% to +{clim.precip_change_pct_range[1]}%</span>
        )}
      </p>
      <table className="w-full text-[12px] mt-2">
        <thead className="text-dust text-left">
          <tr><th className="font-normal py-1">Model</th><th className="font-normal text-right">1990s mm</th><th className="font-normal text-right">2040s mm</th><th className="font-normal text-right">Δ rain</th><th className="font-normal text-right">Δ days ≥50 mm</th><th className="font-normal text-right">Δ Tmax</th></tr>
        </thead>
        <tbody>
          {models.map(([m, v]) => (
            <tr key={m} className="border-t hairline text-mist">
              <td className="py-1 text-beige/80">{m.replaceAll("_", " ")}</td>
              <td className="text-right">{v.precip_1991_2000_mm?.toLocaleString()}</td>
              <td className="text-right">{v.precip_2041_2050_mm?.toLocaleString()}</td>
              <td className={`text-right ${(v.precip_change_pct ?? 0) > 0 ? "text-risk-amber" : "text-risk-green"}`}>{v.precip_change_pct != null ? `${v.precip_change_pct > 0 ? "+" : ""}${v.precip_change_pct}%` : "–"}</td>
              <td className="text-right">{v.days_over_50mm_1991_2000 != null && v.days_over_50mm_2041_2050 != null ? `${(v.days_over_50mm_2041_2050 - v.days_over_50mm_1991_2000) > 0 ? "+" : ""}${(v.days_over_50mm_2041_2050 - v.days_over_50mm_1991_2000).toFixed(1)}` : "–"}</td>
              <td className="text-right">{v.tmax_change_c != null ? `+${v.tmax_change_c}°` : "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-[11px] text-dust italic mt-2">{clim.source}. Models disagree on sign; treat the spread as the finding.</p>
    </div>
  );
}

export default function RiskReport({ r, compact = false }: { r: Report; compact?: boolean }) {
  const cats = CATEGORY_ORDER.filter((k) => r.categories[k]).map((k) => [k, r.categories[k]] as const);
  return (
    <div>
      <div className="flex items-center gap-4">
        <ScoreRing score={r.overall.score} level={r.overall.level} />
        <div className="min-w-0">
          <p className="eyebrow">Overall</p>
          <p className="font-display text-2xl leading-tight text-beige">
            {r.overall.level === "red" ? "Serious concerns" : r.overall.level === "amber" ? "Proceed with checks" : r.overall.level === "green" ? "Clean on every layer" : "Insufficient data"}
          </p>
          <p className="text-[12px] text-mist mt-0.5">
            {r.overall.red.length ? `Red: ${r.overall.red.map((k) => CATEGORY_LABELS[k]).join(", ")}. ` : ""}
            {r.overall.amber.length ? `Amber: ${r.overall.amber.map((k) => CATEGORY_LABELS[k]).join(", ")}.` : ""}
          </p>
        </div>
      </div>

      {r.scale && (
        <div className={`mt-4 rounded-md border p-3 text-[12.5px] ${r.scale.grade === "locality" ? "border-risk-amber/40 bg-risk-amber/5" : "border-line"}`}>
          <p className={`eyebrow ${r.scale.grade === "locality" ? "!text-risk-amber" : ""}`}>{r.scale.grade === "locality" ? `Village-scale reading · ${r.scale.place ?? ""}` : "Position from the listing"}</p>
          <p className="text-mist mt-1 leading-relaxed">{r.scale.note}</p>
        </div>
      )}
      {r.named_zone_flags.length > 0 && (
        <div className="mt-4 rounded-md border border-risk-red/40 bg-risk-red/5 p-3 text-[12.5px]">
          <p className="eyebrow !text-risk-red mb-1">Named in CNE canton documents</p>
          {r.named_zone_flags.map((z, i) => (
            <p key={i} className="text-beige/90">“{z.zone}” · {ZONE_CATEGORY_LABELS[z.category] ?? z.category}</p>
          ))}
        </div>
      )}

      {r.place && !r.place.error && (
        <p className="mt-3 text-[12px] text-dust">{r.place.display_name}</p>
      )}

      <ul className="mt-2">
        {cats.map(([k, c]) => <CategoryRow key={k} k={k} c={c} />)}
      </ul>

      {!compact && r.rainfall && !r.rainfall.error && (
        <div className="mt-5">
          <p className="eyebrow">Rainfall 2015–2024</p>
          <p className="font-display text-lg text-beige">{r.rainfall.mean_annual_mm?.toLocaleString()} mm / year · wettest day {r.rainfall.max_daily_mm} mm ({r.rainfall.max_daily_date})</p>
          <div className="flex items-end gap-1 h-10 mt-2">
            {Object.entries(r.rainfall.annual_mm ?? {}).map(([y, v]) => {
              const max = Math.max(...Object.values(r.rainfall!.annual_mm ?? {}));
              return <div key={y} title={`${y}: ${v} mm`} className="flex-1 bg-sage/60 rounded-sm" style={{ height: `${(100 * v) / max}%` }} />;
            })}
          </div>
          <p className="text-[11px] text-dust italic mt-1">{r.rainfall.source}</p>
        </div>
      )}

      {!compact && r.climate && (
        <div className="mt-5">
          <p className="eyebrow">Climate outlook to 2050</p>
          <ClimateBlock clim={r.climate} />
        </div>
      )}
    </div>
  );
}
