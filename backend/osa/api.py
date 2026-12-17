"""FastAPI app for Osa Scout. Run: uv run uvicorn osa.api:app --reload --port 8000"""
from __future__ import annotations

import json
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from . import config as C
from . import db, geo, live, risk
from . import listings_db as ldb
from . import rating as rating_mod
from . import feed as feed_mod
import threading

app = FastAPI(title="Osa Scout API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=C.ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def require_key(request, call_next):
    """In production the site's server-side proxy adds X-Osa-Key; nothing else may call the API."""
    if C.API_KEY and request.url.path.startswith("/api/") and request.url.path != "/api/health":
        if request.headers.get("x-osa-key") != C.API_KEY:
            from fastapi.responses import JSONResponse as _J
            return _J({"detail": "missing or wrong API key"}, status_code=401)
    return await call_next(request)


@app.on_event("startup")
def _startup() -> None:
    if C.SCHEDULE:
        from . import scheduler
        scheduler.start()

LAYERS = {"osm_waterways", "osm_protected_areas", "osm_coastline", "osm_roads", "osm_places", "gem_faults_region", *C.CNE_LAYERS}


class ParcelIn(BaseModel):
    name: str
    lat: float
    lon: float
    polygon: dict | None = None
    area_m2: float | None = None
    price_usd: float | None = None
    listing_url: str | None = None
    notes: str | None = None
    status: str | None = None


class ParcelPatch(BaseModel):
    name: str | None = None
    lat: float | None = None
    lon: float | None = None
    polygon: dict | None = None
    area_m2: float | None = None
    price_usd: float | None = None
    listing_url: str | None = None
    notes: str | None = None
    status: str | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "datapack": geo.data_pack_status()}


@app.get("/api/config")
def config() -> dict[str, Any]:
    return {"bbox": C.BBOX, "center": C.MAP_CENTER, "named_zones": C.CNE_NAMED_ZONES,
            "layers": {k: v[2] for k, v in C.CNE_LAYERS.items()}}


class RiskIn(BaseModel):
    lat: float
    lon: float
    polygon: dict | None = None
    climate: bool = False
    full: bool = False


@app.get("/api/land")
def land(lat: float = Query(...), lon: float = Query(...)) -> dict[str, Any]:
    """Fast local check: is this point on land? Used to refuse clicks in the sea."""
    return {"land": not geo.is_sea(lat, lon), "elevation_m": geo.elevation_at(lat, lon)}


@app.get("/api/risk")
def risk_at(lat: float = Query(...), lon: float = Query(...), climate: bool = False, full: bool = False) -> dict[str, Any]:
    """quick by default (soil capped at 10 s); full=1 waits longer for SoilGrids and adds the WRB class."""
    return risk.assess(lat, lon, include_climate=climate, quick=not (climate or full))


@app.post("/api/risk")
def risk_post(q: RiskIn) -> dict[str, Any]:
    return risk.assess(q.lat, q.lon, polygon=q.polygon, include_climate=q.climate, quick=not (q.climate or q.full))


@app.get("/api/climate")
def climate_at(lat: float = Query(...), lon: float = Query(...)) -> dict[str, Any]:
    return live.climate_projection(lat, lon) or {}


@app.get("/api/imagery")
def imagery(lat: float = Query(...), lon: float = Query(...)) -> dict[str, Any]:
    return live.imagery_metadata(lat, lon) or {}


@app.get("/api/geocode")
def geocode(q: str) -> list[dict[str, Any]]:
    return live.geocode(q)


@app.get("/api/layers/{name}")
def layer(name: str):
    if name not in LAYERS:
        raise HTTPException(404, "unknown layer")
    path = C.DATA_DIR / f"{name}.geojson"
    if not path.exists():
        raise HTTPException(404, "layer not in data pack")
    return FileResponse(path, media_type="application/geo+json")


def _listing_for(row: dict[str, Any]) -> dict[str, Any] | None:
    url = row.get("listing_url")
    if not url:
        return None
    try:
        with ldb.connect() as con:
            r = con.execute("SELECT * FROM listings WHERE url=?", (url,)).fetchone()
            return ldb._row(r) if r else None
    except Exception:  # noqa: BLE001
        return None


def _rated(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    row["rating"] = rating_mod.rate(row, _listing_for(row))
    return row


@app.get("/api/parcels")
def parcels() -> list[dict[str, Any]]:
    return [_rated(r) for r in db.list_parcels()]


@app.post("/api/parcels")
def create_parcel(p: ParcelIn, assess: bool = True) -> dict[str, Any]:
    # one parcel per listing: saving the same listing again returns the existing parcel
    if p.listing_url:
        for existing in db.list_parcels():
            if existing.get("listing_url") == p.listing_url:
                existing["already_saved"] = True
                return _rated(existing)  # type: ignore[return-value]
    row = db.create_parcel(p.model_dump())
    if assess:
        rep = risk.assess(row["lat"], row["lon"], polygon=row.get("polygon"), include_climate=True)
        db.set_parcel_risk(row["id"], rep)
        row = db.get_parcel(row["id"])  # type: ignore[assignment]
    return _rated(row)  # type: ignore[return-value]


@app.get("/api/parcels/{pid}")
def get_parcel(pid: int) -> dict[str, Any]:
    row = db.get_parcel(pid)
    if not row:
        raise HTTPException(404)
    return _rated(row)  # type: ignore[return-value]


@app.patch("/api/parcels/{pid}")
def patch_parcel(pid: int, p: ParcelPatch) -> dict[str, Any]:
    fields = {k: v for k, v in p.model_dump().items() if v is not None or k == "polygon"}
    if "polygon" in fields and p.polygon is None and "polygon" not in p.model_fields_set:
        fields.pop("polygon")
    row = db.update_parcel(pid, fields)
    if not row:
        raise HTTPException(404)
    if any(k in fields for k in ("lat", "lon", "polygon")):
        rep = risk.assess(row["lat"], row["lon"], polygon=row.get("polygon"), include_climate=True)
        db.set_parcel_risk(pid, rep)
        row = db.get_parcel(pid)  # type: ignore[assignment]
    return _rated(row)  # type: ignore[return-value]


@app.post("/api/parcels/{pid}/assess")
def reassess(pid: int) -> dict[str, Any]:
    row = db.get_parcel(pid)
    if not row:
        raise HTTPException(404)
    rep = risk.assess(row["lat"], row["lon"], polygon=row.get("polygon"), include_climate=True)
    db.set_parcel_risk(pid, rep)
    return _rated(db.get_parcel(pid))  # type: ignore[return-value]


@app.delete("/api/parcels/{pid}")
def delete_parcel(pid: int) -> dict[str, Any]:
    if not db.delete_parcel(pid):
        raise HTTPException(404)
    return {"deleted": pid}


# ---------------------------------------------------------------- listings
class LocateIn(BaseModel):
    lat: float
    lon: float
    polygon: dict | None = None


class ScrapeIn(BaseModel):
    only: list[str] | None = None
    limit: int | None = None
    delay: float = 2.0


_scrape_state: dict[str, Any] = {"running": False, "log": [], "started": None, "finished": None, "stats": None}


@app.get("/api/listings")
def listings(source: str | None = None, canton: str | None = None, area: str | None = None, min_price: float | None = None, max_price: float | None = None,
             min_m2: float | None = None, max_m2: float | None = None, kind: str | None = None, tenure: str | None = None,
             grade: str | None = None, land_type: str | None = None, q: str | None = None, has_price: bool = False,
             new_days: float | None = None, sort: str | None = None, limit: int = 500, include_dups: bool = False) -> list[dict[str, Any]]:
    return ldb.query({"source": source, "canton": canton, "area": area, "new_days": new_days, "min_price": min_price, "max_price": max_price, "min_m2": min_m2, "max_m2": max_m2,
                      "kind": kind, "tenure": tenure, "grade": grade, "land_type": land_type, "q": q, "has_price": has_price,
                      "sort": sort, "limit": limit, "include_dups": include_dups})


@app.get("/api/listings/facets")
def listing_facets() -> dict[str, Any]:
    from .scrapers.run import SOURCES
    f = ldb.facets()
    f["sources"] = {k: v["name"] for k, v in SOURCES.items()}
    return f


@app.get("/api/listings/geojson")
def listings_geojson() -> dict[str, Any]:
    rows = ldb.query({"limit": 5000})
    feats = []
    for r in rows:
        if r.get("lat") is None:
            continue
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                      "properties": {"id": r["id"], "title": r["title"], "grade": r["location_grade"], "price_usd": r["price_usd"],
                                     "area_m2": r["area_m2"], "price_per_m2": r.get("price_per_m2"), "radius_m": r.get("place_radius_m"),
                                     "source": r["source"], "kind": r["kind"], "tenure": r["tenure"], "image": r.get("image"),
                                     "place": r.get("place_name") or r.get("locality"), "area": r.get("area"), "is_new": r.get("is_new", False)}})
    return {"type": "FeatureCollection", "features": feats}


@app.get("/api/listings/{lid}")
def listing(lid: int) -> dict[str, Any]:
    r = ldb.get(lid)
    if not r:
        raise HTTPException(404)
    return r


@app.post("/api/listings/{lid}/locate")
def locate_listing(lid: int, q: LocateIn) -> dict[str, Any]:
    if not ldb.get(lid):
        raise HTTPException(404)
    ldb.set_manual_location(lid, q.lat, q.lon, q.polygon)
    rep = risk.assess(q.lat, q.lon, polygon=q.polygon, quick=True)
    ldb.set_risk(lid, rep)
    return ldb.get(lid)  # type: ignore[return-value]


@app.post("/api/listings/{lid}/risk")
def listing_risk(lid: int, full: bool = False) -> dict[str, Any]:
    r = ldb.get(lid)
    if not r:
        raise HTTPException(404)
    if r.get("lat") is None:
        raise HTTPException(409, "listing has no location yet")
    poly = r.get("manual_polygon") if r["location_grade"] == "manual" else None
    rep = risk.assess(r["lat"], r["lon"], polygon=poly, quick=not full)
    if r["location_grade"] == "locality" and not rep.get("in_water"):
        rep = risk.locality_scale(rep, r.get("place_name"), r.get("place_radius_m"))
    elif r["location_grade"] in ("parcel",) and not rep.get("in_water"):
        rep["scale"] = {"grade": "parcel", "note": "Position is the listing's own map marker, not a surveyed boundary. Confirm it before relying on slope or river distance."}
    ldb.set_risk(lid, rep)
    return rep


@app.post("/api/listings/{lid}/hide")
def hide_listing(lid: int, hidden: bool = True) -> dict[str, Any]:
    ldb.set_hidden(lid, hidden)
    return {"id": lid, "hidden": hidden}


@app.post("/api/scrape")
def start_scrape(q: ScrapeIn) -> dict[str, Any]:
    if _scrape_state["running"]:
        return {"started": False, "reason": "already running", **{k: v for k, v in _scrape_state.items() if k != "log"}}
    from .scrapers.run import run as scrape_run

    def job():
        _scrape_state.update({"running": True, "log": [], "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "finished": None, "stats": None})
        try:
            stats = scrape_run(q.only, q.limit, q.delay, log=lambda m: _scrape_state["log"].append(m))
            _scrape_state["stats"] = stats
        except Exception as e:  # noqa: BLE001
            _scrape_state["log"].append(f"failed: {e!r}")
        finally:
            _scrape_state["running"] = False
            _scrape_state["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")

    threading.Thread(target=job, daemon=True).start()
    return {"started": True}


@app.get("/api/scrape/status")
def scrape_status() -> dict[str, Any]:
    return _scrape_state


# ---------------------------------------------------------------- feed
class FeedSettings(BaseModel):
    max_price: float | None = None
    min_ha: float | None = None
    max_ha: float | None = None
    areas: list[str] | None = None
    land_only: bool | None = None
    titled_only: bool | None = None
    min_rating: float | None = None
    allow_repeats: bool | None = None
    top_n: int | None = None


@app.get("/api/feed/settings")
def feed_settings() -> dict[str, Any]:
    return feed_mod.get_settings()


@app.put("/api/feed/settings")
def feed_settings_put(s: FeedSettings) -> dict[str, Any]:
    return feed_mod.set_settings({k: v for k, v in s.model_dump().items() if v is not None})


@app.get("/api/feed")
def feed() -> dict[str, Any]:
    return {"settings": feed_mod.get_settings(), "editions": feed_mod.editions(), "status": feed_mod.STATE}


@app.post("/api/feed/run")
def feed_run(s: FeedSettings | None = None) -> dict[str, Any]:
    if feed_mod.STATE["running"]:
        return {"started": False, "reason": "already running"}
    if s is not None:
        feed_mod.set_settings({k: v for k, v in s.model_dump().items() if v is not None})

    def job():
        try:
            feed_mod.run(log=lambda m: feed_mod.STATE["log"].append(m))
        except Exception as e:  # noqa: BLE001
            feed_mod.STATE["log"].append(f"failed: {e!r}")
            feed_mod.STATE["running"] = False

    threading.Thread(target=job, daemon=True).start()
    return {"started": True}


@app.get("/api/feed/status")
def feed_status() -> dict[str, Any]:
    return feed_mod.STATE


# ---------------------------------------------------------------- admin: move the database between machines
from fastapi import UploadFile, File  # noqa: E402
import shutil  # noqa: E402
import sqlite3  # noqa: E402


@app.get("/api/admin/export-db")
def export_db():
    """Download the whole SQLite file (parcels, listings, feed). Protected by the API key like everything else."""
    if not C.DB_PATH.exists():
        raise HTTPException(404, "no database yet")
    snap = C.DATA_DIR / "osa_scout.export.db"
    src = sqlite3.connect(C.DB_PATH)
    dst = sqlite3.connect(snap)
    src.backup(dst)  # consistent copy even while the API is in use
    dst.close(); src.close()
    return FileResponse(snap, media_type="application/octet-stream", filename="osa_scout.db")


@app.post("/api/admin/import-db")
async def import_db(file: UploadFile = File(...)) -> dict[str, Any]:
    """Replace the server database with an uploaded SQLite file (e.g. your local one). The old file is kept as a backup."""
    tmp = C.DATA_DIR / "osa_scout.upload.db"
    with open(tmp, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        con = sqlite3.connect(tmp)
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("parcels", "listings") if t in tables}
        con.close()
    except sqlite3.DatabaseError as e:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, f"not a SQLite database: {e}")
    if "parcels" not in tables or "listings" not in tables:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, f"database has no parcels/listings tables (found {sorted(tables)[:8]})")
    if C.DB_PATH.exists():
        shutil.copy2(C.DB_PATH, C.DATA_DIR / f"osa_scout.backup.{time.strftime('%Y%m%d-%H%M%S')}.db")
    for suffix in ("", "-wal", "-shm"):
        pth = C.DATA_DIR / f"osa_scout.db{suffix}"
        if suffix and pth.exists():
            pth.unlink()
    shutil.move(tmp, C.DB_PATH)
    return {"imported": True, "counts": counts}


# ---------------------------------------------------------------- admin: data pack on a server that cannot download
from . import data_pack  # noqa: E402

_pack: dict[str, Any] = {"running": False, "log": [], "error": None}


def _pack_files() -> set[str]:
    return set(geo.data_pack_status()["present"])


@app.post("/api/admin/import-file")
async def import_file(name: str, file: UploadFile = File(...)) -> dict[str, Any]:
    """Upload one data-pack file (only the expected file names are accepted), e.g. the OSM layers
    derived locally when the server cannot reach Geofabrik."""
    if name not in _pack_files():
        raise HTTPException(400, f"not a data-pack file: {name}")
    tmp = C.DATA_DIR / f"{name}.upload"
    with open(tmp, "wb") as f:
        shutil.copyfileobj(file.file, f)
    size = tmp.stat().st_size
    if size == 0:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, "empty upload")
    shutil.move(tmp, C.DATA_DIR / name)
    return {"stored": name, "bytes": size}


@app.post("/api/admin/build-pack")
def build_pack(refresh: bool = False) -> dict[str, Any]:
    """Run the data-pack builder in the background (fills in whatever is missing, writes the manifest)."""
    if _pack["running"]:
        return {"started": False, "running": True}

    def run() -> None:
        _pack.update(running=True, log=[], error=None)
        orig = data_pack._log

        def tee(msg: str) -> None:
            _pack["log"].append(msg)
            orig(msg)
        data_pack._log = tee
        try:
            data_pack.main(["--refresh"] if refresh else [])
            geo.reload_layers()
        except Exception as e:  # noqa: BLE001
            _pack["error"] = f"{type(e).__name__}: {e}"
            orig(f"failed: {_pack['error']}")
        finally:
            data_pack._log = orig
            _pack["running"] = False
    threading.Thread(target=run, daemon=True, name="data-pack").start()
    return {"started": True, "running": True}


@app.get("/api/admin/pack-status")
def pack_status() -> dict[str, Any]:
    return {"running": _pack["running"], "error": _pack["error"], "log": _pack["log"][-30:], "datapack": geo.data_pack_status()}
