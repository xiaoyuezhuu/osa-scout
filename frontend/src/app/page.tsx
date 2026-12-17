"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import OsaMap, { DEFAULT_LAYERS, polygonFromVertices, type Basemap, type ClickContext, type LatLon } from "@/components/OsaMap";
import { protectedMeaning } from "@/lib/places";
import LayerPanel from "@/components/LayerPanel";
import RiskReport from "@/components/RiskReport";
import Imagery from "@/components/Imagery";
import { Dot } from "@/components/Score";
import { api, fmt } from "@/lib/api";
import type { Listing, Parcel, RiskReport as Report } from "@/lib/types";
import { GRADE_LABELS } from "@/lib/types";

export default function MapWorkspace() {
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [pin, setPin] = useState<LatLon | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drawMode, setDrawMode] = useState(false);
  const [vertices, setVertices] = useState<[number, number][]>([]);
  const [layers, setLayers] = useState(DEFAULT_LAYERS);
  const [basemap, setBasemap] = useState<Basemap>("dark");
  const [hillshade, setHillshade] = useState(true);
  const [focus, setFocus] = useState<(LatLon & { zoom?: number }) | null>(null);
  const [showLayers, setShowLayers] = useState(false);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<{ name: string; lat: number; lon: number }[]>([]);
  const [form, setForm] = useState({ name: "", price_usd: "", area_m2: "", listing_url: "", notes: "" });
  const [saving, setSaving] = useState(false);
  const [health, setHealth] = useState<{ ok: boolean; missing: string[]; reason?: string } | null>(null);
  const [protectedHit, setProtectedHit] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [cornerText, setCornerText] = useState("");
  const [showCorners, setShowCorners] = useState(false);
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const flash = useCallback((msg: string) => {
    setNotice(msg);
    if (noticeTimer.current) clearTimeout(noticeTimer.current);
    noticeTimer.current = setTimeout(() => setNotice(null), 3500);
  }, []);
  const [showPlaces, setShowPlaces] = useState(true);
  const [showListings, setShowListings] = useState(true);
  const [listingsVersion, setListingsVersion] = useState(0);
  const [activeListing, setActiveListing] = useState<Listing | null>(null);
  const [localityCircle, setLocalityCircle] = useState<{ lat: number; lon: number; radius_m: number } | null>(null);
  const reqId = useRef(0);

  const loadParcels = useCallback(() => api.parcels().then(setParcels).catch((e) => setError(String(e))), []);
  useEffect(() => { loadParcels(); api.health().then((h) => setHealth({ ok: h.ok, missing: h.datapack.missing })).catch((e: Error) => setHealth({ ok: false, missing: [], reason: e.message })); }, [loadParcels]);

  const probe = useCallback(async (ll: LatLon, polygon?: GeoJSON.Polygon | null) => {
    setPin(ll); setReport(null); setError(null); setLoading(true);
    const id = ++reqId.current;
    try {
      const r = polygon ? await api.riskOutline(ll.lat, ll.lon, polygon) : await api.risk(ll.lat, ll.lon);
      if (id !== reqId.current) return;
      if (r.in_water) { setPin(null); flash("That is water. Click on land."); return; }
      setReport(r);
      setLoading(false);
      // Soil is the one slow upstream. If it did not answer in the quick pass, keep asking in the background
      // and swap the reading in when it arrives, unless the user has moved on to another point.
      if (r.categories.soil?.data.pending === true) {
        try {
          const full = polygon ? await api.riskOutline(ll.lat, ll.lon, polygon, true) : await api.risk(ll.lat, ll.lon, true);
          if (id === reqId.current && !full.in_water) setReport(full);
        } catch { /* leave the quick reading in place */ }
      }
    } catch (e) { if (id === reqId.current) setError(String(e)); }
    finally { if (id === reqId.current) setLoading(false); }
  }, [flash]);

  const onMapClick = useCallback(async (ll: LatLon, ctx: ClickContext) => {
    // refuse the sea in both modes (fast local DEM check)
    try {
      const l = await api.land(ll.lat, ll.lon);
      if (!l.land) { flash(drawMode ? "That corner is in the water. Keep the outline on land." : "That is water. Click on land."); return; }
    } catch { /* fall through; the assessment itself also reports water */ }
    if (drawMode) { setVertices((v) => [...v, [ll.lon, ll.lat]]); return; }
    setProtectedHit(ctx.protectedNames);
    probe(ll);
  }, [drawMode, probe, flash]);

  const useTypedCorners = () => {
    // accepts "lat, lon" per line, "lat lon", or lon/lat order (detected by range), with any separators
    const nums = Array.from(cornerText.matchAll(/-?\d+(?:\.\d+)?/g)).map((m) => Number(m[0]));
    const pairs: [number, number][] = [];
    for (let i = 0; i + 1 < nums.length; i += 2) {
      const a = nums[i], b = nums[i + 1];
      const latFirst = a >= 7 && a <= 11 && b <= -82 && b >= -86;
      const lonFirst = b >= 7 && b <= 11 && a <= -82 && a >= -86;
      if (latFirst) pairs.push([b, a]); else if (lonFirst) pairs.push([a, b]);
    }
    if (pairs.length < 3) { flash("Need at least three corners as latitude, longitude pairs inside the Osa region."); return; }
    setVertices(pairs); setShowCorners(false); setDrawMode(false);
    const poly = polygonFromVertices(pairs)!;
    const c = { lon: pairs.reduce((a, v) => a + v[0], 0) / pairs.length, lat: pairs.reduce((a, v) => a + v[1], 0) / pairs.length };
    setProtectedHit([]);
    setFocus({ ...c, zoom: 15 });
    probe(c, poly);
  };

  const finishDraw = () => {
    setDrawMode(false);
    const poly = polygonFromVertices(vertices);
    if (poly) {
      const xs = vertices.map((v) => v[0]), ys = vertices.map((v) => v[1]);
      const c = { lon: xs.reduce((a, b) => a + b, 0) / xs.length, lat: ys.reduce((a, b) => a + b, 0) / ys.length };
      setProtectedHit([]);
      probe(c, poly);
    }
  };

  const save = async () => {
    if (!pin) return;
    setSaving(true);
    try {
      const poly = polygonFromVertices(vertices);
      const p = await api.createParcel({
        name: form.name || activeListing?.title || (report?.place?.locality ? `Lot near ${report.place.locality}` : `Lot ${fmt.coord(pin.lat, pin.lon)}`),
        lat: pin.lat, lon: pin.lon, polygon: poly,
        price_usd: form.price_usd ? Number(form.price_usd) : (activeListing?.price_usd ?? null),
        area_m2: form.area_m2 ? Number(form.area_m2) : (report?.polygon?.area_m2 ?? activeListing?.area_m2 ?? null),
        listing_url: form.listing_url || activeListing?.url || null, notes: form.notes || null,
      });
      if ((p as Parcel & { already_saved?: boolean }).already_saved) { flash("Already in your collection."); setFocus({ lat: p.lat, lon: p.lon }); return; }
      setParcels((ps) => [p, ...ps]);
      setForm({ name: "", price_usd: "", area_m2: "", listing_url: "", notes: "" });
      setVertices([]); setPin(null); setReport(null); setProtectedHit([]);
      setFocus({ lat: p.lat, lon: p.lon });
    } catch (e) { setError(String(e)); }
    finally { setSaving(false); }
  };

  const openListing = useCallback(async (idOrListing: number | Listing) => {
    try {
      const l = typeof idOrListing === "number" ? await api.listing(idOrListing) : idOrListing;
      setActiveListing(l); setError(null); setReport(null); setVertices([]); setProtectedHit([]); setLocalityCircle(null);
      setForm({
        name: l.title,
        price_usd: l.price_usd != null ? String(Math.round(l.price_usd)) : "",
        area_m2: l.area_m2 != null ? String(Math.round(l.area_m2)) : "",
        listing_url: l.url,
        notes: [l.place_name || l.locality ? `Listed near ${l.place_name || l.locality}.` : "", l.tenure !== "unknown" ? `Listing says ${l.tenure}.` : "", (l.description || "").replace(/\s+/g, " ").trim().slice(0, 280)].filter(Boolean).join(" "),
      });
      if (l.lat == null || l.lon == null) { setPin(null); flash("This listing has no location yet. Click the map or type corners, then set it."); return; }
      const ll = { lat: l.lat, lon: l.lon };
      setFocus({ ...ll, zoom: l.location_grade === "locality" ? 13 : 15 });
      if (l.location_grade === "locality") { setLocalityCircle({ ...ll, radius_m: l.place_radius_m ?? 800 }); setPin(null); } else { setPin(ll); if (l.manual_polygon) setVertices(l.manual_polygon.coordinates[0].slice(0, -1) as [number, number][]); }
      setLoading(true);
      const id = ++reqId.current;
      try {
        const r = l.risk && l.risk.scale ? l.risk : await api.listingRisk(l.id);
        if (id === reqId.current) setReport(r);
      } catch (e) { if (id === reqId.current) setError(String(e)); }
      finally { if (id === reqId.current) setLoading(false); }
    } catch (e) { setError(String(e)); }
  }, [flash]);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("listing");
    if (id) Promise.resolve().then(() => openListing(Number(id)));
  }, [openListing]);

  const setListingLocation = async () => {
    if (!activeListing || !pin) return;
    setSaving(true);
    try {
      const poly = polygonFromVertices(vertices);
      const l = await api.locateListing(activeListing.id, pin.lat, pin.lon, poly);
      setActiveListing(l); setLocalityCircle(null); setListingsVersion((v) => v + 1);
      if (l.risk) setReport(l.risk);
      flash("Location saved to the listing.");
    } catch (e) { setError(String(e)); } finally { setSaving(false); }
  };

  const closeListing = () => { setActiveListing(null); setLocalityCircle(null); setPin(null); setReport(null); setVertices([]); setForm({ name: "", price_usd: "", area_m2: "", listing_url: "", notes: "" }); window.history.replaceState(null, "", "/"); };

  const search = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!q.trim()) return;
    // "8.53, -83.30" style input
    const m = q.match(/^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*$/);
    if (m) { const ll = { lat: Number(m[1]), lon: Number(m[2]) }; setFocus({ ...ll, zoom: 14 }); probe(ll); setHits([]); return; }
    try { setHits(await api.geocode(q)); } catch (err) { setError(String(err)); }
  };

  return (
    <div className="flex-1 min-h-0 flex flex-col md:flex-row">
      {/* left: collection (desktop only; on phones the Collection page serves this) */}
      <aside className="hidden md:flex w-72 shrink-0 border-r hairline flex-col min-h-0">
        <form onSubmit={search} className="p-4 border-b hairline">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Place or “8.53, -83.30”" className="input" />
          {hits.length > 0 && (
            <ul className="mt-2 text-[12px] space-y-1">
              {hits.map((h, i) => (
                <li key={i}><button type="button" className="text-left text-mist hover:text-chartreuse" onClick={() => { setFocus({ lat: h.lat, lon: h.lon, zoom: 14 }); probe({ lat: h.lat, lon: h.lon }); setHits([]); }}>{h.name}</button></li>
              ))}
            </ul>
          )}
        </form>
        <div className="px-4 pt-4 pb-2 flex items-baseline justify-between">
          <p className="eyebrow">Collection · {parcels.length}</p>
          <Link href="/parcels" className="text-[11px] tracking-[0.14em] uppercase text-mist hover:text-chartreuse">Open</Link>
        </div>
        <ul className="flex-1 overflow-y-auto scroll-thin px-2 pb-4">
          {parcels.length === 0 && <li className="px-2 text-[12.5px] text-dust leading-relaxed">Click anywhere on the map to read the land. Save what deserves a second look.</li>}
          {parcels.map((p) => (
            <li key={p.id}>
              <button onClick={() => setFocus({ lat: p.lat, lon: p.lon })} className="w-full text-left px-2 py-2 rounded-md hover:bg-ink-3 transition flex items-start gap-3">
                <Dot level={p.risk?.overall.level ?? "none"} className="mt-1.5" />
                <span className="min-w-0 flex-1">
                  <span className="block font-display text-[17px] leading-tight text-beige truncate">{p.name}</span>
                  <span className="block text-[11px] text-mist">
                    {p.risk?.overall.score != null ? `${p.risk.overall.score}/100` : "unscored"} · {fmt.usd(p.price_usd)} · {fmt.ha(p.area_m2)}
                  </span>
                </span>
                <Link href={`/parcels/${p.id}`} onClick={(e) => e.stopPropagation()} className="text-dust hover:text-chartreuse text-xs mt-1">→</Link>
              </button>
            </li>
          ))}
        </ul>
        <div className="border-t hairline p-4">
          <button onClick={() => setShowLayers(!showLayers)} className="w-full flex justify-between items-center eyebrow hover:text-chartreuse">
            <span>Layers</span><span>{showLayers ? "–" : "+"}</span>
          </button>
          {showLayers && <div className="mt-3 max-h-72 overflow-y-auto scroll-thin"><LayerPanel layers={layers} setLayers={setLayers} basemap={basemap} setBasemap={setBasemap} hillshade={hillshade} setHillshade={setHillshade} /></div>}
          {health && !health.ok && <p className="mt-2 text-[11px] text-risk-red break-words">API offline. {health.reason ?? "Start the backend."}</p>}
          {health?.ok && health.missing.length > 0 && <p className="mt-2 text-[11px] text-risk-amber">Data pack incomplete: {health.missing.length} files missing.</p>}
        </div>
      </aside>

      {/* centre: map */}
      <section className="relative min-w-0 h-[48vh] shrink-0 md:h-auto md:flex-1">
        <form onSubmit={search} className="md:hidden absolute top-2 left-2 right-2 z-10"><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Place or “8.53, -83.30”" className="input !py-1.5 !text-[13px] panel" /></form>
        <OsaMap parcels={parcels} pin={pin} vertices={vertices} drawMode={drawMode} basemap={basemap} hillshade={hillshade} layers={layers} focus={focus} showPlaces={showPlaces} showListings={showListings} listingsVersion={listingsVersion} localityCircle={localityCircle} onListingClick={(id) => openListing(id)} onClick={onMapClick} onParcelClick={(p) => { setFocus({ lat: p.lat, lon: p.lon }); setProtectedHit([]); probe({ lat: p.lat, lon: p.lon }); }} />
        <div className="absolute top-14 left-2 md:top-4 md:left-4 flex flex-wrap items-center gap-2 max-w-[calc(100%-16px)] md:max-w-[calc(100%-70px)]">
          <div className="panel rounded-full p-1 flex">
            <button className={`btn !border-0 !px-3 md:!px-4 !text-[10px] md:!text-xs ${!drawMode ? "btn-solid" : ""}`} onClick={() => { setDrawMode(false); }}>Point</button>
            <button className={`btn !border-0 !px-3 md:!px-4 !text-[10px] md:!text-xs ${drawMode ? "btn-solid" : ""}`} onClick={() => { setDrawMode(true); setVertices([]); }}>Draw lot</button>
            <button className={`btn !border-0 !px-3 md:!px-4 !text-[10px] md:!text-xs ${showCorners ? "btn-solid" : ""}`} onClick={() => setShowCorners(!showCorners)}>Type corners</button>
          </div>
          {drawMode && (
            <>
              <button className="btn btn-solid" onClick={finishDraw} disabled={vertices.length < 3}>Finish ({vertices.length})</button>
              <button className="btn panel" onClick={() => setVertices((v) => v.slice(0, -1))} disabled={!vertices.length}>Undo</button>
              <button className="btn panel" onClick={() => { setDrawMode(false); setVertices([]); }}>Cancel</button>
            </>
          )}
          {!drawMode && vertices.length >= 3 && <button className="btn panel" onClick={() => setVertices([])}>Clear outline</button>}
        </div>
        <p className="hidden md:block absolute top-16 left-4 text-[11px] tracking-[0.14em] uppercase text-chartreuse">
          {drawMode ? <span className="breathe">Click each corner of the lot, then Finish</span> : <span className="text-mist">Click the map to read a point</span>}
        </p>
        {showCorners && (
          <div className="absolute top-28 md:top-24 left-2 md:left-4 panel rounded-md p-3 w-[calc(100%-16px)] md:w-80 z-10">
            <p className="eyebrow mb-2">Corners from the broker</p>
            <textarea className="input text-[12px]" rows={5} placeholder={"One corner per line, e.g.\n8.49278, -83.31767\n8.49475, -83.30807\n8.48984, -83.30840"} value={cornerText} onChange={(e) => setCornerText(e.target.value)} />
            <div className="mt-2 flex gap-2">
              <button className="btn btn-solid" onClick={useTypedCorners}>Use corners</button>
              <button className="btn" onClick={() => { setShowCorners(false); setCornerText(""); }}>Close</button>
            </div>
            <p className="mt-2 text-[11px] text-dust">Decimal degrees in any order; the lot is drawn, zoomed to and assessed.</p>
          </div>
        )}
        {notice && <p className="absolute top-28 left-4 panel rounded-md px-4 py-2 text-[12px] text-risk-amber border-risk-amber/40">{notice}</p>}
        <label className="absolute top-[6.5rem] md:top-auto md:bottom-8 left-2 md:left-4 panel rounded-full px-3 py-1 text-[11px] tracking-[0.12em] uppercase text-mist flex items-center gap-2 cursor-pointer">
          <input type="checkbox" checked={showPlaces} onChange={(e) => setShowPlaces(e.target.checked)} className="accent-[#d8e27f]" /> places &amp; roads
        </label>
        <label className="absolute top-[6.5rem] md:top-auto md:bottom-8 left-[9.5rem] md:left-44 panel rounded-full px-3 py-1 text-[11px] tracking-[0.12em] uppercase text-mist flex items-center gap-2 cursor-pointer">
          <input type="checkbox" checked={showListings} onChange={(e) => setShowListings(e.target.checked)} className="accent-[#d8e27f]" /> listings
        </label>
      </section>

      {/* right: reading (below the map on phones) */}
      <aside className="w-full md:w-[440px] shrink-0 flex-1 md:flex-none min-h-0 border-t md:border-t-0 md:border-l hairline overflow-y-auto scroll-thin">
        {activeListing && (
          <div className="px-6 pt-5 pb-4 border-b hairline bg-ink-2/60">
            <div className="flex items-baseline justify-between gap-3">
              <p className="eyebrow">Listing · {GRADE_LABELS[activeListing.location_grade]}</p>
              <button onClick={closeListing} className="text-dust hover:text-beige text-xs">close listing</button>
            </div>
            <p className="font-display text-2xl leading-tight text-beige mt-1">{activeListing.title}</p>
            <p className="text-[12.5px] text-mist mt-1">{fmt.usd(activeListing.price_usd)} · {fmt.ha(activeListing.area_m2)} · {fmt.perM2(activeListing.price_usd, activeListing.area_m2)}{activeListing.place_name ? ` · ${activeListing.place_name}` : activeListing.locality ? ` · ${activeListing.locality}` : ""}</p>
            <div className="mt-2 flex flex-wrap gap-1">
              {activeListing.tenure !== "unknown" && <span className={`text-[10px] tracking-[0.1em] uppercase px-1.5 py-0.5 rounded border ${activeListing.tenure === "titled" ? "border-risk-green/40 text-risk-green" : "border-risk-amber/40 text-risk-amber"}`}>{activeListing.tenure}</span>}
              {activeListing.land_types.map((t) => <span key={t} className="text-[10px] tracking-[0.1em] uppercase px-1.5 py-0.5 rounded border border-line text-dust">{t}</span>)}
            </div>
            <div className="mt-3 flex flex-wrap gap-2 text-[11px] tracking-[0.12em] uppercase">
              <a href={activeListing.url} target="_blank" rel="noreferrer" className="text-chartreuse hover:underline">Open the listing ↗</a>
              <Link href="/listings" className="text-mist hover:text-chartreuse">All listings</Link>
              {pin && (activeListing.location_grade !== "manual" || vertices.length >= 3) && <button onClick={setListingLocation} disabled={saving} className="text-risk-amber hover:underline">{vertices.length >= 3 ? "Set this outline as its location" : "Set this pin as its location"}</button>}
            </div>
            {activeListing.location_grade === "locality" && <p className="mt-2 text-[11.5px] text-dust">Placed at the village the listing names. To read the parcel itself, click where it is or type the corners from the broker, then set the location.</p>}
            {activeListing.location_grade === "none" && <p className="mt-2 text-[11.5px] text-dust">No place could be matched from the listing. Click the map where it is, or type the corners, then set the location.</p>}
          </div>
        )}
        {!pin && !activeListing && (
          <div className="p-5 md:p-8">
            <p className="eyebrow">Reading the land</p>
            <h1 className="font-display text-3xl md:text-4xl font-light leading-tight mt-2 text-beige">Where the ground is <em className="text-chartreuse">steady</em>, dry, and yours to keep.</h1>
            <p className="mt-4 text-[13px] text-mist leading-relaxed">
              Click a point for elevation, slope, flood and landslide exposure, faults, soil, canopy and protected-area boundaries, each traced to its source. Draw an outline to size a lot. Save it to the collection to add the climate outlook and keep notes.
            </p>
            <div className="mt-6 text-[12.5px] text-mist leading-relaxed space-y-2 border-t hairline pt-5">
              <p><span className="text-beige">Point</span> · click anywhere to read that spot.</p>
              <p><span className="text-beige">Draw lot</span> · switch the toggle at the top of the map, click each corner of the land, press Finish. The outline is sized, its elevation range read, and the whole area assessed. Save it to keep the outline on the map.</p>
              <p><span className="text-beige">Type corners</span> · paste the corner coordinates a broker gives you and the lot is drawn for you.</p>
              <p><span className="text-risk-green">Hatched green</span> areas are protected land. Clicking inside one shows a warning before anything else.</p>
              <p><span className="text-beige">Places &amp; roads</span> · the switch at the bottom-left shows towns, villages and the road network. Pale roads are paved, grey ones are unpaved or untagged, dashed ones are tracks.</p>
            </div>
            <p className="mt-6 text-[11px] text-dust">Official CNE hazard mapping · Copernicus 30 m terrain · JRC GloFAS · SoilGrids · GEM faults · USGS · OpenStreetMap</p>
          </div>
        )}
        {(pin || (activeListing && report)) && (
          <div className="p-6">
            <div className="flex items-baseline justify-between">
              <p className="eyebrow">{pin ? (report?.polygon?.corners ? `Outline · centre ${fmt.coord(pin.lat, pin.lon)}` : fmt.coord(pin.lat, pin.lon)) : `Village scale · ${activeListing?.place_name ?? ""}`}</p>
              {pin && <button onClick={() => { setPin(null); setReport(null); setProtectedHit([]); }} className="text-dust hover:text-beige text-xs">close</button>}
            </div>
            {(() => {
              const names = protectedHit.length ? protectedHit : ((report?.categories.protected?.data.inside as string[] | undefined) ?? []);
              return names.length > 0 ? (
                <div className="mt-4 rounded-md border border-risk-red/60 bg-risk-red/10 p-4">
                  <p className="eyebrow !text-risk-red">Protected land</p>
                  <p className="font-display text-2xl leading-tight text-beige mt-1">Inside {names.join(" and ")}</p>
                  {names.map((n) => <p key={n} className="text-[12.5px] text-beige/85 mt-2 leading-relaxed">{protectedMeaning(n)}</p>)}
                  <p className="text-[11px] text-dust mt-2">Boundary from OpenStreetMap; SINAC is the authority.</p>
                </div>
              ) : null;
            })()}
            {loading && <p className="font-display text-xl text-mist mt-3 breathe">Reading the land…</p>}
            {error && <p className="text-xs text-risk-red mt-3">{error}</p>}
            {report && (
              <div className="mt-4">
                {report.polygon && !report.polygon.error && (
                  <p className="mb-4 font-display text-xl text-beige">{report.polygon.area_ha} ha <span className="text-mist">· {report.polygon.perimeter_m?.toLocaleString()} m around · {report.polygon.elevation_min_m}–{report.polygon.elevation_max_m} m</span></p>
                )}
                <RiskReport r={report} compact />
                {pin && (
                  <div className="mt-6 border-t hairline pt-1">
                    <Imagery lat={pin.lat} lon={pin.lon} polygon={polygonFromVertices(vertices)} onCompare={(b) => { setBasemap(b); setFocus({ lat: pin.lat, lon: pin.lon, zoom: 16 }); }} />
                  </div>
                )}
                {pin && <div className="mt-6 border-t hairline pt-5">
                  <p className="eyebrow mb-3">Save to collection{activeListing ? <span className="text-dust normal-case tracking-normal"> · filled from the listing, edit anything</span> : null}</p>
                  <div className="space-y-2">
                    <input className="input" placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
                    <div className="flex gap-2">
                      <input className="input" placeholder="Asking price USD" inputMode="numeric" value={form.price_usd} onChange={(e) => setForm({ ...form, price_usd: e.target.value })} />
                      <input className="input" placeholder={report.polygon?.area_m2 ? `Area m² (${report.polygon.area_m2})` : "Area m²"} inputMode="numeric" value={form.area_m2} onChange={(e) => setForm({ ...form, area_m2: e.target.value })} />
                    </div>
                    <input className="input" placeholder="Listing URL" value={form.listing_url} onChange={(e) => setForm({ ...form, listing_url: e.target.value })} />
                    <textarea className="input" rows={3} placeholder="Notes: road, water source, title, neighbours…" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
                    <button className="btn btn-solid w-full justify-center" onClick={save} disabled={saving}>{saving ? "Saving & adding climate outlook…" : "Save parcel"}</button>
                  </div>
                </div>}
              </div>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
