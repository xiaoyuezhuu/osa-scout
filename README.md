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

## Listings

The Listings page aggregates land for sale from twelve sources (International Surf Properties, Blue Zone,
Costa Ballena Property, the Pura Vida Paradise / Coldwell Banker / Dominical Real Estate shared feed,
Osa Land Office, RE/MAX Jungle, Across Borders, CostaRicaRealEstate.net, Osa Tropical Properties,
Propiedades.cr and Cari Casas). Adapters live in `backend/osa/scrapers/`; research notes in
`docs/research/listings-scraping.md`.

```bash
cd backend && .venv/bin/python -m osa.scrape                 # full crawl, ~1 h, one page per 2 s per site
cd backend && .venv/bin/python -m osa.scrape --only isp,bluezone --limit 20
```

or press **Refresh listings** on the page. Each listing carries a location grade:

- **parcel**: a coordinate published by the listing (the broker's map marker, not a survey);
- **locality**: no coordinate; placed at the settlement named in the listing (OSM place node) and shown
  as a circle. Only village-scale categories are read (seismic, access, CNE named zones, climate);
- **manual**: you set the pin or outline from the map; the listing then gets a full reading;
- **none**: no place could be matched.

Filters: canton, price band, size band, land type (keyword tags from the listing text), land only vs
land + building, tenure as stated (titled / concession), parcel-position-only, source, free text.
Tenure and land type are text classifications of what the listing says, never a title check.
Prices and areas are read from the listing's own content block; sold and soft-404 pages are skipped;
the same lot republished on several sites is folded into one. Listings not seen for 14 days should be
treated as stale (`last_seen`).

Manners: the crawler sends a real user agent, honours robots.txt for `*`, waits two seconds between
pages per host, and stores only title, price, area, place, first image URL and link.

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

## Publishing

See `DEPLOY.md`: two Railway services from this repo (`backend/` with a volume at `/data`, `frontend/`
with a password gate), five environment variables, and the in-process scheduler replaces the launchd
agents. Both Dockerfiles were built and tested together locally.

- `scripts/push_db.py push|pull --site https://… --password …` moves the SQLite database between this
  machine and the server (push after the first deploy; pull for backups).
- `docker compose up --build` rehearses the production build locally on http://localhost:3000.

## Nightly refresh

A launchd agent runs the full crawl every night at 03:30 and writes to `data/logs/scrape.log`:

```bash
# installed at ~/Library/LaunchAgents/com.osascout.scrape.plist
launchctl list | grep osascout                     # is it loaded
launchctl kickstart gui/$(id -u)/com.osascout.scrape   # run it now
launchctl bootout gui/$(id -u)/com.osascout.scrape     # disable
```

The job runs whether or not the app is open. A run skipped because the Mac was asleep or off is
started at the next wake. Only one crawl runs at a time (`data/scrape.lock`), so the Refresh button
and the nightly job never overlap. Each full run retires listings it no longer sees and marks
listings first seen after the previous run as **new**; the Listings page has a "new in the last
7 days" filter and a NEW badge.

## Feed

The Feed page keeps your criteria (budget, size range, areas, land only, titled only, minimum rating)
and recommends the top three listings that clear the minimum rating. A run walks every active listing
that matches, reads the ones not read in the last 30 days (the reading is cached on the listing), rates
them, and stores an edition with the picks and the three nearest misses. Lots picked in an earlier
edition are not picked again unless "allow repeats" is on. Only listings with a parcel position are
rated; village-placed matches are counted so you can locate them by hand.

```bash
cd backend && .venv/bin/python -m osa.feed      # also runs Mondays 04:30 via ~/Library/LaunchAgents/com.osascout.feed.plist
```

The rating is the same one used on the Compare page: land 50 %, value 30 %, listing quality 20 %.
