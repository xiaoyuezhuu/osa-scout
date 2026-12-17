import type { Parcel, RiskReport, ClimateProjection, Listing, ListingFacets } from "./types";

async function j<T>(input: string, init?: RequestInit): Promise<T> {
  const r = await fetch(input, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) } });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}: ${await r.text()}`);
  return r.json() as Promise<T>;
}

export const api = {
  health: () => j<{ ok: boolean; datapack: { built: string | null; missing: string[] } }>("/api/health"),
  risk: (lat: number, lon: number, full = false) => j<RiskReport>(`/api/risk?lat=${lat}&lon=${lon}${full ? "&full=1" : ""}`),
  riskOutline: (lat: number, lon: number, polygon: GeoJSON.Polygon, full = false) => j<RiskReport>("/api/risk", { method: "POST", body: JSON.stringify({ lat, lon, polygon, full }) }),
  land: (lat: number, lon: number) => j<{ land: boolean; elevation_m: number | null }>(`/api/land?lat=${lat}&lon=${lon}`),
  climate: (lat: number, lon: number) => j<ClimateProjection>(`/api/climate?lat=${lat}&lon=${lon}`),
  geocode: (q: string) => j<{ name: string; lat: number; lon: number }[]>(`/api/geocode?q=${encodeURIComponent(q)}`),
  parcels: () => j<Parcel[]>("/api/parcels"),
  parcel: (id: number | string) => j<Parcel>(`/api/parcels/${id}`),
  createParcel: (p: Partial<Parcel>) => j<Parcel>("/api/parcels", { method: "POST", body: JSON.stringify(p) }),
  patchParcel: (id: number, p: Partial<Parcel>) => j<Parcel>(`/api/parcels/${id}`, { method: "PATCH", body: JSON.stringify(p) }),
  reassess: (id: number) => j<Parcel>(`/api/parcels/${id}/assess`, { method: "POST" }),
  deleteParcel: (id: number) => j<{ deleted: number }>(`/api/parcels/${id}`, { method: "DELETE" }),
  listings: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = Object.entries(params).filter(([, v]) => v !== undefined && v !== "" && v !== false).map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
    return j<Listing[]>(`/api/listings${qs ? "?" + qs : ""}`);
  },
  listingFacets: () => j<ListingFacets>("/api/listings/facets"),
  listing: (id: number | string) => j<Listing>(`/api/listings/${id}`),
  listingRisk: (id: number, full = false) => j<RiskReport>(`/api/listings/${id}/risk${full ? "?full=1" : ""}`, { method: "POST" }),
  locateListing: (id: number, lat: number, lon: number, polygon: GeoJSON.Polygon | null) => j<Listing>(`/api/listings/${id}/locate`, { method: "POST", body: JSON.stringify({ lat, lon, polygon }) }),
  hideListing: (id: number) => j<{ id: number }>(`/api/listings/${id}/hide`, { method: "POST" }),
  startScrape: (only?: string[]) => j<{ started: boolean; reason?: string }>("/api/scrape", { method: "POST", body: JSON.stringify({ only: only ?? null }) }),
  scrapeStatus: () => j<{ running: boolean; log: string[]; started: string | null; finished: string | null }>("/api/scrape/status"),
};

export const fmt = {
  usd: (v: number | null | undefined) => (v == null ? "—" : `$${Math.round(v).toLocaleString()}`),
  ha: (m2: number | null | undefined) => (m2 == null ? "—" : `${(m2 / 10_000).toFixed(2)} ha`),
  perM2: (price: number | null | undefined, m2: number | null | undefined) =>
    price == null || !m2 ? "—" : `$${(price / m2).toFixed(1)}/m²`,
  coord: (lat: number, lon: number) => `${lat.toFixed(5)}, ${lon.toFixed(5)}`,
};
