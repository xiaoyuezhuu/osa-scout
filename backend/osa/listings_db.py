"""SQLite store for scraped listings, locality placement and cross-source duplicate marking."""
from __future__ import annotations

import json
import re
import sqlite3
import time
from typing import Any, Iterable

from . import config as C
from . import geo
from .scrapers.base import AREA_BBOX, Listing, strip_accents

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  source_id TEXT NOT NULL,
  url TEXT NOT NULL UNIQUE,
  title TEXT,
  price_usd REAL,
  area_m2 REAL,
  lat REAL, lon REAL,
  location_grade TEXT DEFAULT 'none',   -- parcel | locality | manual | none
  locality TEXT,
  canton TEXT,
  area TEXT,
  description TEXT,
  image TEXT,
  land_types TEXT DEFAULT '[]',
  kind TEXT DEFAULT 'unknown',
  tenure TEXT DEFAULT 'unknown',
  raw TEXT,
  place_name TEXT,                      -- settlement the locality grade resolved to
  place_radius_m REAL,
  manual_lat REAL, manual_lon REAL, manual_polygon TEXT,
  risk TEXT, risk_at TEXT,
  dup_of INTEGER,
  hidden INTEGER DEFAULT 0,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS listings_source ON listings(source);
CREATE INDEX IF NOT EXISTS listings_price ON listings(price_usd);
CREATE TABLE IF NOT EXISTS scrape_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, stats TEXT NOT NULL);
"""


def connect() -> sqlite3.Connection:
    C.DATA_DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(C.DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def init() -> None:
    with connect() as con:
        cols = {r[1] for r in con.execute("PRAGMA table_info(listings)")}
        if "area" not in cols:
            con.execute("ALTER TABLE listings ADD COLUMN area TEXT")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def upsert_many(source: str, rows: Iterable[Listing]) -> None:
    now = _now()
    with connect() as con:
        for l in rows:
            d = l.as_row()
            con.execute(
                """INSERT INTO listings (source, source_id, url, title, price_usd, area_m2, lat, lon, location_grade, locality, canton, area,
                     description, image, land_types, kind, tenure, raw, first_seen, last_seen)
                   VALUES (:source,:source_id,:url,:title,:price_usd,:area_m2,:lat,:lon,:location_grade,:locality,:canton,:area,
                     :description,:image,:land_types,:kind,:tenure,:raw,:now,:now)
                   ON CONFLICT(url) DO UPDATE SET title=excluded.title, price_usd=excluded.price_usd, area_m2=excluded.area_m2,
                     lat=CASE WHEN listings.location_grade='manual' THEN listings.lat ELSE excluded.lat END,
                     lon=CASE WHEN listings.location_grade='manual' THEN listings.lon ELSE excluded.lon END,
                     location_grade=CASE WHEN listings.location_grade='manual' THEN 'manual' ELSE excluded.location_grade END,
                     locality=excluded.locality, canton=COALESCE(excluded.canton, listings.canton), area=COALESCE(excluded.area, listings.area), description=excluded.description, hidden=0,
                     image=excluded.image, land_types=excluded.land_types, kind=excluded.kind, tenure=excluded.tenure, raw=excluded.raw,
                     last_seen=excluded.last_seen""",
                {**d, "now": now})


def retire_unseen(source: str, run_started: float) -> int:
    """Rows of this source that the latest crawl did not touch are retired (hidden), not deleted."""
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(run_started - 5))  # same ISO 'T' format as last_seen
    with connect() as con:
        cur = con.execute("UPDATE listings SET hidden=1 WHERE source=? AND last_seen < ? AND location_grade<>'manual'", (source, cutoff))
        return cur.rowcount


# Names brokers use that are not OSM place nodes, or that need pinning to a specific node. (lat, lon, radius m, area)
PLACE_ALIASES = [
    (r"drake\s*bay|bah[ií]a\s*drake|agujitas", "Agujitas (Drake Bay)", 8.6891, -83.6645, 1200, "Osa Peninsula"),
    (r"cabo\s*matapalo|\bmatapalo\b", "Cabo Matapalo", 8.3748, -83.2914, 2500, "Osa Peninsula"),
    (r"\bpavones\b|punta\s*banco|r[ií]o\s*claro\s*\(pavones\)", "Pavones", 8.3948, -83.1348, 2500, "Golfito & Pavones"),
    (r"playa\s*zancudo|\bzancudo\b", "Zancudo", 8.5385, -83.1449, 1500, "Golfito & Pavones"),
    (r"puerto\s*jim[eé]nez", "Puerto Jiménez", 8.5354, -83.3061, 2000, "Osa Peninsula"),
    (r"\bcarate\b", "Carate", 8.4430, -83.4601, 2000, "Osa Peninsula"),
    (r"\bsierpe\b", "Sierpe", 8.8619, -83.4711, 1500, "Osa Peninsula"),
    (r"\bgolfito\b", "Golfito", 8.6395, -83.1692, 2500, "Golfito & Pavones"),
    (r"\buvita\b", "Uvita", 9.1731, -83.7364, 2500, "Costa Ballena"),
    (r"\bojochal\b", "Ojochal", 9.0868, -83.6477, 2000, "Costa Ballena"),
    (r"\bdominical\b", "Dominical", 9.2510, -83.8640, 2500, "Costa Ballena"),
]

PLACE_RADIUS = {"city": 2500, "town": 1500, "village": 900, "hamlet": 600, "neighbourhood": 500, "isolated_dwelling": 400, "locality": 800}


def _place_index() -> list[tuple[str, str, float, float, str]]:
    lyr = geo.layer("osm_places")
    out = []
    for f in lyr.features:
        p = f["properties"]
        x, y = f["geometry"]["coordinates"]
        if p.get("name"):
            out.append((strip_accents(p["name"]).lower(), p["name"], y, x, p.get("place", "locality")))
    return out


def place_localities(log=print) -> None:
    """Give locality-grade listings a settlement point from the OSM place nodes (never a parcel position)."""
    idx = _place_index()
    with connect() as con:
        rows = con.execute("SELECT id, title, locality, description, canton, url, area FROM listings WHERE (lat IS NULL OR location_grade='locality') AND location_grade IN ('none','locality')").fetchall()
        placed = 0
        for r in rows:
            text = strip_accents(f"{r['locality'] or ''} | {r['title'] or ''} | {r['url']} | {(r['description'] or '')[:400]}").lower().replace("-", " ")
            best = None
            bbox = AREA_BBOX.get(r["area"] or "")
            if r["area"] == "Outside region":
                con.execute("UPDATE listings SET lat=NULL, lon=NULL, location_grade='none', place_name=NULL WHERE id=?", (r["id"],))
                continue
            # 1) OSM place nodes inside the listing's area (longest name wins); 2) broker-name aliases as fallback
            # only nodes inside the listing's own area, so a Costa Ballena lot never lands on a peninsula village of the same name
            for norm, name, lat, lon, kind in idx:
                if len(norm) < 4 or norm in ("osa", "puntarenas", "costa rica"):
                    continue
                if bbox and not (bbox[0] <= lat <= bbox[1] and bbox[2] <= lon <= bbox[3]):
                    continue
                if norm in text:
                    score = (len(norm), {"town": 3, "village": 2, "city": 3}.get(kind, 1))
                    if best is None or score > best[0]:
                        best = (score, name, lat, lon, kind)
            if best:
                _, name, lat, lon, kind = best
                con.execute("UPDATE listings SET lat=?, lon=?, location_grade='locality', place_name=?, place_radius_m=? WHERE id=?",
                            (lat, lon, name, PLACE_RADIUS.get(kind, 800), r["id"]))
                placed += 1
                continue
            alias = next(((n, la, lo, rad) for pat, n, la, lo, rad, ar in PLACE_ALIASES if re.search(pat, text) and (not r["area"] or ar == r["area"])), None)
            if alias:
                n, la, lo, rad = alias
                con.execute("UPDATE listings SET lat=?, lon=?, location_grade='locality', place_name=?, place_radius_m=? WHERE id=?", (la, lo, n, rad, r["id"]))
                placed += 1
            else:
                con.execute("UPDATE listings SET lat=NULL, lon=NULL, location_grade='none', place_name=NULL WHERE id=?", (r["id"],))
    log(f"placed {placed} of {len(rows)} unlocated listings at a settlement")


def mark_duplicates(log=print) -> None:
    """Same lot republished on several sites: same rounded area and price (or same title) -> keep the first seen."""
    with connect() as con:
        rows = con.execute("SELECT id, source, title, price_usd, area_m2, first_seen FROM listings WHERE hidden=0 ORDER BY first_seen, id").fetchall()
        seen: dict[tuple, tuple[int, str]] = {}
        dups = 0
        for r in rows:
            # Only across sources (the same lot republished elsewhere), and only on price AND area together,
            # or an identical long title. Same-source rows are distinct listings by construction.
            keys = []
            if r["price_usd"] and r["area_m2"]:
                keys.append(("pa", round(r["price_usd"] / 1000), round(r["area_m2"] / 100)))
            t = strip_accents(r["title"] or "").lower()
            t = " ".join(w for w in t.split() if len(w) > 3)
            if len(t) > 25:
                keys.append(("t", t[:80]))
            dup_of = None
            for k in keys:
                hit = seen.get(k)
                if hit and hit[0] != r["id"] and hit[1] != r["source"]:
                    dup_of = hit[0]
                    break
            for k in keys:
                seen.setdefault(k, (r["id"], r["source"]))
            con.execute("UPDATE listings SET dup_of=? WHERE id=?", (dup_of, r["id"]))
            dups += dup_of is not None
    log(f"marked {dups} cross-source duplicates")


def record_run(stats: list[dict[str, Any]]) -> None:
    with connect() as con:
        con.execute("INSERT INTO scrape_runs (at, stats) VALUES (?, ?)", (_now(), json.dumps(stats)))


_baseline_cache: dict[str, Any] = {}


def new_cutoff(con: sqlite3.Connection, days: float = 7) -> str:
    """A listing is new if first seen within `days` and after the first crawl finished (day-one rows are the baseline)."""
    first = con.execute("SELECT MIN(at) FROM scrape_runs").fetchone()[0]
    recent = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 86400 * days))
    if first:
        base = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.mktime(time.strptime(first, "%Y-%m-%dT%H:%M:%S")) + 3600))
        return max(recent, base)
    return recent


def _row(r: sqlite3.Row, cutoff: str | None = None) -> dict[str, Any]:
    d = dict(r)
    d["is_new"] = bool(cutoff and (d.get("first_seen") or "") >= cutoff)
    for k in ("land_types", "manual_polygon", "risk"):
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except json.JSONDecodeError:
                d[k] = None
    d.pop("raw", None)
    d["price_per_m2"] = round(d["price_usd"] / d["area_m2"], 2) if d.get("price_usd") and d.get("area_m2") else None
    if d["location_grade"] == "manual" and d.get("manual_lat") is not None:
        d["lat"], d["lon"] = d["manual_lat"], d["manual_lon"]
    return d


def query(f: dict[str, Any]) -> list[dict[str, Any]]:
    where, args = ["hidden=0", "(area IS NULL OR area<>'Outside region')"], []
    if not f.get("include_dups"):
        where.append("dup_of IS NULL")
    if f.get("source"):
        where.append("source=?"); args.append(f["source"])
    if f.get("canton"):
        where.append("canton=?"); args.append(f["canton"])
    if f.get("area"):
        areas = f["area"].split("|")
        where.append("area IN (%s)" % ",".join("?" * len(areas))); args.extend(areas)
    if f.get("min_price") is not None:
        where.append("price_usd>=?"); args.append(f["min_price"])
    if f.get("max_price") is not None:
        where.append("price_usd<=?"); args.append(f["max_price"])
    if f.get("min_m2") is not None:
        where.append("area_m2>=?"); args.append(f["min_m2"])
    if f.get("max_m2") is not None:
        where.append("area_m2<=?"); args.append(f["max_m2"])
    if f.get("kind"):
        where.append("kind=?"); args.append(f["kind"])
    if f.get("tenure"):
        where.append("tenure=?"); args.append(f["tenure"])
    if f.get("grade"):
        grades = f["grade"].split(",")
        where.append("location_grade IN (%s)" % ",".join("?" * len(grades))); args.extend(grades)
    if f.get("land_type"):
        for lt in f["land_type"].split(","):
            where.append("land_types LIKE ?"); args.append(f'%"{lt}"%')
    if f.get("q"):
        where.append("(title LIKE ? OR description LIKE ? OR locality LIKE ?)"); args.extend([f"%{f['q']}%"] * 3)
    if f.get("has_price"):
        where.append("price_usd IS NOT NULL")
    if f.get("new_days"):
        with connect() as con0:
            where.append("first_seen >= ?"); args.append(new_cutoff(con0, float(f["new_days"])))
    order = {"price": "price_usd ASC NULLS LAST", "price_desc": "price_usd DESC NULLS LAST", "ppm2": "(price_usd/area_m2) ASC NULLS LAST",
             "area": "area_m2 DESC NULLS LAST", "newest": "first_seen DESC"}.get(f.get("sort") or "newest", "first_seen DESC")
    sql = f"SELECT * FROM listings WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ?"
    args.append(int(f.get("limit") or 500))
    with connect() as con:
        cutoff = new_cutoff(con)
        return [_row(r, cutoff) for r in con.execute(sql, args)]


def get(lid: int) -> dict[str, Any] | None:
    with connect() as con:
        r = con.execute("SELECT * FROM listings WHERE id=?", (lid,)).fetchone()
        return _row(r, new_cutoff(con)) if r else None


def set_manual_location(lid: int, lat: float, lon: float, polygon: dict | None) -> None:
    with connect() as con:
        con.execute("UPDATE listings SET manual_lat=?, manual_lon=?, manual_polygon=?, location_grade='manual' WHERE id=?",
                    (lat, lon, json.dumps(polygon) if polygon else None, lid))


def set_risk(lid: int, risk: dict[str, Any]) -> None:
    with connect() as con:
        con.execute("UPDATE listings SET risk=?, risk_at=? WHERE id=?", (json.dumps(risk), _now(), lid))


def set_hidden(lid: int, hidden: bool) -> None:
    with connect() as con:
        con.execute("UPDATE listings SET hidden=? WHERE id=?", (int(hidden), lid))


def facets() -> dict[str, Any]:
    with connect() as con:
        n = con.execute("SELECT COUNT(*) FROM listings WHERE hidden=0 AND dup_of IS NULL").fetchone()[0]
        by_source = {r[0]: r[1] for r in con.execute("SELECT source, COUNT(*) FROM listings WHERE hidden=0 AND dup_of IS NULL GROUP BY source")}
        by_grade = {r[0]: r[1] for r in con.execute("SELECT location_grade, COUNT(*) FROM listings WHERE hidden=0 AND dup_of IS NULL GROUP BY location_grade")}
        by_canton = {r[0] or "unknown": r[1] for r in con.execute("SELECT canton, COUNT(*) FROM listings WHERE hidden=0 AND dup_of IS NULL GROUP BY canton")}
        by_area = {r[0] or "unknown": r[1] for r in con.execute("SELECT area, COUNT(*) FROM listings WHERE hidden=0 AND dup_of IS NULL GROUP BY area")}
        by_kind = {r[0]: r[1] for r in con.execute("SELECT kind, COUNT(*) FROM listings WHERE hidden=0 AND dup_of IS NULL GROUP BY kind")}
        by_tenure = {r[0]: r[1] for r in con.execute("SELECT tenure, COUNT(*) FROM listings WHERE hidden=0 AND dup_of IS NULL GROUP BY tenure")}
        last = con.execute("SELECT at, stats FROM scrape_runs ORDER BY id DESC LIMIT 1").fetchone()
        week = new_cutoff(con)
        new_7d = con.execute("SELECT COUNT(*) FROM listings WHERE hidden=0 AND dup_of IS NULL AND (area IS NULL OR area<>'Outside region') AND first_seen >= ?", (week,)).fetchone()[0]
        runs = [dict(at=r[0]) for r in con.execute("SELECT at FROM scrape_runs ORDER BY id DESC LIMIT 14")]
        lt: dict[str, int] = {}
        for r in con.execute("SELECT land_types FROM listings WHERE hidden=0 AND dup_of IS NULL"):
            for x in json.loads(r[0] or "[]"):
                lt[x] = lt.get(x, 0) + 1
    return {"total": n, "by_source": by_source, "by_grade": by_grade, "by_canton": by_canton, "by_area": by_area, "by_kind": by_kind,
            "by_tenure": by_tenure, "by_land_type": lt, "new_7d": new_7d, "runs": runs,
            "last_run": {"at": last[0], "stats": json.loads(last[1])} if last else None}
