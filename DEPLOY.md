# Deploying Osa Scout on Railway

Two services from this one repository, one volume, five variables. About $5–10 a month.

```
Railway project
├── api   (root: backend/,  Dockerfile)  ── volume mounted at /data  (data pack, osa_scout.db, logs)
└── web   (root: frontend/, Dockerfile)  ── public URL, password-gated, proxies /api/* to api over the private network
```

The site never exposes the API: the browser talks to `web`, and `web`'s server adds the `X-Osa-Key`
header when forwarding to `api` at `http://api.railway.internal:8000`. Scheduling (nightly crawl,
Monday feed) runs inside the `api` service when `OSA_SCHEDULE=1`, so no cron service is needed.

## 1. Push the repo

```bash
cd /Users/xiaoyue/repos/osa-scout
git add -A && git commit -m "Osa Scout" && gh repo create osa-scout --private --source=. --push   # or push to an existing remote
```

## 2. Create the project and the `api` service

In Railway: **New Project → Deploy from GitHub repo → osa-scout**.

On the first service: **Settings → Source → Root Directory** = `backend`, service name `api`.

**Settings → Networking**: no public domain needed. Note the private hostname (`api.railway.internal`).

**Settings → Volumes → Add volume**, mount path `/data` (5 GB is plenty).

**Variables**:

| name | value |
|---|---|
| `OSA_DATA_DIR` | `/data` |
| `OSA_API_KEY` | a long random string, e.g. `openssl rand -hex 32` |
| `OSA_SCHEDULE` | `1` |
| `OSA_ALLOWED_ORIGINS` | `https://<your-web-domain>` (set after step 3) |
| `TZ` | `America/Costa_Rica` |
| `PORT` | `8000` |

First boot builds the data pack onto the volume (about 130 MB from AWS, JRC, NASA, GEM, Geofabrik,
CNE), which takes 3–8 minutes; the health check allows 15. Watch **Deployments → Logs** for
`[data-pack] complete`.

## 3. Create the `web` service

**+ New → GitHub repo → same repo**, **Root Directory** = `frontend`, name `web`.

**Settings → Networking → Generate domain** (or add your own).

**Variables**:

| name | value |
|---|---|
| `OSA_API_URL` | `http://api.railway.internal:8000` |
| `OSA_API_KEY` | same string as on `api` |
| `OSA_SITE_PASSWORD` | the password you will type to enter the site |
| `OSA_SESSION_SECRET` | another random string (`openssl rand -hex 32`) |
| `ENABLE_ALPINE_PRIVATE_NETWORKING` | `true` (the web image is Alpine; without this `api.railway.internal` fails to resolve) |

Then go back to `api` and set `OSA_ALLOWED_ORIGINS` to the web domain. Redeploy both.

Open the domain: you get the password screen, then the map. Shared parcel links
(`https://<domain>/parcels/7`) work for anyone who has the password.

## 4. Bring your current data up (optional but recommended)

The volume starts with the data pack only: listings fill in at the next 03:30 crawl and your
collection would be empty. One command carries your local database (parcels, listings, feed
settings and editions) to the server through the site's own login:

```bash
python scripts/push_db.py push --site https://<your-web-domain> --password '<OSA_SITE_PASSWORD>'
```

The server keeps the previous file as `osa_scout.backup.<timestamp>.db` on the volume. The reverse
direction is your backup:

```bash
python scripts/push_db.py pull --site https://<your-web-domain> --password '<OSA_SITE_PASSWORD>'
# → data/osa_scout.pulled.db
```

No restart is needed in either direction. (The endpoints are `/api/admin/export-db` and
`/api/admin/import-db`, behind the same password and API key as everything else.)

## 4b. If the server could not download part of the data pack

The `api` log shows `[data-pack] … attempt n/4 failed` and the map page says the data pack is
incomplete. Downloads retry and resume on their own; if one source stays unreachable from Railway
(Geofabrik, for the OSM layers), ship the files built on your Mac instead:

```bash
python scripts/push_db.py push-osm --site https://<your-web-domain> --password '<OSA_SITE_PASSWORD>'
python scripts/push_db.py pack-status --site https://<your-web-domain> --password '<OSA_SITE_PASSWORD>'
```

`push-osm` uploads the five OSM layers (about 9 MB) and then runs the builder on the server, which
fills in anything else missing and writes the manifest. `build-pack` alone re-runs the builder.

## 5. Run things by hand (when needed)

From your Mac, through the site login (no Railway CLI needed):

```bash
python scripts/push_db.py crawl        --site https://<web-domain> --password '…'   # full listings crawl now (~1 h)
python scripts/push_db.py crawl-status --site https://<web-domain> --password '…'
python scripts/push_db.py feed         --site https://<web-domain> --password '…'   # feed edition now
```

Or with the Railway CLI on the server:

```bash
railway ssh --service api -- python -m osa.scrape          # full crawl now
railway ssh --service api -- python -m osa.feed            # feed now
railway ssh --service api -- python -m osa.data_pack --refresh   # refresh CNE + OSM layers
```

Logs: `railway logs --service api`, plus `/data/logs/*.log` on the volume.

## 6. Rehearse locally first (optional)

`docker compose up --build` at the repo root builds both images exactly as Railway does and serves the
site at http://localhost:3000 (password `osa-local`, see `docker-compose.yml`). The first start
downloads the data pack into a Docker volume. `docker compose down -v` removes it again.

## 7. Local development is unchanged

With no variables set there is no password gate, the proxy targets `http://127.0.0.1:8000`, and the
API accepts unauthenticated calls. The two launchd agents on this Mac keep running too; disable them
once the server is doing the work:

```bash
launchctl bootout gui/$(id -u)/com.osascout.scrape
launchctl bootout gui/$(id -u)/com.osascout.feed
```

## What to expect

- The `api` image is about 1 GB (rasterio, GDAL wheels); build takes a few minutes.
- The first crawl on the server takes about an hour and runs at 03:30 Costa Rica time.
- SoilGrids, Open-Meteo, USGS and Nominatim are called live from the server; they are keyless and
  rate-limited, same as locally.
- Railway's private network is IPv6-only. The `api` container opens IPv4 and IPv6 sockets (uvicorn
  with an empty host; `::` alone would be IPv6-only) and `web` listens on `::` (dual-stack in Node), so
  `http://api.railway.internal:8000` works out of the box. Verified on an IPv6 Docker network. If you
  ever give `api` a public domain, keep `OSA_API_KEY` set.
