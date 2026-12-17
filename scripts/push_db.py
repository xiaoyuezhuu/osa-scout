#!/usr/bin/env python3
"""Move the Osa Scout database between this machine and the deployed site, through the site's own login.

  python scripts/push_db.py push --site https://osa.example.app --password '…'      # upload data/osa_scout.db
  python scripts/push_db.py pull --site https://osa.example.app --password '…'      # download to data/osa_scout.pulled.db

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


def session(site: str, password: str) -> urllib.request.OpenerDirector:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    req = urllib.request.Request(f"{site}/api/auth", data=json.dumps({"password": password}).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(req) as r:
        if json.load(r).get("ok") is not True:
            sys.exit("login refused")
    return opener


def push(site: str, password: str, path: pathlib.Path) -> None:
    if not path.exists():
        sys.exit(f"no database at {path}")
    opener = session(site, password)
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"osa_scout.db\"\r\n"
            f"Content-Type: {mimetypes.guess_type(str(path))[0] or 'application/octet-stream'}\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{site}/api/admin/import-db", data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
    with opener.open(req, timeout=600) as r:
        print("server:", json.load(r))


def pull(site: str, password: str, out: pathlib.Path) -> None:
    opener = session(site, password)
    with opener.open(f"{site}/api/admin/export-db", timeout=600) as r:
        out.write_bytes(r.read())
    print(f"saved {out} ({out.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["push", "pull"])
    ap.add_argument("--site", required=True, help="https://… the deployed site (web service domain)")
    ap.add_argument("--password", required=True, help="OSA_SITE_PASSWORD")
    ap.add_argument("--file", default=None, help="database path (default data/osa_scout.db, or data/osa_scout.pulled.db for pull)")
    a = ap.parse_args()
    site = a.site.rstrip("/")
    if a.action == "push":
        push(site, a.password, pathlib.Path(a.file) if a.file else LOCAL_DB)
    else:
        pull(site, a.password, pathlib.Path(a.file) if a.file else ROOT / "data" / "osa_scout.pulled.db")
