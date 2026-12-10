"use client";

import { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type { Parcel } from "@/lib/types";
import { PLACES } from "@/lib/places";

export type LatLon = { lat: number; lon: number };
export type ClickContext = { protectedNames: string[] };
export type Basemap = "dark" | "satellite" | "wb2014" | "wb2018" | "wb2022";
// Esri World Imagery Wayback releases (keyless WMTS); ids from waybackconfig.json
export const WAYBACK: Record<string, { id: number; label: string }> = { wb2014: { id: 10, label: "2014" }, wb2018: { id: 13161, label: "2018" }, wb2022: { id: 42663, label: "2022" } };

export interface Overlay { id: string; label: string; type: "line" | "fill"; color: string; dash?: boolean; group: string }

export const OVERLAYS: Overlay[] = [
  { id: "osm_waterways", label: "Rivers & streams", type: "line", color: "#7fb0c9", group: "Water" },
  { id: "osm_coastline", label: "Coastline", type: "line", color: "#88c4c4", group: "Water" },
  { id: "cne_flood_potential", label: "CNE flood-potential areas", type: "fill", color: "#d9806e", group: "CNE official" },
  { id: "cne_flood_tr50", label: "CNE 50-year flood zones", type: "fill", color: "#e3bb6a", group: "CNE official" },
  { id: "cne_coastal_flood", label: "CNE coastal floodable", type: "fill", color: "#b48fd9", group: "CNE official" },
  { id: "cne_landslides", label: "CNE landslides", type: "fill", color: "#e39a6a", group: "CNE official" },
  { id: "cne_landslide_crowns", label: "CNE landslide crowns", type: "line", color: "#ffb07a", group: "CNE official" },
  { id: "cne_faults", label: "CNE faults", type: "line", color: "#f0d6a0", dash: true, group: "Seismic" },
  { id: "gem_faults_region", label: "GEM active faults", type: "line", color: "#ff8f6b", dash: true, group: "Seismic" },
  { id: "osm_protected_areas", label: "Protected areas", type: "fill", color: "#a9c95a", group: "Land" },
];

export const DEFAULT_LAYERS: Record<string, boolean> = Object.fromEntries(
  OVERLAYS.map((o) => [o.id, ["osm_waterways", "osm_protected_areas", "cne_flood_potential"].includes(o.id)]),
);

interface Props {
  parcels: Parcel[];
  pin: LatLon | null;
  vertices: [number, number][];
  drawMode: boolean;
  basemap: Basemap;
  hillshade: boolean;
  layers: Record<string, boolean>;
  focus: (LatLon & { zoom?: number }) | null;
  onClick: (ll: LatLon, ctx: ClickContext) => void;
  showPlaces?: boolean;
  onParcelClick?: (p: Parcel) => void;
  className?: string;
}

const CENTER: [number, number] = [-83.35, 8.58];

function buildStyle(): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {
      dark: {
        type: "raster", tileSize: 256, maxzoom: 16,
        tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"],
        attribution: "Basemap © Esri, HERE, Garmin, OpenStreetMap contributors",
      },
      darklabels: {
        type: "raster", tileSize: 256, maxzoom: 16,
        tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}"],
      },
      satellite: {
        type: "raster", tileSize: 256,
        tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
        attribution: "Imagery © Esri, Maxar, Earthstar Geographics",
      },
      ...Object.fromEntries(Object.entries(WAYBACK).map(([k, v]) => [k, {
        type: "raster", tileSize: 256, maxzoom: 18,
        tiles: [`https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/${v.id}/{z}/{y}/{x}`],
        attribution: `Imagery ${v.label} © Esri Wayback`,
      }])),
      terrain: {
        type: "raster-dem", tileSize: 256, encoding: "terrarium", maxzoom: 15,
        tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"],
        attribution: "Terrain: Mapzen/AWS Terrain Tiles",
      },
    },
    layers: [
      { id: "bg", type: "background", paint: { "background-color": "#090a08" } },
      { id: "dark", type: "raster", source: "dark", paint: { "raster-opacity": 0.85, "raster-brightness-max": 0.55, "raster-saturation": -0.4 } },
      { id: "satellite", type: "raster", source: "satellite", layout: { visibility: "none" }, paint: { "raster-saturation": -0.25, "raster-brightness-max": 0.85 } },
      ...Object.keys(WAYBACK).map((k) => ({ id: k, type: "raster" as const, source: k, layout: { visibility: "none" as const }, paint: { "raster-saturation": -0.25, "raster-brightness-max": 0.85 } })),
      { id: "hillshade", type: "hillshade", source: "terrain", layout: { visibility: "visible" },
        paint: { "hillshade-exaggeration": 0.45, "hillshade-shadow-color": "#000000", "hillshade-highlight-color": "#d8e27f", "hillshade-accent-color": "#1a1d16" } },
      { id: "darklabels", type: "raster", source: "darklabels", minzoom: 12.5, paint: { "raster-opacity": 0.7 } },
    ],
  };
}

export default function OsaMap({ parcels, pin, vertices, drawMode, basemap, hillshade, layers, focus, onClick, onParcelClick, showPlaces = true, className = "" }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const ready = useRef(false);
  const pinMarker = useRef<maplibregl.Marker | null>(null);
  const parcelMarkers = useRef<maplibregl.Marker[]>([]);
  const placeMarkers = useRef<maplibregl.Marker[]>([]);
  const labelMarkers = useRef<maplibregl.Marker[]>([]);
  const clickRef = useRef(onClick);
  const parcelClickRef = useRef(onParcelClick);
  const drawRef = useRef(drawMode);
  const showPlacesRef = useRef(showPlaces);
  useEffect(() => { clickRef.current = onClick; parcelClickRef.current = onParcelClick; drawRef.current = drawMode; showPlacesRef.current = showPlaces; }, [onClick, onParcelClick, drawMode, showPlaces]);

  // init
  useEffect(() => {
    if (!el.current || map.current) return;
    // MapLibre v6 ships its worker as a separate ES module; serve a copy from /public so Turbopack does not rewrite its URL.
    maplibregl.setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");
    const m = new maplibregl.Map({ container: el.current, style: buildStyle(), center: CENTER, zoom: 10.1, minZoom: 7, maxZoom: 18, attributionControl: { compact: true } });
    m.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    m.on("load", () => {
      // diagonal hatch for protected land
      const hatch = document.createElement("canvas"); hatch.width = 12; hatch.height = 12;
      const ctx = hatch.getContext("2d")!; ctx.strokeStyle = "rgba(169,201,90,0.55)"; ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(-2, 14); ctx.lineTo(14, -2); ctx.moveTo(-2, 2); ctx.lineTo(2, -2); ctx.moveTo(10, 14); ctx.lineTo(14, 10); ctx.stroke();
      m.addImage("hatch", ctx.getImageData(0, 0, 12, 12), { pixelRatio: 1 });
      // overlays
      for (const o of OVERLAYS) {
        m.addSource(o.id, { type: "geojson", data: `/api/layers/${o.id}` });
        if (o.id === "osm_protected_areas") {
          m.addLayer({ id: `${o.id}-fill`, type: "fill", source: o.id, paint: { "fill-pattern": "hatch", "fill-opacity": ["interpolate", ["linear"], ["zoom"], 9, 0.35, 12, 0.7, 14, 0.9] } });
          m.addLayer({ id: `${o.id}-line`, type: "line", source: o.id, paint: { "line-color": o.color, "line-opacity": 0.95, "line-width": ["interpolate", ["linear"], ["zoom"], 9, 1.5, 14, 3] } });
        } else if (o.type === "fill") {
          m.addLayer({ id: `${o.id}-fill`, type: "fill", source: o.id, paint: { "fill-color": o.color, "fill-opacity": 0.18 } });
          m.addLayer({ id: `${o.id}-line`, type: "line", source: o.id, paint: { "line-color": o.color, "line-opacity": 0.7, "line-width": 1 } });
        } else {
          m.addLayer({ id: `${o.id}-line`, type: "line", source: o.id, paint: { "line-color": o.color, "line-opacity": o.id === "osm_waterways" ? 0.55 : 0.85, "line-width": o.id === "osm_waterways" ? ["interpolate", ["linear"], ["zoom"], 9, 0.6, 14, 1.8] : 1.4, ...(o.dash ? { "line-dasharray": [3, 2] } : {}) } });
        }
      }
      // roads: beige = paved, grey = unpaved/unknown; width by class. Shown with the Places toggle.
      m.addSource("osm_roads", { type: "geojson", data: "/api/layers/osm_roads" });
      m.addLayer({ id: "roads-casing", type: "line", source: "osm_roads", filter: ["==", ["get", "main"], true],
        paint: { "line-color": "#090a08", "line-width": ["interpolate", ["linear"], ["zoom"], 9, 2.5, 14, 6], "line-opacity": 0.8 } });
      m.addLayer({ id: "roads-line", type: "line", source: "osm_roads",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": ["case", ["==", ["get", "paved"], true], "#e6dcc6", ["==", ["get", "main"], true], "#c9bea4", "#8d917f"],
          "line-width": ["interpolate", ["linear"], ["zoom"], 9, ["case", ["==", ["get", "main"], true], 1.4, 0.3], 12, ["case", ["==", ["get", "main"], true], 2.4, 0.9], 15, ["case", ["==", ["get", "main"], true], 4, 2]],
          "line-opacity": ["case", ["==", ["get", "main"], true], 0.95, ["==", ["get", "highway"], "track"], 0.5, 0.8],
          "line-dasharray": ["case", ["==", ["get", "highway"], "track"], ["literal", [2, 1.5]], ["literal", [1, 0]]],
        } });
      // parcels polygons + drawing
      m.addSource("parcels", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "parcels-fill", type: "fill", source: "parcels", paint: { "fill-color": "#b9c79a", "fill-opacity": 0.15 } });
      m.addLayer({ id: "parcels-line", type: "line", source: "parcels", paint: { "line-color": "#d8e27f", "line-width": 1.5 } });
      m.addSource("draw", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "draw-fill", type: "fill", source: "draw", filter: ["==", "$type", "Polygon"], paint: { "fill-color": "#d8e27f", "fill-opacity": 0.12 } });
      m.addLayer({ id: "draw-line", type: "line", source: "draw", filter: ["==", "$type", "LineString"], paint: { "line-color": "#d8e27f", "line-width": 1.5, "line-dasharray": [2, 1.5] } });
      m.addLayer({ id: "draw-pts", type: "circle", source: "draw", filter: ["==", "$type", "Point"], paint: { "circle-radius": 4, "circle-color": "#090a08", "circle-stroke-color": "#d8e27f", "circle-stroke-width": 2 } });
      ready.current = true;
      for (const id of ["roads-casing", "roads-line"]) m.setLayoutProperty(id, "visibility", showPlacesRef.current ? "visible" : "none");
      // OSM settlement labels (villages always when zoomed in, hamlets from zoom 13)
      fetch("/api/layers/osm_places").then((r) => r.json()).then((fc: GeoJSON.FeatureCollection) => {
        const curated = new Set(PLACES.map((pl) => pl.name.split(" · ")[0].toLowerCase()));
        for (const f of fc.features) {
          const pr = f.properties as { name?: string; place?: string } | null;
          if (!pr?.name || f.geometry.type !== "Point") continue;
          if (!["town", "village", "hamlet"].includes(pr.place ?? "")) continue;
          if (curated.has(pr.name.toLowerCase())) continue;
          const d = document.createElement("div");
          d.className = `map-label map-label-place osm-${pr.place} kind-village`;
          d.innerHTML = `<span class="map-label-dot"></span>${pr.name}`;
          placeMarkers.current.push(new maplibregl.Marker({ element: d, anchor: "left", offset: [5, 0] }).setLngLat(f.geometry.coordinates as [number, number]).addTo(m));
        }
      }).catch(() => {});
      // protected-area name labels at polygon centres
      fetch("/api/layers/osm_protected_areas").then((r) => r.json()).then((fc: GeoJSON.FeatureCollection) => {
        for (const f of fc.features) {
          const name = (f.properties as { name?: string } | null)?.name;
          if (!name || !f.geometry) continue;
          const coords = f.geometry.type === "MultiPolygon" ? f.geometry.coordinates.flat(2) : f.geometry.type === "Polygon" ? f.geometry.coordinates.flat(1) : [];
          if (!coords.length) continue;
          const xs = coords.map((c) => c[0]), ys = coords.map((c) => c[1]);
          const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
          const big = (Math.max(...xs) - Math.min(...xs)) * (Math.max(...ys) - Math.min(...ys)) > 0.004;
          const d = document.createElement("div");
          d.className = `map-label map-label-protected ${big ? "" : "map-label-minor"}`;
          d.textContent = name;
          labelMarkers.current.push(new maplibregl.Marker({ element: d, anchor: "center" }).setLngLat([cx, cy]).addTo(m));
        }
      }).catch(() => {});
      applyLayers(m, layers, basemap, hillshade);
      syncParcels(m, parcels);
      syncDraw(m, vertices);
    });
    m.on("click", (e: maplibregl.MapMouseEvent) => {
      let protectedNames: string[] = [];
      try {
        if (m.getLayer("osm_protected_areas-fill")) {
          protectedNames = Array.from(new Set(m.queryRenderedFeatures(e.point, { layers: ["osm_protected_areas-fill"] }).map((f) => String((f.properties as { name?: string }).name ?? "protected area"))));
        }
      } catch { /* layer hidden */ }
      clickRef.current({ lat: e.lngLat.lat, lon: e.lngLat.lng }, { protectedNames });
    });
    // place labels (DOM markers so they use the site's own type)
    for (const pl of PLACES) {
      const d = document.createElement("div");
      d.className = `map-label map-label-place tier-${pl.tier} kind-${pl.kind ?? "village"}`;
      d.innerHTML = `<span class="map-label-dot"></span>${pl.name}`;
      placeMarkers.current.push(new maplibregl.Marker({ element: d, anchor: "left", offset: [6, 0] }).setLngLat([pl.lon, pl.lat]).addTo(m));
    }
    const updateZoomClass = () => { el.current?.classList.toggle("zoomed-in", m.getZoom() >= 11); el.current?.classList.toggle("zoomed-close", m.getZoom() >= 13); el.current?.classList.toggle("zoomed-far", m.getZoom() < 9.5); };
    m.on("zoom", updateZoomClass); updateZoomClass();
    m.on("mousemove", () => { m.getCanvas().style.cursor = drawRef.current ? "crosshair" : ""; });
    map.current = m;
    return () => { m.remove(); map.current = null; ready.current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { if (map.current && ready.current) applyLayers(map.current, layers, basemap, hillshade); }, [layers, basemap, hillshade]);
  useEffect(() => {
    el.current?.classList.toggle("hide-places", !showPlaces);
    const m = map.current;
    if (m && ready.current) for (const id of ["roads-casing", "roads-line"]) if (m.getLayer(id)) m.setLayoutProperty(id, "visibility", showPlaces ? "visible" : "none");
  }, [showPlaces]);
  useEffect(() => { el.current?.classList.toggle("hide-protected-labels", !layers.osm_protected_areas); }, [layers]);
  useEffect(() => { if (map.current && ready.current) syncDraw(map.current, vertices); }, [vertices]);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    if (pinMarker.current) { pinMarker.current.remove(); pinMarker.current = null; }
    if (pin) {
      const d = document.createElement("div"); d.className = "pin";
      pinMarker.current = new maplibregl.Marker({ element: d }).setLngLat([pin.lon, pin.lat]).addTo(m);
    }
  }, [pin]);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    parcelMarkers.current.forEach((mk) => mk.remove());
    parcelMarkers.current = parcels.map((p) => {
      const d = document.createElement("div");
      const lvl = p.risk?.overall.level;
      d.className = `pin pin-saved ${lvl ? `pin-${lvl}` : ""}`;
      d.title = p.name;
      d.style.cursor = "pointer";
      d.addEventListener("click", (ev) => { ev.stopPropagation(); parcelClickRef.current?.(p); });
      return new maplibregl.Marker({ element: d }).setLngLat([p.lon, p.lat]).addTo(m);
    });
    if (ready.current) syncParcels(m, parcels);
  }, [parcels]);

  useEffect(() => {
    if (!map.current || !focus) return;
    map.current.flyTo({ center: [focus.lon, focus.lat], zoom: focus.zoom ?? Math.max(map.current.getZoom(), 13.5), duration: 900 });
  }, [focus]);

  // maplibre-gl.css forces position:relative on the map element, so the absolute fill lives on a wrapper.
  return <div className={`absolute inset-0 ${className}`}><div ref={el} style={{ width: "100%", height: "100%" }} /></div>;
}

function applyLayers(m: maplibregl.Map, layers: Record<string, boolean>, basemap: Basemap, hillshade: boolean) {
  for (const o of OVERLAYS) {
    const vis = layers[o.id] ? "visible" : "none";
    for (const id of [`${o.id}-fill`, `${o.id}-line`]) if (m.getLayer(id)) m.setLayoutProperty(id, "visibility", vis);
  }
  m.setLayoutProperty("dark", "visibility", basemap === "dark" ? "visible" : "none");
  m.setLayoutProperty("satellite", "visibility", basemap === "satellite" ? "visible" : "none");
  for (const k of Object.keys(WAYBACK)) m.setLayoutProperty(k, "visibility", basemap === k ? "visible" : "none");
  m.setLayoutProperty("hillshade", "visibility", hillshade && basemap === "dark" ? "visible" : "none");
  m.setPaintProperty("hillshade", "hillshade-exaggeration", basemap === "dark" ? 0.45 : 0.25);
}

function syncParcels(m: maplibregl.Map, parcels: Parcel[]) {
  const src = m.getSource("parcels") as maplibregl.GeoJSONSource | undefined;
  src?.setData({ type: "FeatureCollection", features: parcels.filter((p) => p.polygon).map((p) => ({ type: "Feature", properties: { id: p.id, name: p.name }, geometry: p.polygon! })) });
}

function syncDraw(m: maplibregl.Map, v: [number, number][]) {
  const src = m.getSource("draw") as maplibregl.GeoJSONSource | undefined;
  if (!src) return;
  const feats: GeoJSON.Feature[] = v.map((c) => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: c } }));
  if (v.length >= 2) feats.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: v } });
  if (v.length >= 3) feats.push({ type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [[...v, v[0]]] } });
  src.setData({ type: "FeatureCollection", features: feats });
}

export function polygonFromVertices(v: [number, number][]): GeoJSON.Polygon | null {
  if (v.length < 3) return null;
  return { type: "Polygon", coordinates: [[...v, v[0]]] };
}
