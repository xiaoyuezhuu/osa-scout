"""Build the local data pack: one-time downloads of every keyless layer Osa Scout scores on.

Run:  uv run python -m osa.data_pack
Re-running skips files that already exist; pass --refresh to re-download CNE and OSM layers.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
from pathlib import Path

import httpx

from . import net

from . import config as C

DATA = C.DATA_DIR
DATA.mkdir(exist_ok=True)
MANIFEST = DATA / "manifest.json"


def _log(msg: str) -> None:
    print(f"[data-pack] {msg}", flush=True)


def _download(url: str, dest: Path, label: str, timeout: float = 600, attempts: int = 4) -> None:
    """Download to dest with resume (HTTP Range) and retries, so a flaky route or a dropped
    connection on a 40 MB file does not sink the whole build."""
    if dest.exists() and dest.stat().st_size > 0:
        _log(f"{label}: present ({dest.stat().st_size/1e6:.1f} MB)")
        return
    _log(f"{label}: downloading {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        have = tmp.stat().st_size if tmp.exists() else 0
        headers = {"User-Agent": C.USER_AGENT}
        if have:
            headers["Range"] = f"bytes={have}-"
        try:
            with net.client(follow_redirects=True, timeout=timeout, headers=headers) as c, c.stream("GET", url) as r:
                if have and r.status_code == 200:      # server ignored the range: start over
                    have = 0
                elif have and r.status_code == 416:    # already complete
                    break
                else:
                    r.raise_for_status()
                with open(tmp, "ab" if have else "wb") as f:
                    for chunk in r.iter_bytes(1 << 20):
                        f.write(chunk)
            break
        except Exception as e:  # noqa: BLE001
            last = e
            _log(f"{label}: attempt {attempt}/{attempts} failed: {type(e).__name__}: {e}")
            time.sleep(min(30, 5 * attempt))
    else:
        raise RuntimeError(f"{label}: giving up after {attempts} attempts: {type(last).__name__}: {last}")
    tmp.rename(dest)
    _log(f"{label}: done ({dest.stat().st_size/1e6:.1f} MB)")


# ---------------------------------------------------------------- rasters
def fetch_rasters() -> None:
    _download(C.DEM_URL, DATA / "dem_cop30_N08_W084.tif", "Copernicus DEM 30m")
    _download(C.HANSEN_LOSSYEAR_URL, DATA / "hansen_lossyear_10N_090W.tif", "Hansen forest loss")
    _download(C.LHASA_URL, DATA / "lhasa_susceptibility.tif", "NASA LHASA susceptibility")
    for key, url in C.GLOFAS_FILES.items():
        _download(url, DATA / f"{key}.tif", f"JRC GloFAS {key}")


# ---------------------------------------------------------------- GEM faults
def fetch_gem_faults() -> None:
    dest = DATA / "gem_faults_region.geojson"
    if dest.exists():
        _log("GEM faults: present")
        return
    raw = DATA / "gem_faults_global.geojson"
    _download(C.GEM_FAULTS_URL, raw, "GEM active faults (global)")
    d = json.loads(raw.read_text())
    W, S, E, N = C.BBOX["west"] - 1.0, C.BBOX["south"] - 1.0, C.BBOX["east"] + 1.0, C.BBOX["north"] + 1.0

    def coords(g):
        return g["coordinates"] if g["type"] == "LineString" else [c for l in g["coordinates"] for c in l]

    feats = [f for f in d["features"] if any(W <= c[0] <= E and S <= c[1] <= N for c in coords(f["geometry"]))]
    dest.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    _log(f"GEM faults: {len(feats)} traces within 1° of the region")


# ---------------------------------------------------------------- OSM (waterways, protected areas, coastline)
def fetch_osm(refresh: bool = False) -> None:
    ww = DATA / "osm_waterways.geojson"
    pa = DATA / "osm_protected_areas.geojson"
    cl = DATA / "osm_coastline.geojson"
    rd = DATA / "osm_roads.geojson"
    pl = DATA / "osm_places.geojson"
    if all(p.exists() for p in (ww, pa, cl, rd, pl)) and not refresh:
        _log("OSM layers: present")
        return
    pbf = DATA / "costa-rica-latest.osm.pbf"
    if refresh and pbf.exists():
        pbf.unlink()
    _download(C.GEOFABRIK_PBF_URL, pbf, "Geofabrik Costa Rica OSM extract")

    import osmium

    W, S, E, N = C.BBOX["west"] - 0.2, C.BBOX["south"] - 0.2, C.BBOX["east"] + 0.2, C.BBOX["north"] + 0.2

    def inbox(pts):
        return any(W <= x <= E and S <= y <= N for x, y in pts)

    ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "service",
             "living_street", "track", "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}
    PAVED = {"asphalt", "paved", "concrete", "concrete:plates", "concrete:lanes", "chipseal", "paving_stones"}
    PLACES = {"city", "town", "village", "hamlet", "isolated_dwelling", "locality", "neighbourhood", "suburb"}

    class H(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.ways, self.pa, self.coast, self.roads, self.places = [], [], [], [], []

        def node(self, n):
            t = n.tags
            if t.get("place") in PLACES and t.get("name") and n.location.valid():
                x, y = n.location.lon, n.location.lat
                if W <= x <= E and S <= y <= N:
                    self.places.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": (x, y)},
                                        "properties": {"name": t["name"], "place": t["place"], "population": t.get("population")}})

        def way(self, w):
            t = w.tags
            if t.get("highway") in ROADS:
                try:
                    pts = [(n.lon, n.lat) for n in w.nodes]
                except osmium.InvalidLocationError:
                    return
                if len(pts) > 1 and inbox(pts):
                    surf = t.get("surface")
                    hw = t["highway"].replace("_link", "")
                    self.roads.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": pts},
                                       "properties": {"highway": hw, "name": t.get("name"), "ref": t.get("ref"), "surface": surf,
                                                      "paved": True if surf in PAVED else (False if surf else None),
                                                      "main": hw in ("motorway", "trunk", "primary", "secondary", "tertiary"),
                                                      "drivable": hw != "track" or t.get("tracktype") in ("grade1", "grade2")}})
                return
            if "waterway" in t and t["waterway"] in ("river", "stream", "canal", "drain", "ditch"):
                try:
                    pts = [(n.lon, n.lat) for n in w.nodes]
                except osmium.InvalidLocationError:
                    return
                if len(pts) > 1 and inbox(pts):
                    self.ways.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": pts},
                                      "properties": {"waterway": t["waterway"], "name": t.get("name")}})
            elif t.get("natural") == "coastline":
                try:
                    pts = [(n.lon, n.lat) for n in w.nodes]
                except osmium.InvalidLocationError:
                    return
                if len(pts) > 1 and inbox(pts):
                    self.coast.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": pts},
                                       "properties": {}})

        def area(self, a):
            t = a.tags
            if t.get("boundary") in ("protected_area", "national_park") or t.get("leisure") == "nature_reserve":
                try:
                    rings = []
                    for o in a.outer_rings():
                        pts = [(n.lon, n.lat) for n in o]
                        if inbox(pts):
                            rings.append(pts)
                    if rings:
                        self.pa.append({"type": "Feature",
                                        "geometry": {"type": "MultiPolygon", "coordinates": [[r] for r in rings]},
                                        "properties": {"name": t.get("name"), "protect_class": t.get("protect_class"),
                                                       "boundary": t.get("boundary"), "operator": t.get("operator")}})
                except Exception:
                    pass

    h = H()
    _log("OSM: parsing extract (1-2 min)")
    h.apply_file(str(pbf), locations=True, idx="flex_mem")
    ww.write_text(json.dumps({"type": "FeatureCollection", "features": h.ways}))
    pa.write_text(json.dumps({"type": "FeatureCollection", "features": h.pa}))
    cl.write_text(json.dumps({"type": "FeatureCollection", "features": h.coast}))
    rd.write_text(json.dumps({"type": "FeatureCollection", "features": h.roads}))
    pl.write_text(json.dumps({"type": "FeatureCollection", "features": h.places}))
    _log(f"OSM: {len(h.ways)} waterways, {len(h.pa)} protected areas, {len(h.coast)} coastline ways, "
         f"{len(h.roads)} road segments, {len(h.places)} place nodes")


# ---------------------------------------------------------------- CNE ArcGIS layers
def _cne_layer_url(service: str, layer: int) -> str:
    return f"{C.CNE_BASE}/{urllib.parse.quote(service, safe='')}/FeatureServer/{layer}"


def fetch_cne(refresh: bool = False) -> None:
    bbox = json.dumps({"xmin": C.BBOX["west"] - 0.3, "ymin": C.BBOX["south"] - 0.3,
                       "xmax": C.BBOX["east"] + 0.3, "ymax": C.BBOX["north"] + 0.3,
                       "spatialReference": {"wkid": 4326}})
    with net.client(timeout=180, headers={"User-Agent": C.USER_AGENT}) as client:
        for key, (service, layer, label) in C.CNE_LAYERS.items():
            dest = DATA / f"{key}.geojson"
            if dest.exists() and not refresh:
                _log(f"{label}: present")
                continue
            url = _cne_layer_url(service, layer)
            try:
                meta = client.get(url, params={"f": "json"}).json()
            except Exception as e:  # noqa: BLE001
                _log(f"{label}: metadata failed ({e}); skipping")
                continue
            page = int(meta.get("maxRecordCount") or 1000)
            feats, offset = [], 0
            while True:
                r = client.get(url + "/query", params={
                    "f": "geojson", "where": "1=1", "outFields": "*", "returnGeometry": "true",
                    "geometry": bbox, "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326,
                    "spatialRel": "esriSpatialRelIntersects", "resultOffset": offset, "resultRecordCount": page,
                })
                r.raise_for_status()
                j = r.json()
                got = j.get("features", [])
                feats.extend(got)
                if not j.get("properties", {}).get("exceededTransferLimit") and len(got) < page:
                    break
                offset += len(got)
                if not got:
                    break
            for f in feats:
                f["properties"]["_source"] = label
            dest.write_text(json.dumps({"type": "FeatureCollection", "features": feats,
                                        "_meta": {"label": label, "service": service, "layer": layer,
                                                  "fields": [x["name"] for x in meta.get("fields", [])],
                                                  "fetched": time.strftime("%Y-%m-%d")}}))
            _log(f"{label}: {len(feats)} features")


def write_manifest() -> None:
    files = sorted(p.name for p in DATA.iterdir() if p.is_file() and p.name != "manifest.json" and not p.name.endswith(".part"))
    MANIFEST.write_text(json.dumps({"built": time.strftime("%Y-%m-%d %H:%M"), "files": files}, indent=2))
    _log(f"manifest: {len(files)} files")


def main(argv: list[str]) -> None:
    refresh = "--refresh" in argv
    fetch_rasters()
    fetch_gem_faults()
    fetch_cne(refresh)
    fetch_osm(refresh)
    write_manifest()
    _log("complete")


if __name__ == "__main__":
    main(sys.argv[1:])
