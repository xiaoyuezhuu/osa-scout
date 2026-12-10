"use client";

import { OVERLAYS, WAYBACK, type Basemap } from "./OsaMap";

interface Props {
  layers: Record<string, boolean>;
  setLayers: (l: Record<string, boolean>) => void;
  basemap: Basemap;
  setBasemap: (b: Basemap) => void;
  hillshade: boolean;
  setHillshade: (b: boolean) => void;
}

export default function LayerPanel({ layers, setLayers, basemap, setBasemap, hillshade, setHillshade }: Props) {
  const groups = Array.from(new Set(OVERLAYS.map((o) => o.group)));
  return (
    <div className="text-[12px]">
      <div className="flex flex-wrap items-center gap-1.5 mb-3">
        {([["dark", "dark"], ["satellite", "now"], ...Object.entries(WAYBACK).map(([k, v]) => [k, v.label])] as [Basemap, string][]).map(([b, l]) => (
          <button key={b} onClick={() => setBasemap(b)} className={`btn !py-1 !px-2.5 ${basemap === b ? "btn-solid" : ""}`}>{l}</button>
        ))}
        <label className="ml-auto flex items-center gap-2 text-mist cursor-pointer">
          <input type="checkbox" checked={hillshade} onChange={(e) => setHillshade(e.target.checked)} className="accent-[#d8e27f]" /> relief
        </label>
      </div>
      {groups.map((g) => (
        <div key={g} className="mb-2">
          <p className="eyebrow mb-1">{g}</p>
          {OVERLAYS.filter((o) => o.group === g).map((o) => (
            <label key={o.id} className="flex items-center gap-2 py-0.5 cursor-pointer text-mist hover:text-beige">
              <input type="checkbox" checked={!!layers[o.id]} onChange={(e) => setLayers({ ...layers, [o.id]: e.target.checked })} className="accent-[#d8e27f]" />
              <span className="inline-block w-3 h-[3px] rounded" style={{ background: o.color, opacity: 0.9 }} />
              {o.label}
            </label>
          ))}
        </div>
      ))}
    </div>
  );
}
