#!/usr/bin/env python3
"""Move the Osa Scout database between this machine and the deployed site, through the site's own login.

  python scripts/push_db.py push --site https://osa.example.app --password '…'      # upload data/osa_scout.db
  python scripts/push_db.py pull --site https://osa.example.app --password '…'      # download to data/osa_scout.pulled.db
  python scripts/push_db.py push-osm --site … --password …     # upload the 5 OSM layers built locally, then finish the pack
  python scripts/push_db.py build-pack --site … --password …   # (re)run the data-pack builder on the server
  python scripts/push_db.py pack-status --site … --password …  # what the server has / is doing
  python scripts/push_db.py crawl --site … --password …        # start a full listings crawl on the server now (~1 h)
  python scripts/push_db.py crawl-status --site … --password … # progress / last result
  python scripts/push_db.py feed --site … --password …         # build a feed edition now

Only the standard library is used. The site must be deployed with OSA_SITE_PASSWORD set."""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import mimetypes
import pathlib
import sys
import urllib.request
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOCAL_DB = ROOT / "data" / "osa_scout.db"
OSM_FILES = ["osm_waterways.geojson", "osm_protected_areas.geojson", "osm_coastline.geojson", "osm_roads.geojson", "osm_places.geojson"]


def session(site: str, password: str) -> urllib.request.OpenerDirector:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    req = urllib.request.Request(f"{site}/api/auth", data=json.dumps({"password": password}).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(req) as r:
        if json.load(r).get("ok") is not True:
            sys.exit("login refused")
    return opener


def upload(opener: urllib.request.OpenerDirector, url: str, path: pathlib.Path, filename: str) -> dict:
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {mimetypes.guess_type(str(path))[0] or 'application/octet-stream'}\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
    with opener.open(req, timeout=600) as r:
        return json.load(r)


def push(site: str, password: str, path: pathlib.Path) -> None:
    if not path.exists():
        sys.exit(f"no database at {path}")
    print("server:", upload(session(site, password), f"{site}/api/admin/import-db", path, "osa_scout.db"))


def push_osm(site: str, password: str) -> None:
    opener = session(site, password)
    for name in OSM_FILES:
        path = ROOT / "data" / name
        if not path.exists():
            sys.exit(f"missing {path}; run  python -m osa.data_pack  in backend/ first")
        print(name, upload(opener, f"{site}/api/admin/import-file?name={name}", path, name))
    build(opener, site)


def build(opener: urllib.request.OpenerDirector, site: str) -> None:
    req = urllib.request.Request(f"{site}/api/admin/build-pack", data=b"", method="POST")
    with opener.open(req, timeout=60) as r:
        print("build-pack:", json.load(r), "— follow with: pack-status")


def post_json(opener: urllib.request.OpenerDirector, url: str, payload: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(req, timeout=60) as r:
        return json.load(r)


def crawl(opener: urllib.request.OpenerDirector, site: str) -> None:
    print("crawl:", post_json(opener, f"{site}/api/scrape", {}), "— follow with: crawl-status")


def crawl_status(opener: urllib.request.OpenerDirector, site: str) -> None:
    with opener.open(f"{site}/api/scrape/status", timeout=60) as r:
        st = json.load(r)
    print("running:", st["running"], " started:", st["started"], " finished:", st["finished"])
    if st.get("stats"):
        print("stats:", json.dumps(st["stats"])[:600])
    for line in st["log"][-25:]:
        print("  ", line)


def feed(opener: urllib.request.OpenerDirector, site: str) -> None:
    print("feed:", post_json(opener, f"{site}/api/feed/run", {}))


def pack_status(opener: urllib.request.OpenerDirector, site: str) -> None:
    with opener.open(f"{site}/api/admin/pack-status", timeout=60) as r:
        st = json.load(r)
    print("running:", st["running"], " error:", st["error"], " missing:", st["datapack"]["missing"] or "none", " built:", st["datapack"]["built"])
    for line in st["log"]:
        print("  ", line)


def pull(site: str, password: str, out: pathlib.Path) -> None:
    opener = session(site, password)
    with opener.open(f"{site}/api/admin/export-db", timeout=600) as r:
        out.write_bytes(r.read())
    print(f"saved {out} ({out.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["push", "pull", "push-osm", "build-pack", "pack-status", "crawl", "crawl-status", "feed"])
    ap.add_argument("--site", required=True, help="https://… the deployed site (web service domain)")
    ap.add_argument("--password", required=True, help="OSA_SITE_PASSWORD")
    ap.add_argument("--file", default=None, help="database path (default data/osa_scout.db, or data/osa_scout.pulled.db for pull)")
    a = ap.parse_args()
    site = a.site.rstrip("/")
    if a.action == "push":
        push(site, a.password, pathlib.Path(a.file) if a.file else LOCAL_DB)
    elif a.action == "pull":
        pull(site, a.password, pathlib.Path(a.file) if a.file else ROOT / "data" / "osa_scout.pulled.db")
    elif a.action == "push-osm":
        push_osm(site, a.password)
    elif a.action == "build-pack":
        build(session(site, a.password), site)
    elif a.action == "crawl":
        crawl(session(site, a.password), site)
    elif a.action == "crawl-status":
        crawl_status(session(site, a.password), site)
    elif a.action == "feed":
        feed(session(site, a.password), site)
    else:
        pack_status(session(site, a.password), site)
