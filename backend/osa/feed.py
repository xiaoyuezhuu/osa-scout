"""Weekly feed: walk every active listing that matches the saved criteria, read the ones not read before
(cached on the listing), rate them, and keep the top three at or above the minimum rating.
Run: .venv/bin/python -m osa.feed   (also triggered from the Feed page)"""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from . import config as C
from . import listings_db as ldb
from . import rating as rating_mod
from . import risk

DEFAULT_SETTINGS = {
    "max_price": 500000, "min_ha": 0.5, "max_ha": 20, "areas": ["Osa Peninsula", "Golfito & Pavones"],
    "land_only": True, "titled_only": False, "min_rating": 8.0, "allow_repeats": False, "top_n": 3,
    "max_reads_per_run": 150,   # how many unread listings one run may assess (≈3 s each)
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS feed_settings (id INTEGER PRIMARY KEY CHECK (id = 1), json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feed_editions (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, criteria TEXT NOT NULL, summary TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feed_picks (id INTEGER PRIMARY KEY AUTOINCREMENT, edition_id INTEGER NOT NULL, listing_id INTEGER NOT NULL, rank INTEGER NOT NULL,
  rating REAL, why TEXT, near_miss INTEGER DEFAULT 0);
"""
STATE: dict[str, Any] = {"running": False, "log": [], "started": None, "finished": None, "edition_id": None}


def _con() -> sqlite3.Connection:
    con = ldb.connect()
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(listings)")}
    if "rating" not in cols:
        con.execute("ALTER TABLE listings ADD COLUMN rating TEXT")
    if "reviewed_at" not in cols:
        con.execute("ALTER TABLE listings ADD COLUMN reviewed_at TEXT")
    return con


def get_settings() -> dict[str, Any]:
    with _con() as con:
        r = con.execute("SELECT json FROM feed_settings WHERE id=1").fetchone()
        return {**DEFAULT_SETTINGS, **(json.loads(r[0]) if r else {})}


def set_settings(s: dict[str, Any]) -> dict[str, Any]:
    merged = {**DEFAULT_SETTINGS, **{k: v for k, v in s.items() if k in DEFAULT_SETTINGS}}
    with _con() as con:
        con.execute("INSERT INTO feed_settings (id, json, updated_at) VALUES (1, ?, ?) ON CONFLICT(id) DO UPDATE SET json=excluded.json, updated_at=excluded.updated_at",
                    (json.dumps(merged), time.strftime("%Y-%m-%dT%H:%M:%S")))
    return merged


def candidates(s: dict[str, Any]) -> list[dict[str, Any]]:
    q: dict[str, Any] = {"limit": 5000, "max_price": s.get("max_price"), "min_m2": (s.get("min_ha") or 0) * 10_000,
                         "max_m2": (s.get("max_ha") or 0) * 10_000 or None, "has_price": True}
    if s.get("areas"):
        q["area"] = "|".join(s["areas"])
    if s.get("land_only"):
        q["kind"] = "land"
    if s.get("titled_only"):
        q["tenure"] = "titled"
    return ldb.query(q)


def _why(rep: dict[str, Any], rt: dict[str, Any]) -> list[str]:
    out = []
    cats = rep.get("categories", {})
    greens = [k for k, c in cats.items() if c.get("level") == "green" and k in ("flood", "landslide", "slope", "elevation", "access", "protected", "coast")]
    if greens:
        out.append("Clear on " + ", ".join(greens[:4]))
    for k in ("flood", "landslide", "protected", "coast", "slope", "elevation", "seismic", "soil", "access"):
        c = cats.get(k)
        if c and c.get("level") in ("red", "amber") and c.get("headline"):
            out.append(("Watch: " if c["level"] == "amber" else "Red: ") + c["headline"])
        if len(out) >= 4:
            break
    out.append(rt["notes"]["value"].split(";")[0])
    return out[:5]


def run(settings: dict[str, Any] | None = None, log=print, assess_fn=None) -> dict[str, Any]:
    s = settings or get_settings()
    assess_fn = assess_fn or (lambda lat, lon: risk.assess(lat, lon, quick=True))
    STATE.update({"running": True, "log": [], "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "finished": None, "edition_id": None})
    try:
        cands = candidates(s)
        located = [c for c in cands if c.get("lat") is not None and c["location_grade"] in ("parcel", "manual")]
        placed = [c for c in cands if c["location_grade"] == "locality"]
        log(f"{len(cands)} listings match the criteria; {len(located)} have a parcel position, {len(placed)} only a village")
        stale = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 30 * 86400))
        reads = 0
        with _con() as con:
            prev = {r[0] for r in con.execute("SELECT listing_id FROM feed_picks WHERE near_miss=0")}
            rated: list[tuple[dict, dict, dict]] = []
            for c in located:
                row = con.execute("SELECT risk, rating, reviewed_at, manual_polygon FROM listings WHERE id=?", (c["id"],)).fetchone()
                rep = json.loads(row["risk"]) if row["risk"] else None
                fresh = row["reviewed_at"] and row["reviewed_at"] >= stale and rep and rep.get("categories")
                if not fresh:
                    if reads >= int(s.get("max_reads_per_run") or 150):
                        continue
                    try:
                        poly = json.loads(row["manual_polygon"]) if row["manual_polygon"] else None
                        rep = risk.assess(c["lat"], c["lon"], polygon=poly, quick=True) if poly else assess_fn(c["lat"], c["lon"])
                    except Exception as e:  # noqa: BLE001
                        log(f"listing {c['id']}: reading failed ({e!r})")
                        continue
                    if rep.get("in_water"):
                        continue
                    rep["scale"] = {"grade": "parcel", "note": "Position is the listing's own map marker, not a surveyed boundary."}
                    reads += 1
                    if reads % 10 == 0:
                        log(f"read {reads} new listings so far…")
                parcel_like = {"price_usd": c["price_usd"], "area_m2": c["area_m2"], "polygon": None, "listing_url": c["url"], "notes": "", "risk": rep}
                rt = rating_mod.rate(parcel_like, c)
                con.execute("UPDATE listings SET risk=?, risk_at=?, rating=?, reviewed_at=? WHERE id=?",
                            (json.dumps(rep), time.strftime("%Y-%m-%dT%H:%M:%S"), json.dumps(rt), time.strftime("%Y-%m-%dT%H:%M:%S"), c["id"]))
                rated.append((c, rep, rt))
            log(f"read {reads} new listings; {len(rated)} rated")
            rated.sort(key=lambda t: -(t[2]["overall"] or 0))
            pool = [t for t in rated if s.get("allow_repeats") or t[0]["id"] not in prev]
            picks = [t for t in pool if (t[2]["overall"] or 0) >= float(s.get("min_rating") or 8)][: int(s.get("top_n") or 3)]
            near = [t for t in pool if t not in picks][:3]
            summary = {"matched": len(cands), "located": len(located), "village_only": len(placed), "read_now": reads, "rated": len(rated),
                       "picked": len(picks), "min_rating": s.get("min_rating"),
                       "best_rating": rated[0][2]["overall"] if rated else None}
            cur = con.execute("INSERT INTO feed_editions (created_at, criteria, summary) VALUES (?,?,?)",
                              (time.strftime("%Y-%m-%dT%H:%M:%S"), json.dumps(s), json.dumps(summary)))
            eid = cur.lastrowid
            for i, (c, rep, rt) in enumerate(picks, 1):
                con.execute("INSERT INTO feed_picks (edition_id, listing_id, rank, rating, why, near_miss) VALUES (?,?,?,?,?,0)", (eid, c["id"], i, rt["overall"], json.dumps(_why(rep, rt))))
            for i, (c, rep, rt) in enumerate(near, 1):
                con.execute("INSERT INTO feed_picks (edition_id, listing_id, rank, rating, why, near_miss) VALUES (?,?,?,?,?,1)", (eid, c["id"], i, rt["overall"], json.dumps(_why(rep, rt))))
        STATE["edition_id"] = eid
        log(f"edition {eid}: {len(picks)} picks at or above {s.get('min_rating')}, {len(near)} near misses; best rating {summary['best_rating']}")
        return {"edition_id": eid, **summary}
    finally:
        STATE["running"] = False
        STATE["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")


def editions(limit: int = 8) -> list[dict[str, Any]]:
    with _con() as con:
        eds = [dict(r) for r in con.execute("SELECT * FROM feed_editions ORDER BY id DESC LIMIT ?", (limit,))]
        for e in eds:
            e["criteria"] = json.loads(e["criteria"]); e["summary"] = json.loads(e["summary"])
            rows = con.execute("SELECT p.*, l.title, l.price_usd, l.area_m2, l.image, l.url, l.area, l.place_name, l.locality, l.lat, l.lon, l.location_grade, l.rating AS lrating, l.kind, l.tenure"
                               " FROM feed_picks p JOIN listings l ON l.id=p.listing_id WHERE p.edition_id=? ORDER BY p.near_miss, p.rank", (e["id"],)).fetchall()
            e["picks"] = []
            for r in rows:
                d = dict(r)
                d["why"] = json.loads(d["why"] or "[]")
                d["rating_detail"] = json.loads(d.pop("lrating") or "null")
                d["price_per_m2"] = round(d["price_usd"] / d["area_m2"], 1) if d.get("price_usd") and d.get("area_m2") else None
                e["picks"].append(d)
    return eds


if __name__ == "__main__":
    import sys
    log_path = C.DATA_DIR / "logs" / "feed.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a") as f:
        def log(m: str) -> None:
            line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {m}"
            print(line, flush=True); f.write(line + "\n"); f.flush()
        run(log=log)
