"""Keyless live APIs with a small TTL cache (SoilGrids, USGS, Open-Meteo, Nominatim)."""
from __future__ import annotations

import collections
import time
from typing import Any

import httpx

from . import net

from . import config as C

_cache: dict[str, tuple[float, Any]] = {}


def _cached(key: str, ttl: float, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (now, val)
    return val


def _client() -> httpx.Client:
    return net.client(timeout=40, headers={"User-Agent": C.USER_AGENT}, follow_redirects=True)


def soilgrids(lat: float, lon: float, full: bool = False, timeout: float = 12) -> dict[str, Any] | None:
    """SoilGrids 250 m cell values. The service is slow (2-30 s); interactive calls cap at `timeout`
    seconds and skip the WRB classification call, which is the slowest part. Cache key is ~100 m."""
    key = f"soil:{lat:.3f}:{lon:.3f}:{int(full)}"
    if not full:
        hit = _cache.get(f"soil:{lat:.3f}:{lon:.3f}:1")
        if hit and time.time() - hit[0] < 7 * 86400:
            return hit[1]

    def fn():
        try:
            with net.client(timeout=timeout, headers={"User-Agent": C.USER_AGENT}) as c:
                r = c.get(C.SOILGRIDS_URL, params=[
                    ("lon", lon), ("lat", lat), ("property", "clay"), ("property", "sand"), ("property", "silt"),
                    ("property", "bdod"), ("property", "soc"), ("depth", "0-5cm"), ("depth", "5-15cm"),
                    ("depth", "15-30cm"), ("value", "mean"), ("value", "uncertainty")])
                r.raise_for_status()
                layers = r.json()["properties"]["layers"]
                out: dict[str, Any] = {}
                for l in layers:
                    dfac = l["unit_measure"]["d_factor"]
                    vals = [d["values"].get("mean") for d in l["depths"]]
                    vals = [v for v in vals if v is not None]
                    if vals:
                        out[l["name"]] = round(sum(vals) / len(vals) / dfac, 1)
                        out[f"{l['name']}_unit"] = l["unit_measure"]["target_units"]
                if full:
                    try:
                        rc = c.get(C.SOILGRIDS_CLASS_URL, params={"lon": lon, "lat": lat, "number_classes": 3}, timeout=12)
                        j = rc.json()
                        out["wrb_class"] = j.get("wrb_class_name")
                        out["wrb_probabilities"] = j.get("wrb_class_probability")
                    except Exception:  # noqa: BLE001
                        pass
                out["source"] = "ISRIC SoilGrids v2.0 (250 m), mean of 0-30 cm"
                return out
        except httpx.TimeoutException:
            return {"error": "SoilGrids did not answer in time; re-assess later", "timeout": True}
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)[:200]}

    val = _cached(key, 7 * 86400, fn)
    if val and val.get("timeout"):
        _cache.pop(key, None)  # do not cache a timeout
    return val


def usgs(lat: float, lon: float, radius_km: float = 100) -> dict[str, Any] | None:
    key = f"usgs:{lat:.2f}:{lon:.2f}:{radius_km}"

    def fn():
        try:
            with _client() as c:
                base = {"format": "geojson", "latitude": lat, "longitude": lon, "maxradiuskm": radius_km}
                n5 = c.get(C.USGS_URL, params={**base, "starttime": "2000-01-01", "minmagnitude": 5}).json()
                big = c.get(C.USGS_URL, params={**base, "starttime": "1900-01-01", "minmagnitude": 6.5,
                                               "orderby": "magnitude", "limit": 5}).json()
                return {
                    "radius_km": radius_km,
                    "m5_since_2000": len(n5.get("features", [])),
                    "largest_since_1900": [
                        {"mag": f["properties"]["mag"], "year": time.strftime("%Y", time.gmtime(f["properties"]["time"] / 1000)),
                         "place": f["properties"].get("place"), "depth_km": round(f["geometry"]["coordinates"][2], 0)}
                        for f in big.get("features", [])],
                    "source": "USGS ComCat",
                }
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)[:200]}

    return _cached(key, 86400, fn)


def rainfall_history(lat: float, lon: float) -> dict[str, Any] | None:
    key = f"rain:{lat:.2f}:{lon:.2f}"  # ERA5-Land is ~9 km; 0.01 deg is plenty

    def fn():
        try:
            with _client() as c:
                r = c.get(C.OPEN_METEO_ARCHIVE, params={"latitude": lat, "longitude": lon, "start_date": "2015-01-01",
                                                      "end_date": "2024-12-31", "daily": "precipitation_sum"}, timeout=90)
                d = r.json()["daily"]
                yr: dict[int, float] = collections.defaultdict(float)
                mx, mxd = 0.0, None
                for t, v in zip(d["time"], d["precipitation_sum"]):
                    if v is None:
                        continue
                    yr[int(t[:4])] += v
                    if v > mx:
                        mx, mxd = v, t
                years = {str(y): round(v) for y, v in sorted(yr.items())}
                return {"annual_mm": years, "mean_annual_mm": round(sum(yr.values()) / len(yr)) if yr else None,
                        "max_daily_mm": round(mx, 1), "max_daily_date": mxd,
                        "source": "Open-Meteo archive (ERA5-Land, ~9 km), 2015-2024"}
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)[:200]}

    return _cached(key, 30 * 86400, fn)


CLIMATE_MODELS = ["MRI_AGCM3_2_S", "EC_Earth3P_HR", "NICAM16_8S", "CMCC_CM2_VHR4", "FGOALS_f3_H", "HiRAM_SIT_HR"]


def climate_projection(lat: float, lon: float) -> dict[str, Any] | None:
    key = f"clim:{lat:.2f}:{lon:.2f}"

    def fn():
        try:
            with _client() as c:
                r = c.get(C.OPEN_METEO_CLIMATE, params={
                    "latitude": lat, "longitude": lon, "start_date": "1991-01-01", "end_date": "2050-12-31",
                    "models": ",".join(CLIMATE_MODELS), "daily": "precipitation_sum,temperature_2m_max"}, timeout=120)
                j = r.json()
                if "daily" not in j:
                    return {"error": str(j.get("reason") or j)[:200]}
                d = j["daily"]
                t = d["time"]
                models = {}
                for m in CLIMATE_MODELS:
                    pk, tk = f"precipitation_sum_{m}", f"temperature_2m_max_{m}"
                    if pk not in d:
                        continue
                    yr: dict[int, float] = collections.defaultdict(float)
                    wet: dict[int, int] = collections.defaultdict(int)
                    tm: dict[int, list[float]] = collections.defaultdict(list)
                    for ti, pv, tv in zip(t, d[pk], d.get(tk, [None] * len(t))):
                        y = int(ti[:4])
                        if pv is not None:
                            yr[y] += pv
                            if pv >= 50:
                                wet[y] += 1
                        if tv is not None:
                            tm[y].append(tv)

                    def avg(dd, a, b):
                        v = [dd[y] for y in range(a, b + 1) if y in dd]
                        return sum(v) / len(v) if v else None

                    p0, p1 = avg(yr, 1991, 2000), avg(yr, 2041, 2050)
                    w0, w1 = avg(wet, 1991, 2000), avg(wet, 2041, 2050)
                    t0 = avg({y: sum(v) / len(v) for y, v in tm.items()}, 1991, 2000)
                    t1 = avg({y: sum(v) / len(v) for y, v in tm.items()}, 2041, 2050)
                    models[m] = {
                        "precip_1991_2000_mm": round(p0) if p0 else None,
                        "precip_2041_2050_mm": round(p1) if p1 else None,
                        "precip_change_pct": round(100 * (p1 / p0 - 1), 1) if p0 and p1 else None,
                        "days_over_50mm_1991_2000": round(w0, 1) if w0 is not None else None,
                        "days_over_50mm_2041_2050": round(w1, 1) if w1 is not None else None,
                        "tmax_change_c": round(t1 - t0, 2) if t0 is not None and t1 is not None else None,
                    }
                ch = [v["precip_change_pct"] for v in models.values() if v["precip_change_pct"] is not None]
                return {"models": models,
                        "precip_change_pct_range": [min(ch), max(ch)] if ch else None,
                        "models_wetter": sum(1 for x in ch if x > 0), "models_drier": sum(1 for x in ch if x < 0),
                        "source": "Open-Meteo Climate API (CMIP6 HighResMIP, downscaled), 1991-2000 vs 2041-2050"}
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)[:200]}

    return _cached(key, 30 * 86400, fn)


def reverse_geocode(lat: float, lon: float) -> dict[str, Any] | None:
    key = f"rev:{lat:.3f}:{lon:.3f}"

    def fn():
        try:
            with _client() as c:
                r = c.get("https://nominatim.openstreetmap.org/reverse",
                          params={"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 14})
                j = r.json()
                a = j.get("address", {})
                local_keys = ("village", "town", "hamlet", "city", "neighbourhood", "suburb", "locality", "quarter", "isolated_dwelling", "farm")
                local_names = [a[k] for k in local_keys if a.get(k)]
                admin = {a.get(k) for k in ("county", "municipality", "state_district", "state", "country", "postcode", "region")}
                first = (j.get("display_name") or "").split(",")[0].strip()
                if first and first not in local_names and first not in admin:
                    local_names.append(first)
                local_names = [n for n in local_names if n not in admin]
                return {"display_name": j.get("display_name"),
                        "locality": local_names[0] if local_names else None,
                        "local_names": local_names,
                        "district": a.get("county") or a.get("municipality"), "canton": a.get("state_district"),
                        "province": a.get("state"), "source": "Nominatim / OpenStreetMap"}
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)[:200]}

    return _cached(key, 30 * 86400, fn)


def geocode(q: str) -> list[dict[str, Any]]:
    with _client() as c:
        r = c.get(C.NOMINATIM_URL, params={"format": "jsonv2", "q": q, "limit": 5, "countrycodes": "cr",
                                           "viewbox": f"{C.BBOX['west']},{C.BBOX['north']},{C.BBOX['east']},{C.BBOX['south']}",
                                           "bounded": 0})
        return [{"name": x.get("display_name"), "lat": float(x["lat"]), "lon": float(x["lon"])} for x in r.json()]


ESRI_IMAGERY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"


def imagery_metadata(lat: float, lon: float) -> dict[str, Any] | None:
    """Capture date, resolution and provider of the Esri World Imagery tile under a point (keyless identify call)."""
    key = f"img:{lat:.4f}:{lon:.4f}"

    def fn():
        try:
            with _client() as c:
                r = c.get(ESRI_IMAGERY + "/identify", params={
                    "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "sr": 4326, "layers": "all",
                    "tolerance": 1, "mapExtent": f"{lon-0.01},{lat-0.01},{lon+0.01},{lat+0.01}",
                    "imageDisplay": "800,600,96", "returnGeometry": "false", "f": "json"})
                best = None
                for res in r.json().get("results", []):
                    a = res.get("attributes", {})
                    d = a.get("DATE (YYYYMMDD)") or a.get("SRC_DATE")
                    if d and d != "Null":
                        rec = {"date": f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else d,
                               "resolution_m": a.get("RESOLUTION (M)") or a.get("SRC_RES"),
                               "provider": a.get("SOURCE") or a.get("NICE_DESC"), "product": a.get("SOURCE_INFO") or a.get("NICE_NAME"),
                               "accuracy_m": a.get("ACCURACY (M)") or a.get("SRC_ACC")}
                        try:
                            if best is None or float(rec["resolution_m"]) < float(best["resolution_m"]):
                                best = rec
                        except (TypeError, ValueError):
                            best = best or rec
                return best or {"date": None, "note": "no high-resolution tile metadata here"}
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)[:200]}

    return _cached(key, 30 * 86400, fn)
