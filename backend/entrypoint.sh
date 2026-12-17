#!/bin/sh
# Builds the data pack on the volume the first time, then serves the API.
set -e
export OSA_DATA_DIR="${OSA_DATA_DIR:-/data}"
mkdir -p "$OSA_DATA_DIR/logs"
if [ ! -f "$OSA_DATA_DIR/manifest.json" ]; then
  echo "[entrypoint] no data pack at $OSA_DATA_DIR, building (one-time, ~130 MB)"
  python -m osa.data_pack || echo "[entrypoint] data pack build failed; the API will start with partial coverage, re-run: python -m osa.data_pack"
fi
# Railway's private network is IPv6-only. An empty host makes uvicorn open one socket per address family
# (IPv4 and IPv6); "::" alone would be IPv6-only because asyncio sets IPV6_V6ONLY. Fall back to IPv4 when
# the kernel has no IPv6 at all. (/proc files report size 0, so test the content rather than -s.)
HOST="0.0.0.0"
if [ -e /proc/net/if_inet6 ] && [ -n "$(cat /proc/net/if_inet6 2>/dev/null)" ]; then HOST=""; fi
echo "[entrypoint] listening on ${HOST:-all interfaces, IPv4+IPv6}:${PORT:-8000}"
exec uvicorn osa.api:app --host "$HOST" --port "${PORT:-8000}" --workers 1
