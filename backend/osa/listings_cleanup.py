"""One-off and maintenance pass over stored listings: retire rows the latest crawl of each source did not
touch, apply the current active/sold detection and area classification, then place and de-duplicate.
Run: .venv/bin/python -m osa.listings_cleanup"""
from __future__ import annotations

import sqlite3

from . import config as C
from . import listings_db as ldb
from .scrapers.base import guess_area, is_gone


def main() -> None:
    ldb.init()
    con = sqlite3.connect(C.DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    retired = 0
    for (src,) in con.execute("SELECT DISTINCT source FROM listings"):
        latest = con.execute("SELECT MAX(last_seen) FROM listings WHERE source=?", (src,)).fetchone()[0]
        cur = con.execute("UPDATE listings SET hidden=1 WHERE source=? AND last_seen < strftime('%Y-%m-%dT%H:%M:%S', ?, '-5 seconds') AND location_grade<>'manual'", (src, latest))
        retired += cur.rowcount
    import html as _html
    for r in con.execute("SELECT id, title, description FROM listings WHERE title LIKE '%&%' OR description LIKE '%&%'").fetchall():
        con.execute("UPDATE listings SET title=?, description=? WHERE id=?", (_html.unescape(r["title"] or ""), _html.unescape(r["description"] or ""), r["id"]))
    gone = 0
    areas = 0
    for r in con.execute("SELECT id, title, url, description, locality, canton FROM listings WHERE hidden=0").fetchall():
        if is_gone(r["description"] or "", r["title"] or "", r["url"] or ""):
            con.execute("UPDATE listings SET hidden=1 WHERE id=?", (r["id"],))
            gone += 1
            continue
        area = guess_area(f"{r['locality'] or ''} | {r['title']} | {r['url']} | {(r['description'] or '')[:400]}", primary=f"{r['locality'] or ''} | {r['title']} | {r['url']}")
        if area is None and r["canton"]:
            area = {"Puerto Jiménez": "Osa Peninsula", "Golfito": "Golfito & Pavones"}.get(r["canton"])
        con.execute("UPDATE listings SET area=?, hidden=? WHERE id=?", (area, int(area == "Outside region"), r["id"]))
        areas += area is not None
    con.commit()
    con.close()
    print(f"retired {retired} rows not seen by the latest crawl; hid {gone} sold/pending/index pages; area set on {areas}")
    ldb.place_localities()
    ldb.mark_duplicates()
    f = ldb.facets()
    print("active:", f["total"], "| by area:", f["by_area"], "| by grade:", f["by_grade"], "| by source:", f["by_source"])


if __name__ == "__main__":
    main()
