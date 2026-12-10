# Osa Scout — Data-source feasibility research

Date: 2026-12-10. Tested from New York. Every number below was returned by a live call
to the named service during this session, unless explicitly marked "literature" or
"not verified". Test scripts and downloaded files live in the job scratch dir
(`~/.claude/jobs/977a4432/tmp`), not in this repo.

## 1. Goal and verdict

Goal: click a point on a map and get flood, landslide, elevation/slope, seismic, soil,
forest-cover, protected-area and climate-outlook facts for that point, from real sources.

Verdict: feasible with **zero paid API keys** for the core scorecard. The single most
valuable discovery is that CNE (Comisión Nacional de Emergencias) publishes its official
hazard polygons as public ArcGIS feature services, queryable by point. Two sources named
in the original brief are dead ends from this network (SNIT geoportal, Overpass main
server); both have working substitutes.

## 2. Test points used

Coordinates are approximate town/area centroids (Nominatim could not geocode Dos Brazos;
that point sits on a hillside above the village, not on the floodplain).

| Point | Lat | Lon |
|---|---|---|
| Puerto Jiménez town | 8.5333 | -83.3000 |
| Dos Brazos de Río Tigre (hillside) | 8.5219 | -83.4284 |
| La Palma | 8.6448 | -83.4610 |
| Golfito town | 8.6383 | -83.1683 |
| Cabo Matapalo area | 8.4000 | -83.3300 |
| Drake Bay | 8.6900 | -83.6700 |
| Sierpe town | 8.8578 | -83.4742 |
| Palmar Norte | 8.9594 | -83.4672 |

## 3. Layer-by-layer results

### 3.1 Elevation and slope — Copernicus GLO-30 DEM on AWS Open Data (no key)

- URL: `https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N08_00_W084_00_DEM/Copernicus_DSM_COG_10_N08_00_W084_00_DEM.tif`
- One 1°×1° Cloud-Optimized GeoTIFF (3600×3600 px, 30 m) covers the entire Osa Peninsula and Golfito. Range reads work, so no full download is needed. Slope/aspect/curvature are computed locally from the same tile.
- Measured (elevation, Horn slope on 3×3 window):

| Point | Elev (m) | Slope |
|---|---|---|
| Puerto Jiménez | 5.2 | 0.9° (1.5%) |
| Dos Brazos hillside | 260.7 | 23.1° (42.6%) |
| La Palma | 16.0 | 1.2° (2.0%) |
| Golfito | 6.9 | 1.6° (2.8%) |
| Cabo Matapalo area | 35.7 | 7.9° (14.0%) |
| Drake Bay | 5.5 | 9.1° (16.0%) |

- Alternatives tested: Open-Meteo elevation API (no key, 90 m Copernicus GLO-90) works and is fine as a fallback. OpenTopography requires a free API key and is capped at **50 calls/day for non-academic keys**, so it is not suitable for interactive use. Google Elevation API needs a billing-enabled key; not needed.

### 3.2 Official hazard zones — CNE ArcGIS Online feature services (no key)

CNE org id `XvhbIGOePiqXJBao`, host `https://services8.arcgis.com/XvhbIGOePiqXJBao/arcgis/rest/services/`. All layers below are `access: public` and answer point-intersect and distance queries. Counts are national totals and features intersecting the Osa/Golfito bbox (-83.80,8.20,-82.95,8.95).

| Layer (service/layer) | Geometry | Total | In bbox | Fields |
|---|---|---|---|---|
| Áreas_con_potencial_de_inundación/0 | polygon | 960 | 145 | Caracteris, Área_Km2 |
| Áreas_costeras_inundables/0 | polygon | 179 | 22 | Caract, Área_Km2 |
| Amenaza_Sismo_Inundación_WFL1/0 (flood Tr25) | polygon | 403 | 113 | gridcode |
| Amenaza_Sismo_Inundación_WFL1/1 (flood Tr50) | polygon | 488 | 245 | gridcode |
| Amenaza_Sismo_Inundación_WFL1/2 (flood Tr100) | polygon | 316 | 19 | gridcode |
| Amenaza_Sismo_Inundación_WFL1/3 (seismic Tr50) | polygon | 9 | 3 | gridcode |
| Amenaza_Sismo_Inundación_WFL1/4 (seismic Tr250) | polygon | 9 | 2 | gridcode |
| Deslizamientos_/0 | polygon | 1059 | 95 | Name, Área_Km2 |
| Coronas_de_deslizamiento/0 | polyline | 1087 | 7 | Caracteris, Dirección |
| Fallas/0 | polyline | 684 | 76 | Tipo_falla |

Point results:

| Point | Flood-potential area | Flood Tr25/50/100 gridcode | Seismic Tr50/Tr250 | Landslide polygon | Nearest CNE fault |
|---|---|---|---|---|---|
| Puerto Jiménez | no | – / – / – | 4 / 4 | no | paleotectonic, <5 km |
| Dos Brazos hillside | no | – / – / – | 4 / 4 | no | Quaternary fault <5 km |
| La Palma | no | – / – / – | 4 / 4 | no | paleotectonic, <1 km |
| Golfito | no | – / – / – | 4 / 4 | no; 3 landslide crowns within 1 km | Quaternary fault <1 km |
| Cabo Matapalo | no | – / – / – | 4 / 4 | no | paleotectonic, <1 km |
| Drake Bay | no | – / – / – | 4 / 4 | no | paleotectonic, <5 km |
| Sierpe | yes (15.6 km² polygon) | 2 / 4 / 2 | 4 / 4 | no | paleotectonic, <5 km |
| Palmar Norte | yes (69.0 km² polygon) | 2 / 3 / – | 4 / 4 | no | – |

Caveats to resolve before trusting these in a score:
- `gridcode` classes for the Tr25/50/100 and seismic layers are not documented in the service metadata. The legend must be read from CNE's "Amenaza Inundación GRAF" web maps (item ids `64d5d32d8145476bb7f7b92808917953`, `6fb03250c2b94e70a3f36f15e3bf4736`, `6b602809b38a4f8cbb89f6955be1acc7`) and "Amenaza Sismos" maps (`1ded77b4bc4147ef9e7dde1d911a737b`, `e1abc95774af4c0d9d4cf2436dedc84a`).
- The Tr100 layer has fewer polygons (316) than Tr50 (488), which is physically odd for return-period maps and suggests different modelling runs or thresholds. Verify visually.
- The whole peninsula sits in seismic gridcode 4 for both return periods, so that layer gives no within-region discrimination; the Fallas layer and GEM faults (3.5) do.
- Puerto Jiménez and La Palma, both named flood-risk towns in the CNE canton documents, do **not** intersect any flood polygon at the town-centroid coordinates. Either the polygons hug the river channels or the CNE narrative lists are broader than the mapped polygons. Both are plausible; check on the CNE "Mapa interactivo de amenazas" (`https://cnecr.maps.arcgis.com/apps/webappviewer/index.html?id=dc10ab2dd8144689b9447865514ac775`).
- Dead ends: `www.snitcr.go.cr` and `geos.snitcr.go.cr` returned "empty reply from server" on every attempt (IPv4, HTTP/1.1, TLS 1.2); `www.cne.go.cr` returned 403; `geoportal-saracc.cne.go.cr` did not respond. Likely geo-blocking of non-Costa Rican IPs. The ArcGIS services above are hosted by Esri and are the workaround.

### 3.3 Global river-flood model — JRC GloFAS v2.1.2 flood hazard maps (no key, CC-BY 4.0)

- COG mirror on Source Cooperative, tile `ID48_N10_W90` covers 0–10°N, 90–80°W at 90 m. Range reads work.
  - `https://data.source.coop/nlebovits/jrc-glofas/hazard-rp100/ID48_N10_W90/ID48_N10_W90_RP100_depth_reclass.tif` (classes 1–4, nodata 255)
  - `https://data.source.coop/nlebovits/jrc-glofas/depth-rp100/ID48_N10_W90/ID48_N10_W90_RP100_depth.tif` (metres, nodata -9999)
  - same pattern for rp10, rp20, rp50, rp75, rp200, rp500. Original files: `https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CEMS-GLOFAS/flood_hazard/`.
- Measured 100-year flood depth / hazard class, and 10-year class:

| Point | RP100 depth (m) | RP100 class | RP10 class |
|---|---|---|---|
| Golfito | 2.63 | 2 | 1 |
| Sierpe | 6.39 | 3 | 3 |
| Palmar Norte | 2.54 | 2 | 2 |
| all other test points | nodata (not flooded in model) | – | – |

- Limitation: GloFAS only models rivers with upstream area above roughly 5,000 km², so small Osa rivers (Río Tigre, Río Piro, Quebradas) are invisible to it. It is a good signal for the Térraba/Sierpe and Coto Colorado floodplains and a non-signal elsewhere. Pair it with 3.4 and CNE polygons.

### 3.4 River proximity — OpenStreetMap waterways from the Geofabrik Costa Rica extract (no key)

- Overpass: `overpass-api.de` returns "Your queries are permanently banned" for this network; `lz4.overpass-api.de` returned 0 features; kumi.systems and private.coffee mirrors returned non-JSON. Do not depend on Overpass.
- Working path: download `https://download.geofabrik.de/central-america/costa-rica/costa-rica-latest.osm.pbf` (39.2 MB, refreshed daily), extract with pyosmium. In the Osa/Golfito bbox: **722 waterway ways** (307 river, 316 stream, 67 ditch, 25 drain, 7 canal), with named features such as Río Tigre, Río Piro, Quebrada Cacao.
- Nearest-waterway distance (planar, CRTM05 / EPSG:5367):

| Point | Nearest waterway | Distance |
|---|---|---|
| Puerto Jiménez | Quebrada Cacao (drain) | 264 m |
| Dos Brazos hillside | Río Tigre | 1,116 m |
| La Palma | Quebrada Cerritos | 208 m |
| Golfito | Quebrada Banco | 112 m |
| Cabo Matapalo area | Río Piro | 770 m |
| Drake Bay | unnamed stream | 35 m |

- Caveat: OSM stream coverage in rural Osa is incomplete; absence of a mapped stream is not evidence of no stream. The IGN 1:5,000 hydrography on SNIT would be better but is unreachable (3.2). A DEM-derived drainage network (flow accumulation from the 30 m DEM) is a defensible supplement and needs no external data.

### 3.5 Active faults and seismicity

- GEM Global Active Faults DB (GitHub, CC-BY-SA 4.0, 10.6 MB GeoJSON, 13,696 traces): `https://raw.githubusercontent.com/GEMScienceTools/gem-global-active-faults/master/geojson/gem_active_faults_harmonized.geojson`. Six traces in the wider Osa box: Longitudinal Fault (reverse), Middle America Trench megathrust, Falla Canoas (dextral), Zona Falla Media (dextral), Falla Longitudinal-Boca Chica, Candelaria Fault.

| Point | Nearest GEM fault | km |
|---|---|---|
| Puerto Jiménez | Longitudinal Fault | 26.2 |
| Dos Brazos | Middle America Trench | 28.0 |
| La Palma | Longitudinal Fault | 27.3 |
| Golfito | Longitudinal Fault | 8.0 |
| Cabo Matapalo | Middle America Trench | 14.8 |
| Drake Bay | Middle America Trench | 34.4 |

- CNE `Fallas` layer (684 lines, 76 in bbox, typed `Falla del cuaternario` vs `Falla paleotectónica`) is denser than GEM and is the one to use for "near a mapped fault" flags; GEM is the one to use for "near a known active fault".
- USGS ComCat (no key): 70 events M≥5 within 100 km of Puerto Jiménez since 2000. Largest within 100 km since 1900: M7.47 (1941-12-05, 8.33 -83.69), M7.29 (1904), M7.1 (1983-04-03, 8.72 -83.12, the Golfito earthquake), then eight M6.4–6.6 events (1934, 1937, 1945, 1962, 1979, 2002, 2003, 2014). Endpoint: `https://earthquake.usgs.gov/fdsnws/event/1/query`.
- Liquefaction/amplification: no public raster found. The CNE canton documents' named sandy/alluvial localities remain the source; the SoilGrids sand fraction (3.7) plus elevation <10 m and distance to coast/river is a reasonable proxy.

### 3.6 Landslide susceptibility — NASA LHASA global susceptibility map (no key)

- `https://gpm.nasa.gov/sites/default/files/downloads/global-landslide-susceptibility-map-2-27-23.tif` (33.5 MB, ~1 km, int8 classes, nodata 127). Download once.
- Values: Puerto Jiménez 2, La Palma 1, Cabo Matapalo 3, Drake Bay 3, Golfito 4, Dos Brazos hillside 5 (highest class). Coarse (1 km) but consistent with the CNE narrative (Golfito and Dos Brazos are named landslide zones).
- Primary within-parcel signal should be local slope from the 30 m DEM plus CNE `Deslizamientos_` polygons and `Coronas_de_deslizamiento` lines (3.2).

### 3.7 Soil — ISRIC SoilGrids v2.0 REST (no key, 250 m)

- `https://rest.isric.org/soilgrids/v2.0/properties/query?lon=-83.42&lat=8.52&property=clay&property=sand&property=silt&property=bdod&depth=0-5cm&depth=5-15cm&depth=15-30cm&value=mean&value=uncertainty`
- Depth labels must be exactly `0-5cm`, `5-15cm`, `15-30cm`, etc.; `0-30cm` silently returns an empty layer list.
- Dos Brazos area (0–5 / 5–15 / 15–30 cm): clay 35.8 / 34.9 / 39.3 %, sand 36.2 / 36.9 / 34.1 %, silt 28.1 / 28.2 / 26.6 %, bulk density 0.97 / 0.99 / 1.02 kg/dm³. WRB classification endpoint: Cambisols 25 %, Ferralsols 20 %, Acrisols 18 %.
- 250 m resolution means it describes the hillside, not the lot. Use it for a clay/sand flag, not as a geotechnical statement.

### 3.8 Forest cover change — Hansen Global Forest Change 2024 v1.12 (no key)

- Tile `10N_090W` direct from Google Cloud Storage: `https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/Hansen_GFC-2024-v1.12_lossyear_10N_090W.tif` (20.3 MB; `treecover2000` tile is 67.1 MB). 30 m, covers 0–10°N, 90–80°W.
- Forest-loss pixels 2001–2024 within ~500 m radius: Puerto Jiménez 0.4 %, Golfito 0.1 %, Drake Bay 1.3 %, La Palma 1.6 %, Dos Brazos 2.6 %, Cabo Matapalo 4.2 % (31 of 38 lost pixels in 2007).
- Global Forest Watch Data API confirmed to require an `x-api-key` (HTTP 403 without one; free key via `POST /auth/apikey` after account creation). Not needed given the direct tiles.

### 3.9 Protected areas — OSM extract (no key); Protected Planet needs a token

- From the same Geofabrik extract, 15 protected-area polygons in the bbox, including Parque Nacional Corcovado, Parque Nacional Piedras Blancas, Reserva Forestal Golfo Dulce, Humedal Térraba Sierpe, and the Golfito, Osa, Carate, Pejeperro, Preciosa Platanares, Punta Río Claro, Saimiri and Quillotro wildlife refuges.
- Protected Planet (WDPA) API returned 401 without a token; tokens are free on request. SINAC's own layer is on SNIT (unreachable). OSM is sufficient for a buffer-distance flag; for a legal boundary, SINAC/SNIT remains the authority.

### 3.10 Historical rainfall — Open-Meteo archive (ERA5-Land, no key)

- Puerto Jiménez annual totals 2015–2024 (mm): 3717, 4760, 4913, 4566, 4257, 5704, 5652, 5361, 4469, 5542. Mean **4,894 mm/yr**; max single day 286 mm.
- ERA5-Land is a 9 km reanalysis; good for climatology, not for a specific quebrada.

### 3.11 Base map, geocoding, imagery

- Nominatim geocoding works without a key (1 req/s, needs a User-Agent).
- MapLibre GL JS + OSM or OpenTopoMap raster tiles needs no key for personal use; Mapbox/MapTiler styles need a free key. Esri World Imagery tiles are usable with attribution.

### 3.12 Items not resolved

- SNIT (IGN 1:5k hydrography, SINAC official boundaries, catastro parcels, ZMT 200 m maritime zone): unreachable from this network. Retry from a Costa Rican IP or VPN; services are at `geos.snitcr.go.cr/be/IGN_5/wms` and `.../wfs`.
- Registro Nacional titled vs. concession status: no open API; manual lookup on `rnpdigital.com`. The 200 m maritime zone can be approximated locally by buffering the OSM coastline.
- Tsunami: SINAMOT/UNA modelled inundation for Golfito (max inundation distance 0.97 km), Puerto Jiménez (0.25 km) and Drake (2.3 km) under a Tonga–Kermadec scenario (MDPI Geosciences 15(10):396). No downloadable polygons found yet; evacuation maps for 54 Pacific communities exist via UNA/CNE.
- ThinkHazard (GFDRR) blocked direct fetch (HTML 19 bytes). Search-engine snippet for Puntarenas province: river flood Low, landslide High, cyclone Low, tsunami High, coastal flood High, earthquake High — **not verified** by direct read.
- CNE flood/seismic `gridcode` legends (see 3.2).

## 4. Future climate risk (added request)

### 4.1 Rainfall change, point-level — Open-Meteo Climate API (no key, CMIP6 HighResMIP downscaled)

`https://climate-api.open-meteo.com/v1/climate?latitude=8.53&longitude=-83.30&start_date=1991-01-01&end_date=2050-12-31&models=...&daily=precipitation_sum`

Annual precipitation at Puerto Jiménez, 1991–2000 mean vs 2041–2050 mean (mm/yr):

| Model | 1991–2000 | 2041–2050 | Change |
|---|---|---|---|
| MRI_AGCM3_2_S | 4,694 | 4,915 | +4.7 % |
| EC_Earth3P_HR | 4,761 | 4,448 | −6.6 % |
| NICAM16_8S | 4,638 | 5,019 | +8.2 % |
| CMCC_CM2_VHR4 | 4,884 | 5,446 | +11.5 % |
| FGOALS_f3_H | 4,584 | 5,164 | +12.6 % |
| HiRAM_SIT_HR | 4,955 | 4,826 | −2.6 % |

The six models disagree on sign; four say wetter, two drier. This is the honest state of the science for the South Pacific slope and the tool should show the spread, not one number. Only runs to 2050 and one scenario (SSP5-8.5-like HighResMIP).

### 4.2 Country-level indicators — World Bank Climate Change Knowledge Portal API (no key)

`https://cckpapi.worldbank.org/cckp/v1/<collection>_<type>_<variable>_<product>_<aggregation>_<period>_<percentile>_<scenario>_<model>_<calc>_<statistic>/CRI?_format=json`

Costa Rica, CMIP6 0.25°, ensemble median, 2040–2059 anomaly vs 1995–2014 baseline (units per CCKP metadata, not echoed by the API — confirm in `https://climateknowledgeportal.worldbank.org/media/document/metatag.pdf`):

| Indicator | Baseline 1995–2014 | SSP2-4.5 anomaly | SSP5-8.5 anomaly |
|---|---|---|---|
| Annual precipitation (pr) | 3,347 mm | +67.8 mm (≈ +2.0 %) | −93.5 mm (≈ −2.8 %) |
| Max 1-day precipitation (rx1day) | 62.6 mm | +3.2 mm (≈ +5 %) | – |
| Days ≥ 50 mm (r50mm) | – | +0.63 days/yr | – |
| Mean temperature (tas) | – | +1.21 °C | – |

Sub-national codes (`CRI.6` for Puntarenas) returned empty; the API appears national-only for Costa Rica. The portal web UI does show province-level charts.

### 4.3 Literature on the South Pacific slope (not from API calls)

- National studies (NEX-GDDP, CORDEX-ANN downscaling by UCR; Atmosphere 11(12):1323) give end-of-century annual precipitation decreases of about 5.5 % (SSP/RCP mid) to 7.9 % (high) nationally, with temperature +1.7 °C to +3.3 °C, but the CORDEX downscaling shows **increases** specifically around Golfito, Coto and Burica and on the Caribbean, with decreases concentrated in the North Pacific and Central Valley. The IMN (Instituto Meteorológico Nacional) scenario reports at `cglobal.imn.ac.cr` are the official national source.
- The consistent message: totals roughly flat-to-slightly-wetter for Osa with more intense single-day events, which matters more for flash floods and landslides than the annual total.

### 4.4 Storm frequency — NOAA IBTrACS v04r01 (no key), plus CNE cyclone bands

- Files: `https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.EP.list.v04r01.csv` (47 MB) and `...ibtracs.NA.list.v04r01.csv` (58 MB).
- Named systems since 1970 whose track passed within 300 km of Osa (8.55, −83.35): Bret 1993 (284 km), Gert 1993 (295 km), Otto 2016 (272 km), Hilary 2017 (293 km, disturbance), Terry 2021 (173 km, disturbance), Bonnie 2022 (263 km, 50 kt at closest point). Within 200 km: 1. Within 500 km: 13 East Pacific, 20 North Atlantic.
- Direct hits are historically rare; damage comes from indirect rainfall (Nate 2017 was Costa Rica's costliest disaster from rain alone; hurricane Melissa's indirect effects produced 195 flood incidents in one day in late 2025, mostly in Golfito, Puerto Jiménez and Osa; CNE counted 670 flood incidents nationally in 2025 vs 414 in the same period of 2024 — figures from CNE via news reports, not an API).
- CNE publishes `CR_franjas de influencia ciclónica` (cyclone influence bands) as a public feature service: `https://services8.arcgis.com/XvhbIGOePiqXJBao/arcgis/rest/services/CR_Ciclonesinfluencia_CR_franjasCiclonInfluencia_1/FeatureServer`. Not yet queried.
- No public source gives a numeric "future storm frequency" for this coast; IPCC AR6 states fewer-but-stronger tropical cyclones globally with low regional confidence for the East Pacific. Present that qualitatively.

### 4.5 Sea-level rise

- IPCC AR6 global mean rise relative to 1995–2014 (likely ranges): by 2050 about 0.17–0.26 m (SSP2-4.5) and 0.20–0.29 m (SSP5-8.5); by 2100 0.44–0.76 m (SSP2-4.5) and 0.63–1.01 m (SSP5-8.5).
- Location-specific: NASA/IPCC AR6 Sea Level Projection Tool (`https://sealevel.nasa.gov/ipcc-ar6-sea-level-projection-tool`) gives regional projections for any ocean grid point and tide gauge, downloadable per location; full dataset on Zenodo `10.5281/zenodo.5914710` (regional NetCDF, all SSPs, quantiles). No JSON API was found; use the tool manually for the Golfo Dulce grid point and record the numbers in the app.
- Costa Rica specifics: no modern long tide-gauge record exists on the South Pacific coast (Quepos RLR 1957–1970 only; GLOSS station 167). The Osa Peninsula is tectonically **uplifting** because of Cocos Ridge subduction (literature: multi-mm/yr Quaternary rates, highest on the SW coast and decreasing NE), which partly offsets eustatic rise, and a UNA/UCR altimetry study reported a slightly negative Pacific-coast trend for 1992–2010. Treat relative sea-level rise for Osa as "global number minus uncertain local uplift", and remember the 1941 M7.5 and 1983 M7.1 events show coseismic vertical change is possible in either direction.
- Climate Central Coastal Risk Screening Tool (`https://coastal.climatecentral.org`) is the quickest visual check for which lowland lots go under at given water levels; its API/GIS layers are commercial.

## 5. Keys and accounts needed

| Service | Key? | Notes |
|---|---|---|
| Copernicus DEM (AWS), GloFAS (Source Coop), Hansen (GCS), LHASA (NASA), GEM faults (GitHub), Geofabrik OSM, USGS, SoilGrids, Open-Meteo (elevation/archive/climate), CCKP, CNE ArcGIS, Nominatim, IBTrACS | **No** | Enough for the full scorecard |
| MapLibre + OSM/OpenTopoMap tiles | No | Mapbox or MapTiler token optional for nicer styles |
| Anthropic API | Yes (pay per use) | Only for the document-intelligence feature |
| OpenTopography | Free key, 50/day | Skip |
| Global Forest Watch Data API | Free key | Skip; use direct Hansen tiles |
| Protected Planet / WDPA | Free token on request | Optional cross-check of OSM boundaries |
| Google Earth Engine | Google account | Not needed; every GEE layer used here has a direct file |

## 6. Recommended data architecture for the build

1. **One-time "data pack" download** (~190 MB): DEM tile, Hansen lossyear tile, LHASA tif, GEM faults GeoJSON, OSM waterways + protected areas GeoJSON (from the pbf), GloFAS ID48 tiles for RP10/RP100, and a GeoJSON export of each CNE layer (query with `f=geojson`, paginate with `resultOffset`). Keep it local; refresh CNE and OSM monthly.
2. **Live per-click calls**: SoilGrids, Open-Meteo archive and climate, USGS count, CNE point-intersect (or local copy), CCKP national indicators (cache once).
3. **Derived locally from the DEM**: slope, aspect, plan/profile curvature (ridge vs bowl), height above nearest drainage, DEM-derived stream network to backfill OSM gaps, distance to OSM coastline for the 200 m maritime zone.
4. Score only on things with a measured basis; show "no data" rather than a guessed colour where a layer is nodata (e.g. GloFAS off-network).
