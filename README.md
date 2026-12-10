# Osa Scout

Personal land-intelligence tool for the Osa Peninsula and Canton of Golfito, Costa Rica.
Click a point on the map and read elevation, slope and landform, flood exposure, landslide
indicators, faults and seismicity, soil, canopy change, protected-area boundaries, the 200 m
maritime zone, rainfall history and the 2050 climate spread, every value traced to its source.
Save parcels, draw their outlines, keep notes, and compare them side by side.

Research behind the data choices, with measured values at known points: `docs/research/feasibility.md`.

## Layout

```
backend/   FastAPI + rasterio/shapely risk engine, SQLite parcel store, data-pack builder
frontend/  Next.js 16 + Tailwind 4 + MapLibre GL, dark editorial UI
data/      the downloaded data pack and osa_scout.db (git-ignored, ~130 MB)
docs/      research notes
```

## First run

Requires Python 3.11+, [uv](https://docs.astral.sh/uv/), Node 20+.

```bash
# 1. backend environment and the one-time data pack (~130 MB from AWS, JRC, NASA, GEM, Geofabrik, CNE)
cd backend
uv sync
uv run python -m osa.data_pack

# 2. frontend
cd ../frontend
npm install        # also copies the MapLibre worker into public/maplibre
```

## Every day

Two processes, two terminals:

```bash
cd backend  && .venv/bin/uvicorn osa.api:app --port 8000 --reload
cd frontend && npm run dev
```

Open http://localhost:3000. The frontend proxies `/api/*` to the backend (set `OSA_API_URL` to change it).

No API keys are needed. Basemap and relief tiles come from Esri and AWS Terrain Tiles; everything
scored comes from the local data pack plus keyless live calls to SoilGrids, USGS, Open-Meteo and Nominatim.

## Refreshing data

```bash
cd backend && uv run python -m osa.data_pack --refresh   # re-pulls CNE layers and the OSM extract
```

Saved parcels can be re-assessed from their page after a refresh.

## Scoring rules (summary)

Thresholds follow the owner's criteria. Green / amber / red per category, "no data" when a
layer has no value at the point. Overall is red if any category is red, amber if any is amber,
and the 0–100 score is a weighted mean (flood and landslide weigh 3, slope, seismic, protected,
coast and access 2, elevation and soil 1). Forest cover is shown as a metric but carries no weight. See `backend/osa/risk.py`.

| Category | Green | Amber | Red |
|---|---|---|---|
| Elevation | 150–450 m | 15–150 m or 450 m+ | under 15 m |
| Slope & landform | 3–15 %, convex | 15–30 % or flat | over 30 % or bowl |
| Flood | no channel within 300 m, no CNE/GloFAS mapping | channel 100–300 m, CNE zone within 250 m, GloFAS class 1 | inside CNE flood mapping, channel under 100 m, under 3 m above channel, GloFAS class 2+ |
| Landslide | gentle, no CNE mapping | slope 15–30 %, LHASA 3, crown within 1 km, 10 %+ canopy loss | slope over 30 %, inside CNE landslide, crown within 300 m, LHASA 4+ on a slope |
| Seismic & faults | no fault within 10 km | GEM fault within 10 km, CNE Quaternary fault within 3 km, 2+ liquefaction indicators | GEM fault within 2 km, CNE Quaternary fault within 1 km |
| Soil | under 30 % clay | 30–40 % clay or 60 %+ sand | 40 %+ clay |
| Forest cover (informational, no weight) | under 2 % loss within 500 m | 2–10 % | over 10 % |
| Protected areas | more than 500 m away | within 500 m | inside |
| Coast & maritime zone | over 1 km, or over 10 m up | within 1 km and under 10 m | within 200 m (ZMT) |
| Access | drivable road within 300 m and a main road within 2 km | drivable road within 1 km | no drivable road within 1 km |
