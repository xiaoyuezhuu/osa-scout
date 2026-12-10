"""FastAPI app for Osa Scout. Run: uv run uvicorn osa.api:app --reload --port 8000"""
from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from . import config as C
from . import db, geo, live, risk

app = FastAPI(title="Osa Scout API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])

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


@app.get("/api/parcels")
def parcels() -> list[dict[str, Any]]:
    return db.list_parcels()


@app.post("/api/parcels")
def create_parcel(p: ParcelIn, assess: bool = True) -> dict[str, Any]:
    row = db.create_parcel(p.model_dump())
    if assess:
        rep = risk.assess(row["lat"], row["lon"], polygon=row.get("polygon"), include_climate=True)
        db.set_parcel_risk(row["id"], rep)
        row = db.get_parcel(row["id"])  # type: ignore[assignment]
    return row


@app.get("/api/parcels/{pid}")
def get_parcel(pid: int) -> dict[str, Any]:
    row = db.get_parcel(pid)
    if not row:
        raise HTTPException(404)
    return row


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
    return row


@app.post("/api/parcels/{pid}/assess")
def reassess(pid: int) -> dict[str, Any]:
    row = db.get_parcel(pid)
    if not row:
        raise HTTPException(404)
    rep = risk.assess(row["lat"], row["lon"], polygon=row.get("polygon"), include_climate=True)
    db.set_parcel_risk(pid, rep)
    return db.get_parcel(pid)  # type: ignore[return-value]


@app.delete("/api/parcels/{pid}")
def delete_parcel(pid: int) -> dict[str, Any]:
    if not db.delete_parcel(pid):
        raise HTTPException(404)
    return {"deleted": pid}
