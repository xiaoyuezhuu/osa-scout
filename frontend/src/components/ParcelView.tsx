"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import OsaMap, { DEFAULT_LAYERS, type Basemap } from "@/components/OsaMap";
import Imagery from "@/components/Imagery";
import RiskReport from "@/components/RiskReport";
import { api, fmt } from "@/lib/api";
import type { Parcel } from "@/lib/types";

const STATUSES: Parcel["status"][] = ["watching", "shortlist", "visited", "rejected"];

export default function ParcelView({ id }: { id: string }) {
  const router = useRouter();
  const [p, setP] = useState<Parcel | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [edit, setEdit] = useState<{ name: string; price_usd: string; area_m2: string; listing_url: string; notes: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [basemap, setBasemap] = useState<Basemap>("satellite");
  const [copied, setCopied] = useState(false);
  const share = async () => {
    if (!p) return;
    const url = `${window.location.origin}/parcels/${p.id}`;
    const nav = navigator as Navigator & { share?: (d: { title: string; url: string }) => Promise<void> };
    try {
      const touch = window.matchMedia("(pointer: coarse)").matches;
      if (touch && nav.share) await nav.share({ title: `${p.name} · Osa Scout`, url }); else await navigator.clipboard.writeText(url);
      setCopied(true); setTimeout(() => setCopied(false), 2000);
    } catch { /* dismissed */ }
  };

  useEffect(() => { api.parcel(id).then(setP).catch((e) => setErr(String(e))); }, [id]);

  const startEdit = () => p && setEdit({ name: p.name, price_usd: p.price_usd?.toString() ?? "", area_m2: p.area_m2?.toString() ?? "", listing_url: p.listing_url ?? "", notes: p.notes ?? "" });
  const saveEdit = async () => {
    if (!p || !edit) return;
    setBusy(true);
    try {
      setP(await api.patchParcel(p.id, { name: edit.name, price_usd: edit.price_usd ? Number(edit.price_usd) : null, area_m2: edit.area_m2 ? Number(edit.area_m2) : null, listing_url: edit.listing_url || null, notes: edit.notes || null }));
      setEdit(null);
    } catch (e) { setErr(String(e)); } finally { setBusy(false); }
  };
  const setStatus = async (s: Parcel["status"]) => { if (p) setP(await api.patchParcel(p.id, { status: s })); };
  const reassess = async () => { if (!p) return; setBusy(true); try { setP(await api.reassess(p.id)); } finally { setBusy(false); } };
  const remove = async () => { if (!p || !confirm(`Remove “${p.name}” from the collection?`)) return; await api.deleteParcel(p.id); router.push("/parcels"); };

  if (err) return <p className="p-10 text-risk-red text-sm">{err}</p>;
  if (!p) return <p className="p-10 text-mist font-display text-xl breathe">Opening…</p>;
  const r = p.risk;

  return (
    <div className="flex-1 min-h-0 flex flex-col md:flex-row">
      <section className="relative h-[40vh] shrink-0 md:h-auto md:w-[46%] md:min-w-[380px] border-b md:border-b-0 md:border-r hairline">
        <OsaMap parcels={[p]} pin={null} vertices={[]} drawMode={false} basemap={basemap} hillshade layers={{ ...DEFAULT_LAYERS, cne_flood_tr50: true, cne_landslides: true, cne_faults: true }} focus={{ lat: p.lat, lon: p.lon, zoom: 14.5 }} onClick={() => {}} showPlaces={false} />
        <Link href="/" className="absolute top-4 left-4 btn panel">← Map</Link>
      </section>
      <section className="flex-1 overflow-y-auto scroll-thin">
        <div className="max-w-2xl px-4 md:px-8 py-6 md:py-8">
          <p className="eyebrow">{r?.place?.display_name ?? fmt.coord(p.lat, p.lon)}</p>
          {edit ? (
            <div className="mt-3 space-y-2">
              <input className="input font-display text-2xl" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
              <div className="flex gap-2">
                <input className="input" placeholder="Asking price USD" value={edit.price_usd} onChange={(e) => setEdit({ ...edit, price_usd: e.target.value })} />
                <input className="input" placeholder="Area m²" value={edit.area_m2} onChange={(e) => setEdit({ ...edit, area_m2: e.target.value })} />
              </div>
              <input className="input" placeholder="Listing URL" value={edit.listing_url} onChange={(e) => setEdit({ ...edit, listing_url: e.target.value })} />
              <textarea className="input" rows={5} placeholder="Notes" value={edit.notes} onChange={(e) => setEdit({ ...edit, notes: e.target.value })} />
              <div className="flex gap-2"><button className="btn btn-solid" onClick={saveEdit} disabled={busy}>Save</button><button className="btn" onClick={() => setEdit(null)}>Cancel</button></div>
            </div>
          ) : (
            <>
              <h1 className="font-display text-3xl md:text-5xl font-light leading-tight text-beige mt-2">{p.name}</h1>
              <p className="mt-3 text-[13px] text-mist">
                {fmt.usd(p.price_usd)} · {fmt.ha(p.area_m2)} · {fmt.perM2(p.price_usd, p.area_m2)}
                {p.listing_url && <> · <a href={p.listing_url} target="_blank" rel="noreferrer" className="text-chartreuse hover:underline">listing ↗</a></>}
              </p>
              {p.notes && <p className="mt-4 text-[13.5px] text-beige/85 leading-relaxed whitespace-pre-wrap border-l border-sage/40 pl-4 italic">{p.notes}</p>}
            </>
          )}

          <div className="mt-5 flex flex-wrap items-center gap-2">
            {STATUSES.map((s) => <button key={s} onClick={() => setStatus(s)} className={`btn !py-1 ${p.status === s ? "btn-solid" : ""}`}>{s}</button>)}
            <span className="flex-1" />
            {!edit && <button className="btn" onClick={share}>{copied ? "Link copied" : "Share"}</button>}
            {!edit && <button className="btn" onClick={startEdit}>Edit</button>}
            <button className="btn" onClick={reassess} disabled={busy}>{busy ? "…" : "Re-assess"}</button>
            <button className="btn !border-risk-red/40 !text-risk-red" onClick={remove}>Remove</button>
          </div>
          {p.rating && (
            <p className="mt-3 text-[12.5px] text-mist"><span className="font-display text-2xl text-beige mr-2">{p.rating.overall ?? "–"}<span className="text-sm text-dust">/10</span></span> land {p.rating.land ?? "–"} · value {p.rating.value ?? "–"} · listing {p.rating.listing} <Link href="/compare" className="text-chartreuse hover:underline ml-2">compare</Link></p>
          )}
          <p className="mt-2 text-[11px] text-dust">Assessed {p.risk_at?.replace("T", " ") ?? "never"} · {fmt.coord(p.lat, p.lon)}{r?.polygon?.area_ha ? ` · outline ${r.polygon.area_ha} ha, ${r.polygon.elevation_min_m}–${r.polygon.elevation_max_m} m` : ""}</p>


          <div className="mt-8">
            {r ? <RiskReport r={r} /> : <p className="text-mist">No assessment yet.</p>}
          </div>
          <div className="mt-6 border-t hairline pt-1">
            <Imagery lat={p.lat} lon={p.lon} polygon={p.polygon} onCompare={(b) => setBasemap(b)} />
          </div>
        </div>
      </section>
    </div>
  );
}
