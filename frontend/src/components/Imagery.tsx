"use client";

import { useEffect, useMemo, useState } from "react";
import type { Basemap } from "./OsaMap";

interface Meta { date?: string | null; resolution_m?: string; provider?: string; product?: string; error?: string; note?: string }

interface Props {
  lat: number;
  lon: number;
  polygon?: GeoJSON.Polygon | null;
  onCompare?: (b: Basemap) => void;
}

const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export";
const EOX = "https://tiles.maps.eox.at/wms";
const W = 800, H = 600;

function bboxFor(lat: number, lon: number, polygon?: GeoJSON.Polygon | null, minHalfLat = 0.0022) {
  // 4:3 frame in plate carrée; latitude degrees are ~equal to longitude degrees here (8.5°N, cos ≈ 0.989)
  let halfLat = minHalfLat;
  let cLat = lat, cLon = lon;
  if (polygon) {
    const pts = polygon.coordinates[0];
    const lats = pts.map((p) => p[1]), lons = pts.map((p) => p[0]);
    cLat = (Math.min(...lats) + Math.max(...lats)) / 2; cLon = (Math.min(...lons) + Math.max(...lons)) / 2;
    halfLat = Math.max(minHalfLat, (Math.max(...lats) - Math.min(...lats)) * 0.65, ((Math.max(...lons) - Math.min(...lons)) * 0.65) * 3 / 4);
  }
  const halfLon = halfLat * 4 / 3 / Math.cos((cLat * Math.PI) / 180);
  return { west: cLon - halfLon, south: cLat - halfLat, east: cLon + halfLon, north: cLat + halfLat };
}

export default function Imagery({ lat, lon, polygon, onCompare }: Props) {
  const key = `${lat.toFixed(5)},${lon.toFixed(5)}`;
  const [metaState, setMetaState] = useState<{ key: string; meta: Meta } | null>(null);
  useEffect(() => {
    let live = true;
    fetch(`/api/imagery?lat=${lat}&lon=${lon}`).then((r) => r.json())
      .then((m: Meta) => { if (live) setMetaState({ key, meta: m }); })
      .catch(() => { if (live) setMetaState({ key, meta: { error: "metadata unavailable" } }); });
    return () => { live = false; };
  }, [lat, lon, key]);
  const meta = metaState?.key === key ? metaState.meta : null;
  type ImgState = "loading" | "ok" | "error";
  const [closeState, setCloseState] = useState<{ key: string; st: ImgState }>({ key, st: "loading" });
  const [wideState, setWideState] = useState<{ key: string; st: ImgState }>({ key, st: "loading" });
  const cs = closeState.key === key ? closeState.st : "loading";
  const ws = wideState.key === key ? wideState.st : "loading";

  const close = useMemo(() => bboxFor(lat, lon, polygon), [lat, lon, polygon]);
  const wide = useMemo(() => bboxFor(lat, lon, null, 0.018), [lat, lon]);
  const esriUrl = `${ESRI}?bbox=${close.west},${close.south},${close.east},${close.north}&bboxSR=4326&imageSR=4326&size=${W},${H}&format=jpg&f=image`;
  const s2Url = `${EOX}?service=WMS&version=1.1.1&request=GetMap&layers=s2cloudless-2025&srs=EPSG:4326&bbox=${wide.west},${wide.south},${wide.east},${wide.north}&width=${W}&height=${H}&format=image/jpeg`;

  const toPx = (b: typeof close) => (p: GeoJSON.Position) => [((p[0] - b.west) / (b.east - b.west)) * W, ((b.north - p[1]) / (b.north - b.south)) * H] as const;
  const overlay = (b: typeof close, showPoly: boolean) => {
    const f = toPx(b);
    const [cx, cy] = f([lon, lat]);
    const pts = showPoly && polygon ? polygon.coordinates[0].map(f).map((p) => p.join(",")).join(" ") : null;
    return (
      <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 w-full h-full pointer-events-none">
        {pts && <polygon points={pts} fill="rgba(216,226,127,0.12)" stroke="#d8e27f" strokeWidth="3" strokeDasharray="10 6" />}
        {!pts && <circle cx={cx} cy={cy} r="9" fill="none" stroke="#d8e27f" strokeWidth="3" />}
        {!pts && <circle cx={cx} cy={cy} r="2.5" fill="#d8e27f" />}
        {pts && <circle cx={cx} cy={cy} r="4" fill="#d8e27f" />}
      </svg>
    );
  };

  const width_m = Math.round((close.east - close.west) * 111320 * Math.cos((lat * Math.PI) / 180));
  const wide_km = ((wide.east - wide.west) * 111.32 * Math.cos((lat * Math.PI) / 180)).toFixed(1);
  const earth = `https://earth.google.com/web/@${lat},${lon},50a,900d,35y,0h,55t,0r`;
  const copernicus = `https://browser.dataspace.copernicus.eu/?zoom=15&lat=${lat}&lng=${lon}&themeId=DEFAULT-THEME&visualizationUrl=U2FsdGVkX1%2BtrueColor&datasetId=S2_L2A_CDAS`;

  const anyLoading = cs === "loading" || ws === "loading";
  const allFailed = cs === "error" && ws === "error";

  return (
    <div className="mt-5">
      <p className="eyebrow flex items-center gap-2">From above {anyLoading && !allFailed && <span className="text-dust normal-case tracking-normal breathe">· fetching satellite imagery…</span>}</p>
      {allFailed && <p className="mt-2 text-[12px] text-dust">Satellite imagery could not be retrieved right now. The reading above does not depend on it.</p>}

      {/* current high-resolution frame; the img stays hidden until it has loaded */}
      <a href={esriUrl} target="_blank" rel="noreferrer" className={`block relative mt-2 rounded-md overflow-hidden border hairline bg-ink-3 ${cs === "ok" ? "" : "hidden"}`} style={{ aspectRatio: "4 / 3" }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img key={`c-${key}`} src={esriUrl} alt="Current satellite imagery" className="w-full h-full object-cover" onLoad={() => setCloseState({ key, st: "ok" })} onError={() => setCloseState({ key, st: "error" })} />
        {overlay(close, true)}
        <span className="absolute bottom-1.5 right-2 text-[10px] tracking-[0.12em] uppercase text-beige/80 bg-ink/60 px-1.5 rounded">{width_m} m across</span>
      </a>
      {cs === "ok" && (
        <p className="mt-1.5 text-[11.5px] text-mist">
          {meta?.date ? <>Captured <span className="text-beige">{meta.date}</span>{meta.resolution_m ? `, ${meta.resolution_m} m per pixel` : ""}{meta.provider ? ` · ${meta.provider}` : ""} via Esri World Imagery</> : meta?.error || meta?.note ? "Esri World Imagery (capture date not reported here)" : "Reading capture date…"}
        </p>
      )}
      {cs === "error" && !allFailed && <p className="mt-2 text-[12px] text-dust">The close-up image could not be retrieved right now.</p>}

      <a href={s2Url} target="_blank" rel="noreferrer" className={`block relative mt-3 rounded-md overflow-hidden border hairline bg-ink-3 ${ws === "ok" ? "" : "hidden"}`} style={{ aspectRatio: "4 / 3" }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img key={`w-${key}`} src={s2Url} alt="Sentinel-2 cloud-free mosaic" className="w-full h-full object-cover" onLoad={() => setWideState({ key, st: "ok" })} onError={() => setWideState({ key, st: "error" })} />
        {overlay(wide, false)}
        <span className="absolute bottom-1.5 right-2 text-[10px] tracking-[0.12em] uppercase text-beige/80 bg-ink/60 px-1.5 rounded">{wide_km} km across</span>
      </a>
      {ws === "ok" && <p className="mt-1.5 text-[11.5px] text-mist">Sentinel-2 cloud-free mosaic, 2025, 10 m per pixel · EOX / ESA Copernicus. The wider setting: ridgelines, clearings, river corridors.</p>}
      {ws === "error" && !allFailed && <p className="mt-2 text-[12px] text-dust">The wide Sentinel view could not be retrieved right now.</p>}

      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] tracking-[0.12em] uppercase">
        {onCompare && (
          <>
            <span className="text-dust">Then and now on the map</span>
            {([["wb2014", "2014"], ["wb2018", "2018"], ["wb2022", "2022"], ["satellite", "now"]] as [Basemap, string][]).map(([b, l]) => (
              <button key={b} onClick={() => onCompare(b)} className="text-mist hover:text-chartreuse">{l}</button>
            ))}
            <span className="text-dust">·</span>
          </>
        )}
        <a href={earth} target="_blank" rel="noreferrer" className="text-mist hover:text-chartreuse">Google Earth 3D ↗</a>
        <a href={copernicus} target="_blank" rel="noreferrer" className="text-mist hover:text-chartreuse">Latest Sentinel pass ↗</a>
      </div>
    </div>
  );
}
