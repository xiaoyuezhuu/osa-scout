"""SQLite persistence for saved parcels (personal, single-user)."""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from . import config as C

SCHEMA = """
CREATE TABLE IF NOT EXISTS parcels (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  lat REAL NOT NULL,
  lon REAL NOT NULL,
  polygon TEXT,
  area_m2 REAL,
  price_usd REAL,
  listing_url TEXT,
  notes TEXT,
  status TEXT DEFAULT 'watching',
  risk TEXT,
  risk_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
"""

EDITABLE = ("name", "lat", "lon", "polygon", "area_m2", "price_usd", "listing_url", "notes", "status")


def connect() -> sqlite3.Connection:
    C.DATA_DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(C.DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def _row(r: sqlite3.Row) -> dict[str, Any]:
    d = dict(r)
    for k in ("polygon", "risk"):
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except json.JSONDecodeError:
                d[k] = None
    return d


def list_parcels() -> list[dict[str, Any]]:
    with connect() as con:
        return [_row(r) for r in con.execute("SELECT * FROM parcels ORDER BY created_at DESC")]


def get_parcel(pid: int) -> dict[str, Any] | None:
    with connect() as con:
        r = con.execute("SELECT * FROM parcels WHERE id=?", (pid,)).fetchone()
        return _row(r) if r else None


def create_parcel(p: dict[str, Any]) -> dict[str, Any]:
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with connect() as con:
        cur = con.execute(
            "INSERT INTO parcels (name,lat,lon,polygon,area_m2,price_usd,listing_url,notes,status,created_at,updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (p["name"], p["lat"], p["lon"], json.dumps(p["polygon"]) if p.get("polygon") else None,
             p.get("area_m2"), p.get("price_usd"), p.get("listing_url"), p.get("notes"),
             p.get("status") or "watching", now, now),
        )
        pid = cur.lastrowid
    return get_parcel(pid)  # type: ignore[return-value]


def update_parcel(pid: int, p: dict[str, Any]) -> dict[str, Any] | None:
    fields = {k: v for k, v in p.items() if k in EDITABLE}
    if "polygon" in fields:
        fields["polygon"] = json.dumps(fields["polygon"]) if fields["polygon"] else None
    if not fields:
        return get_parcel(pid)
    fields["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    sets = ", ".join(f"{k}=?" for k in fields)
    with connect() as con:
        con.execute(f"UPDATE parcels SET {sets} WHERE id=?", (*fields.values(), pid))
    return get_parcel(pid)


def set_parcel_risk(pid: int, risk: dict[str, Any]) -> None:
    with connect() as con:
        con.execute("UPDATE parcels SET risk=?, risk_at=? WHERE id=?",
                    (json.dumps(risk), time.strftime("%Y-%m-%dT%H:%M:%S"), pid))


def delete_parcel(pid: int) -> bool:
    with connect() as con:
        cur = con.execute("DELETE FROM parcels WHERE id=?", (pid,))
        return cur.rowcount > 0
