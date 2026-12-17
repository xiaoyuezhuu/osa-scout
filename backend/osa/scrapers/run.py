"""Scrape orchestrator: python -m osa.scrape [--only a,b] [--limit N] [--delay S]"""
from __future__ import annotations

import collections
import concurrent.futures as cf
import os
import re
import sys
import time
from typing import Any

from . import isp, bluezone, costaballena, drawmap, wp_rest, osatropical, propiedades_cr, cari
from .base import Client, Listing, is_gone
from .. import listings_db as ldb
from .. import config as C

ADAPTERS: list[tuple[dict, Any]] = [
    (isp.SOURCE, isp.iter_listings), (bluezone.SOURCE, bluezone.iter_listings), (costaballena.SOURCE, costaballena.iter_listings),
    (drawmap.SOURCE, drawmap.iter_listings), *wp_rest.ADAPTERS, (osatropical.SOURCE, osatropical.iter_listings),
    (propiedades_cr.SOURCE, propiedades_cr.iter_listings), (cari.SOURCE, cari.iter_listings),
]
SOURCES = {s["id"]: s for s, _ in ADAPTERS}


def _run_one(source: dict, fn, limit: int | None, delay: float, log) -> dict[str, Any]:
    c = Client(delay=delay)
    t0 = time.time()
    n, located = 0, 0
    coords = collections.Counter()
    rows: list[Listing] = []
    try:
        for lst in fn(c, limit):
            if re.match(r"^\s*(private|protected|sold|vendido)\b", lst.title or "", re.I) or is_gone(lst.description, lst.title, lst.url):
                continue  # password-protected, sold, or soft-404 pages still present in sitemaps
            rows.append(lst)
            n += 1
            if lst.lat is not None:
                coords[(round(lst.lat, 4), round(lst.lon, 4))] += 1
    except Exception as e:  # noqa: BLE001
        log(f"{source['id']}: adapter error {e!r}")
    # office-pin guard: a coordinate shared by 3+ listings of one source is the agency's marker, not a parcel
    for lst in rows:
        if lst.lat is not None and coords[(round(lst.lat, 4), round(lst.lon, 4))] >= 3:
            lst.raw["dropped_shared_pin"] = [lst.lat, lst.lon]
            lst.lat = lst.lon = None
            lst.location_grade = "none"
        if lst.lat is not None:
            located += 1
    ldb.upsert_many(source["id"], rows)
    if not limit:
        ldb.retire_unseen(source["id"], t0)  # a full pass defines the active set; limited test runs do not
    stat = {"source": source["id"], "listings": n, "located": located, "fetched": c.fetched, "errors": c.errors, "seconds": round(time.time() - t0)}
    log(f"{source['id']}: {n} listings, {located} with parcel coordinates, {c.fetched} requests in {stat['seconds']} s")
    return stat


LOCK = C.DATA_DIR / "scrape.lock"


def _acquire_lock() -> bool:
    """One crawl at a time (the nightly job and the Refresh button must not overlap). Stale locks (>4 h) are ignored."""
    try:
        if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 4 * 3600:
            return False
        LOCK.write_text(str(os.getpid()))
        return True
    except OSError:
        return True


def run(only: list[str] | None = None, limit: int | None = None, delay: float = 2.0, log=print) -> list[dict[str, Any]]:
    if not _acquire_lock():
        log("another crawl is running (data/scrape.lock); skipped")
        return []
    try:
        chosen = [(s, f) for s, f in ADAPTERS if not only or s["id"] in only]
        ldb.init()
        t0 = time.time()
        with cf.ThreadPoolExecutor(max_workers=min(8, len(chosen))) as ex:
            stats = list(ex.map(lambda sf: _run_one(sf[0], sf[1], limit, delay, log), chosen))
        ldb.place_localities(log)
        ldb.mark_duplicates(log)
        ldb.record_run(stats)
        f = ldb.facets()
        log(f"done in {round((time.time() - t0) / 60)} min: {f['total']} active, {f.get('new_7d', 0)} new in the last 7 days")
        return stats
    finally:
        LOCK.unlink(missing_ok=True)


def main(argv: list[str]) -> None:
    logdir = C.DATA_DIR / "logs"
    logdir.mkdir(parents=True, exist_ok=True)
    logfile = open(logdir / "scrape.log", "a")

    def log(msg: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
        print(line, flush=True)
        logfile.write(line + "\n")
        logfile.flush()

    only = None
    limit = None
    delay = 2.0
    for i, a in enumerate(argv):
        if a == "--only":
            only = argv[i + 1].split(",")
        if a == "--limit":
            limit = int(argv[i + 1])
        if a == "--delay":
            delay = float(argv[i + 1])
    run(only, limit, delay, log=log)


if __name__ == "__main__":
    main(sys.argv[1:])
