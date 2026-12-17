"""Risk assessment for a point (and optionally a drawn polygon) in the Osa / Golfito region.

Every number comes from a named source in the data pack or a keyless live API. Where a source
is missing the category is reported as `none` (no data), never guessed.
"""
from __future__ import annotations

import unicodedata
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from shapely.geometry import Point, shape

from . import config as C
from . import geo, live

G, A, R, NONE = "green", "amber", "red", "none"


def _strip(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s or "") if unicodedata.category(ch) != "Mn").lower()


def _cat(level: str, headline: str, reasons: list[str], **data) -> dict[str, Any]:
    return {"level": level, "headline": headline, "reasons": reasons, "data": data}


# ------------------------------------------------------------------ categories
def outline_terrain(samples: list[tuple[float, float]], centre: dict | None) -> dict | None:
    """Terrain summary across an outline: centroid landform, elevation range, mean and steepest slope."""
    ts = [t for t in (geo.terrain(la, lo) for la, lo in samples) if t]
    if not ts or not centre:
        return centre
    zs = [t["elevation_m"] for t in ts]
    sl = [t["slope_pct"] for t in ts]
    out = dict(centre)
    out.update({
        "elevation_m": round(sum(zs) / len(zs), 1), "elevation_min_m": round(min(zs), 1), "elevation_max_m": round(max(zs), 1),
        "slope_pct": round(max(sl), 1), "slope_mean_pct": round(sum(sl) / len(sl), 1),
        "slope_deg": round(max(t["slope_deg"] for t in ts), 1), "samples": len(ts),
        "source": centre["source"] + f"; {len(ts)} sample points across the outline (slope = steepest sample)",
    })
    return out


def elevation_cat(t: dict | None) -> dict[str, Any]:
    if not t:
        return _cat(NONE, "No DEM coverage", [])
    z = t["elevation_m"]
    if z < 15:
        lvl, why = R, "Below 15 m: coastal plain / floodplain territory"
    elif z < 150:
        lvl, why = A, "Below the 200 m target band"
    elif z <= 450:
        lvl, why = G, "Inside the 200-400 m sweet spot" if 200 <= z <= 400 else "Close to the 200-400 m target band"
    elif z <= 800:
        lvl, why = A, "Above the target band: cooler, wetter, steeper access"
    else:
        lvl, why = A, "High elevation: cloud forest conditions and access"
    head = f"{t['elevation_min_m']:.0f}–{t['elevation_max_m']:.0f} m above sea level" if "elevation_min_m" in t else f"{z:.0f} m above sea level"
    if "elevation_min_m" in t:
        why = f"Mean {z:.0f} m: " + why[0].lower() + why[1:]
    return _cat(lvl, head, [why], **t)


def slope_cat(t: dict | None) -> dict[str, Any]:
    if not t:
        return _cat(NONE, "No DEM coverage", [])
    s = t["slope_pct"]
    reasons = []
    if s > 30:
        lvl = R
        reasons.append(f"{s:.0f}% slope is steep: landslide-prone and costly to build on")
    elif s > 15:
        lvl = A
        reasons.append(f"{s:.0f}% slope is above the 15% comfort limit")
    elif s >= 3:
        lvl = G
        reasons.append(f"{s:.0f}% slope drains well without being steep")
    else:
        lvl = A
        reasons.append(f"{s:.0f}% slope is nearly flat: check that it is not a floodplain")
    if "slope_mean_pct" in t:
        reasons[-1] = reasons[-1].replace(f"{s:.0f}% slope", f"{s:.0f}% at the steepest sample (mean {t['slope_mean_pct']:.0f}%)")
    lf = t["landform"]
    if lf.startswith("ridge"):
        reasons.append("Convex / ridge position sheds water (TPI %+.0f m)" % t["tpi_m"])
    elif lf.startswith("valley"):
        reasons.append("Concave / bowl position collects water and debris (TPI %+.0f m)" % t["tpi_m"])
        lvl = R if lvl == A else (A if lvl == G else lvl)
    return _cat(lvl, f"{s:.0f}% slope, {lf}", reasons, slope_pct=s, slope_deg=t["slope_deg"], aspect_deg=t["aspect_deg"],
                landform=lf, tpi_m=t["tpi_m"], local_relief_m=t["local_relief_m"], source=t["source"])


def flood_cat(lat: float, lon: float, p, z: float | None, samples: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    reasons, data, flags = [], {}, {"red": 0, "amber": 0}
    ww = geo.layer("osm_waterways")
    if ww.available and len(ww):
        d, props, npnt = ww.nearest(p)  # type: ignore[misc]
        name = props.get("name") or f"unnamed {props.get('waterway')}"
        data["nearest_waterway"] = {"name": name, "type": props.get("waterway"), "distance_m": round(d)}
        # height above the nearest mapped channel
        wp = geo.to_wgs(npnt)
        zc = geo.elevation_at(wp.y, wp.x)
        if z is not None and zc is not None:
            hand = round(z - zc, 1)
            data["height_above_channel_m"] = hand
        else:
            hand = None
        if d < 100:
            flags["red"] += 1
            reasons.append(f"{name} is only {d:.0f} m away")
        elif d < 300:
            flags["amber"] += 1
            reasons.append(f"{name} is {d:.0f} m away, under the 300 m target")
        else:
            reasons.append(f"Nearest mapped channel ({name}) is {d:.0f} m away")
        if hand is not None:
            if hand < 3 and d < 600:
                flags["red"] += 1
                reasons.append("At or below the level of that channel" if hand <= 0 else f"Only {hand:.0f} m above that channel")
            elif hand < 8 and d < 600:
                flags["amber"] += 1
                reasons.append(f"{hand:.0f} m above that channel")
            elif d < 600:
                reasons.append(f"{hand:.0f} m above that channel")
        data["waterway_source"] = "OpenStreetMap waterways (Geofabrik extract); rural coverage is incomplete"
    else:
        data["nearest_waterway"] = None

    cne_hits = []
    for key, label in (("cne_flood_potential", "CNE flood-potential area"),
                       ("cne_coastal_flood", "CNE coastal floodable area"),
                       ("cne_flood_tr25", "CNE 25-year flood zone"),
                       ("cne_flood_tr50", "CNE 50-year flood zone"),
                       ("cne_flood_tr100", "CNE 100-year flood zone")):
        lyr = geo.layer(key)
        if not lyr.available:
            continue
        hits = lyr.containing(p)
        if hits:
            h = hits[0]
            extra = f" (class {h.get('gridcode')})" if h.get("gridcode") is not None else ""
            cne_hits.append(label + extra)
    data["cne_zones"] = cne_hits
    if cne_hits:
        flags["red"] += 1
        reasons.append("Inside official CNE flood mapping: " + "; ".join(cne_hits))
    else:
        near = []
        for key, label in (("cne_flood_potential", "CNE flood-potential area"), ("cne_flood_tr50", "CNE 50-year zone")):
            lyr = geo.layer(key)
            if lyr.available and len(lyr):
                d, _, _ = lyr.nearest(p)  # type: ignore[misc]
                near.append((d, label))
        if near:
            d, label = min(near)
            data["nearest_cne_flood_zone_m"] = round(d)
            if d < 250:
                flags["amber"] += 1
                reasons.append(f"{label} begins {d:.0f} m away")

    pts = samples or [(lat, lon)]
    g100 = _worst("glofas_rp100_class", pts)
    g10 = _worst("glofas_rp10_class", pts)
    gd = _worst("glofas_rp100_depth", pts)
    data["glofas"] = {"rp10_class": g10, "rp100_class": g100, "rp100_depth_m": round(gd, 2) if gd is not None else None,
                      "source": "JRC GloFAS v2.1.2 (90 m); only rivers with >~5,000 km2 upstream are modelled"}
    if g100 is not None and g100 >= 2:
        flags["red"] += 1
        reasons.append(f"GloFAS 100-year model floods this cell to {gd:.1f} m")
    elif g100 is not None and g100 >= 1:
        flags["amber"] += 1
        reasons.append("GloFAS 100-year model shows shallow flooding here")

    if not ww.available and g100 is None and not any(geo.layer(k).available for k in ("cne_flood_potential",)):
        return _cat(NONE, "No flood data loaded", [], **data)
    lvl = R if flags["red"] else (A if flags["amber"] else G)
    head = {R: "Mapped or modelled flood exposure", A: "Close to water or flood mapping", G: "No mapped flood exposure"}[lvl]
    return _cat(lvl, head, reasons, **data)


def _worst(raster: str, pts: list[tuple[float, float]]) -> float | None:
    vals = [v for v in (geo.sample_raster(raster, la, lo) for la, lo in pts) if v is not None]
    return max(vals) if vals else None


def landslide_cat(p, t: dict | None, lat: float, lon: float, forest: dict | None, samples: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    reasons, data, flags = [], {}, {"red": 0, "amber": 0}
    s = t["slope_pct"] if t else None
    if s is not None:
        if s > 30:
            flags["red"] += 1
            reasons.append(f"{s:.0f}% slope")
        elif s > 15:
            flags["amber"] += 1
            reasons.append(f"{s:.0f}% slope")
    lh = _worst("lhasa_susceptibility", samples or [(lat, lon)])
    data["lhasa_class"] = int(lh) if lh is not None else None
    data["lhasa_source"] = "NASA LHASA global susceptibility (~1 km), classes 0-5"
    if lh is not None:
        if lh >= 4:
            (flags.__setitem__("red", flags["red"] + 1) if (s or 0) > 15 else flags.__setitem__("amber", flags["amber"] + 1))
            reasons.append(f"NASA susceptibility class {int(lh)} of 5")
        elif lh >= 3:
            flags["amber"] += 1
            reasons.append(f"NASA susceptibility class {int(lh)} of 5")
    ls = geo.layer("cne_landslides")
    if ls.available:
        inside = ls.containing(p)
        data["cne_landslide_polygon"] = bool(inside)
        if inside:
            flags["red"] += 1
            reasons.append("Inside a CNE mapped landslide area" + (f" ({inside[0].get('Name')})" if inside[0].get("Name") else ""))
        elif len(ls):
            d, _, _ = ls.nearest(p)  # type: ignore[misc]
            data["nearest_cne_landslide_m"] = round(d)
            if d < 500:
                flags["amber"] += 1
                reasons.append(f"CNE mapped landslide {d:.0f} m away")
    cr = geo.layer("cne_landslide_crowns")
    if cr.available and len(cr):
        d, props, _ = cr.nearest(p)  # type: ignore[misc]
        data["nearest_landslide_crown_m"] = round(d)
        data["nearest_landslide_crown_direction"] = props.get("Dirección")
        if d < 300:
            flags["red"] += 1
            reasons.append(f"CNE landslide crown {d:.0f} m away (moves {props.get('Dirección', '?')})")
        elif d < 1000:
            flags["amber"] += 1
            reasons.append(f"CNE landslide crown {d:.0f} m away")
    if forest and forest.get("lost_pct", 0) >= 10:
        flags["amber"] += 1
        reasons.append(f"{forest['lost_pct']}% of forest within 500 m lost since 2001: less root cohesion")
    if s is None and lh is None and not ls.available:
        return _cat(NONE, "No landslide data loaded", [], **data)
    lvl = R if flags["red"] else (A if flags["amber"] else G)
    head = {R: "Elevated landslide exposure", A: "Some landslide indicators", G: "Low landslide indicators"}[lvl]
    if lvl == G:
        reasons.append("Gentle slope, no CNE landslide mapping nearby")
    return _cat(lvl, head, reasons, **data)


def seismic_cat(p, lat: float, lon: float, soil: dict | None, z: float | None, coast_m: float | None,
                wat_m: float | None) -> dict[str, Any]:
    reasons, data, flags = [], {}, {"red": 0, "amber": 0}
    gem = geo.layer("gem_faults_region")
    if gem.available and len(gem):
        d, props, _ = gem.nearest(p)  # type: ignore[misc]
        data["nearest_active_fault"] = {"name": props.get("name"), "slip_type": props.get("slip_type"),
                                        "distance_km": round(d / 1000, 1), "source": "GEM Global Active Faults"}
        if d < 2000:
            flags["red"] += 1
            reasons.append(f"{props.get('name')} (active, {props.get('slip_type')}) is {d/1000:.1f} km away")
        elif d < 10000:
            flags["amber"] += 1
            reasons.append(f"{props.get('name')} is {d/1000:.1f} km away")
        else:
            reasons.append(f"Nearest GEM active fault ({props.get('name')}) is {d/1000:.0f} km away")
    cf = geo.layer("cne_faults")
    if cf.available and len(cf):
        d, props, _ = cf.nearest(p)  # type: ignore[misc]
        data["nearest_cne_fault"] = {"type": props.get("Tipo_falla"), "distance_km": round(d / 1000, 2)}
        quaternary = "cuaternario" in _strip(props.get("Tipo_falla", ""))
        if quaternary and d < 1000:
            flags["red"] += 1
            reasons.append(f"CNE Quaternary fault {d:.0f} m away")
        elif quaternary and d < 3000:
            flags["amber"] += 1
            reasons.append(f"CNE Quaternary fault {d/1000:.1f} km away")
        elif d < 500:
            flags["amber"] += 1
            reasons.append(f"CNE mapped fault ({props.get('Tipo_falla')}) {d:.0f} m away")
    us = live.usgs(lat, lon)
    data["usgs"] = us
    if us and not us.get("error"):
        reasons.append(f"{us['m5_since_2000']} quakes M5+ within 100 km since 2000 (region-wide high seismicity)")
    # liquefaction proxy
    liq = []
    if soil and soil.get("sand") is not None and soil["sand"] >= 50:
        liq.append(f"sandy soil ({soil['sand']}% sand)")
    if z is not None and z < 10:
        liq.append(f"low elevation ({z:.0f} m)")
    if (coast_m is not None and coast_m < 1000) or (wat_m is not None and wat_m < 200):
        liq.append("near water table (coast or channel)")
    data["liquefaction_indicators"] = liq
    if len(liq) >= 2:
        flags["amber"] += 1
        reasons.append("Liquefaction / amplification indicators: " + ", ".join(liq))
    if not gem.available and not cf.available:
        return _cat(NONE, "No fault data loaded", [], **data)
    lvl = R if flags["red"] else (A if flags["amber"] else G)
    head = {R: "On or beside a mapped fault", A: "Fault or soft-ground indicators nearby", G: "No fault within 10 km"}[lvl]
    return _cat(lvl, head, reasons, **data)


def soil_cat(soil: dict | None) -> dict[str, Any]:
    if not soil or soil.get("error"):
        return _cat(NONE, "Still waiting for SoilGrids" if soil and soil.get("timeout") else "SoilGrids unavailable",
                    [soil.get("error", "")] if soil else [], pending=bool(soil and soil.get("timeout")))
    clay, sand = soil.get("clay"), soil.get("sand")
    reasons = []
    if clay is None:
        return _cat(NONE, "SoilGrids has no values here (masked cell: water, urban or beach)", [], **soil)
    if clay >= 40:
        lvl = R
        reasons.append(f"{clay}% clay: poorly drained, shrink-swell and slope-creep risk")
    elif clay >= 30:
        lvl = A
        reasons.append(f"{clay}% clay: moderate drainage, check percolation on site")
    else:
        lvl = G
        reasons.append(f"{clay}% clay: likely well drained")
    if sand is not None and sand >= 60:
        lvl = A if lvl == G else lvl
        reasons.append(f"{sand}% sand: loose, liquefiable if saturated")
    if soil.get("wrb_class"):
        reasons.append(f"Most probable WRB group: {soil['wrb_class']}")
    return _cat(lvl, f"{clay}% clay, {sand}% sand (0-30 cm)", reasons, **soil)


def forest_cat(f: dict | None) -> dict[str, Any]:
    if not f:
        return _cat(NONE, "No forest-change data loaded", [])
    pct = f["lost_pct"]
    if pct >= 10:
        lvl, why = R, f"{pct}% of tree cover within 500 m cleared since 2001"
    elif pct >= 2:
        lvl, why = A, f"{pct}% of tree cover within 500 m cleared since 2001"
    else:
        lvl, why = G, f"Only {pct}% cleared within 500 m since 2001: stable canopy"
    reasons = [why]
    if f.get("last_loss_year"):
        reasons.append(f"Most recent clearing: {f['last_loss_year']}")
    return _cat(lvl, f"{pct}% canopy loss nearby", reasons, **f)


def protected_cat(p) -> dict[str, Any]:
    pa = geo.layer("osm_protected_areas")
    if not pa.available or not len(pa):
        return _cat(NONE, "No protected-area layer loaded", [])
    inside = pa.containing(p)
    if inside:
        names = ", ".join(x.get("name") or "unnamed" for x in inside)
        how = "Overlaps" if p.geom_type != "Point" else "Inside"
        return _cat(R, f"{how} {names}", [f"{how} a SINAC / protected boundary (per OSM); title and build rights heavily restricted"],
                    inside=[x.get("name") for x in inside], source="OpenStreetMap protected_area boundaries; confirm with SINAC")
    d, props, _ = pa.nearest(p)  # type: ignore[misc]
    name = props.get("name") or "unnamed protected area"
    if d < 500:
        return _cat(A, f"{d:.0f} m from {name}", ["Inside a likely buffer zone; expect SINAC review for any build"],
                    nearest=name, distance_m=round(d))
    return _cat(G, f"{d/1000:.1f} km from {name}", ["Outside protected boundaries and buffers"], nearest=name, distance_m=round(d))


def coast_cat(p, z: float | None) -> tuple[dict[str, Any], float | None]:
    cl = geo.layer("osm_coastline")
    if not cl.available or not len(cl):
        return _cat(NONE, "No coastline layer loaded", []), None
    d, _, _ = cl.nearest(p)  # type: ignore[misc]
    reasons = []
    if d < 200:
        lvl = R
        reasons.append(f"{d:.0f} m from the high-tide line: inside the 200 m Zona Marítimo Terrestre (concession, not title)")
    elif d < 1000 and (z is None or z < 10):
        lvl = A
        reasons.append(f"{d:.0f} m from the coast and under 10 m elevation: tsunami and storm-surge exposure")
    elif d < 1000:
        lvl = G
        reasons.append(f"{d:.0f} m from the coast but {z:.0f} m up")
    else:
        lvl = G
        reasons.append(f"{d/1000:.1f} km from the coast")
    return _cat(lvl, f"{d:.0f} m to coastline" if d < 2000 else f"{d/1000:.1f} km to coastline", reasons,
                distance_m=round(d), source="OpenStreetMap coastline; ZMT is measured from mean high tide by IGN"), d


def _road_label(props: dict) -> str:
    bits = [props.get("ref"), props.get("name")]
    hw = props.get("highway", "road")
    base = " ".join(b for b in bits if b) or f"unnamed {hw}"
    surf = props.get("surface")
    return f"{base} ({hw}{', ' + surf if surf else ''})"


def access_cat(p) -> dict[str, Any]:
    roads = geo.layer("osm_roads")
    if not roads.available or not len(roads):
        return _cat(NONE, "No road layer loaded", [])
    reasons, data = [], {}
    main = geo.sublayer("osm_roads", "main", True)
    drivable = geo.sublayer("osm_roads", "drivable", True)
    paved = geo.sublayer("osm_roads", "paved", True)
    dm, pm, _ = main.nearest(p) if len(main) else (None, None, None)  # type: ignore[misc]
    dd, pd_, _ = drivable.nearest(p) if len(drivable) else (None, None, None)  # type: ignore[misc]
    dp, pp, _ = paved.nearest(p) if len(paved) else (None, None, None)  # type: ignore[misc]
    if dm is not None:
        data["main_road"] = {"label": _road_label(pm), "distance_m": round(dm)}
    if dd is not None:
        data["drivable_road"] = {"label": _road_label(pd_), "distance_m": round(dd)}
    if dp is not None:
        data["paved_road"] = {"label": _road_label(pp), "distance_m": round(dp)}
    # nearest settlements for the "how far from civilisation" question
    places = geo.layer("osm_places")
    if places.available and len(places):
        for key, kinds in (("nearest_settlement", ("hamlet", "village", "town", "city")), ("nearest_village", ("village", "town", "city")), ("nearest_town", ("town", "city"))):
            cands = [(g.distance(p), f["properties"]) for g, f in zip(places.geoms, places.features) if f["properties"].get("place") in kinds]
            if cands:
                d, pr = min(cands, key=lambda t: t[0])
                data[key] = {"name": pr.get("name"), "place": pr.get("place"), "distance_km": round(d / 1000, 1)}
    # scoring
    main_km = dm / 1000 if dm is not None else None
    if dd is not None and dd <= 300 and main_km is not None and main_km <= 2:
        lvl = G
        if dd == 0 and p.geom_type != "Point":
            reasons.append(f"A road ({data['drivable_road']['label']}) runs through or along the outline; main road ({data['main_road']['label']}) {main_km:.1f} km")
        else:
            reasons.append(f"Drivable road {dd:.0f} m away; main road ({data['main_road']['label']}) {main_km:.1f} km")
    elif dd is not None and dd <= 1000 and main_km is not None and main_km <= 5:
        lvl = A
        reasons.append(f"Nearest drivable road {dd:.0f} m away; main road {main_km:.1f} km: workable but not convenient")
    elif dd is not None and dd <= 1000:
        lvl = A
        reasons.append(f"Drivable road {dd:.0f} m away but the nearest main road is {main_km:.1f} km" if main_km is not None else f"Drivable road {dd:.0f} m away; no main road mapped nearby")
    else:
        lvl = R
        reasons.append(f"No drivable road within 1 km (nearest {dd:.0f} m)" if dd is not None else "No drivable road mapped")
    if dp is not None:
        reasons.append(f"Nearest paved surface: {data['paved_road']['label']} at {dp/1000:.1f} km" if dp > 1000 else f"Paved road {dp:.0f} m away")
    if pd_ is not None and pd_.get("paved") is None and dd is not None and dd <= 1000 and (dp is None or dp > 300):
        reasons.append("Surface of the nearest road is not tagged in OSM: check it in the dry and wet season")
    if data.get("nearest_settlement"):
        parts = [f"Nearest settlement: {data['nearest_settlement']['name']} {data['nearest_settlement']['distance_km']} km"]
        if data.get("nearest_town") and data["nearest_town"]["name"] != data["nearest_settlement"]["name"]:
            parts.append(f"nearest town: {data['nearest_town']['name']} {data['nearest_town']['distance_km']} km")
        reasons.append("; ".join(parts))
    data["source"] = "OpenStreetMap highways and place nodes (Geofabrik extract); surface tags are incomplete"
    head = {G: "Close to a main road", A: "Reachable, check the last stretch", R: "Remote: no road within 1 km"}[lvl]
    return _cat(lvl, head, reasons, **data)


def named_zone_flags(place: dict | None) -> list[dict[str, str]]:
    if not place or place.get("error"):
        return []
    # Match only settlement-level names. Canton/district names (e.g. the whole canton of Puerto Jiménez)
    # would flag every parcel in the canton, which is not what the CNE lists mean.
    names = list(place.get("local_names") or [place.get("locality")])
    canton = _strip(f"{place.get('district') or ''} {place.get('canton') or ''}")
    out, seen = [], set()
    for cat, zones in C.CNE_NAMED_ZONES.items():
        # The CNE lists are per canton; a Pavón in Golfito is not the Pavón on the Osa list.
        if cat.startswith("osa_") and ("golfito" in canton or "jimenez" in canton):
            continue
        if cat.startswith("golfito_") and ("osa" in canton.split() or canton.strip() == "osa"):
            continue
        for zname in zones:
            for n in names:
                if n and _strip(zname) in _strip(n) and (zname, cat) not in seen:
                    seen.add((zname, cat))
                    out.append({"zone": zname, "category": cat, "matched": n})
    return out


# ------------------------------------------------------------------ composite
# Weight 0 = shown as a metric but excluded from the overall level and score (owner's call: forest cover).
WEIGHTS = {"flood": 3, "landslide": 3, "slope": 2, "elevation": 1, "seismic": 2, "soil": 1, "forest": 0,
           "protected": 2, "coast": 2, "access": 2}


def composite(cats: dict[str, dict]) -> dict[str, Any]:
    pts, maxpts, reds, ambers = 0.0, 0.0, [], []
    for k, c in cats.items():
        w = WEIGHTS.get(k, 1)
        if c["level"] == NONE or w == 0:
            continue
        maxpts += 2 * w
        pts += {G: 2, A: 1, R: 0}[c["level"]] * w
        if c["level"] == R:
            reds.append(k)
        elif c["level"] == A:
            ambers.append(k)
    score = round(100 * pts / maxpts) if maxpts else None
    if reds:
        lvl = R
    elif len(ambers) >= 2:
        lvl = A
    elif ambers:
        lvl = A
    else:
        lvl = G
    return {"level": lvl, "score": score, "red": reds, "amber": ambers,
            "coverage": f"{int(maxpts/2)} of {sum(WEIGHTS.values())} weighted categories had data",
            "informational": [k for k, w in WEIGHTS.items() if w == 0]}


PARCEL_SCALE = ("elevation", "slope", "flood", "landslide", "soil", "coast", "protected", "forest")


def locality_scale(report: dict[str, Any], place_name: str | None, radius_m: float | None) -> dict[str, Any]:
    """A listing placed at its village, not its parcel: keep only what is honest at that scale."""
    for k in PARCEL_SCALE:
        if k in report["categories"]:
            report["categories"][k] = _cat(NONE, "Needs the exact location", [], scale="locality")
    report["categories"]["access"]["headline"] = f"Access to {place_name or 'the village'}: " + report["categories"]["access"]["headline"].lower()
    report["overall"] = composite(report["categories"])
    report["scale"] = {"grade": "locality", "place": place_name, "radius_m": radius_m,
                       "note": "Position is the settlement named in the listing, not the parcel. Seismic setting, road access, CNE named zones and climate are read at village scale; slope, flood, soil, coast and protected-area checks wait for the exact location."}
    return report


def assess(lat: float, lon: float, polygon: dict | None = None, include_climate: bool = False, quick: bool = False) -> dict[str, Any]:
    """quick=True (interactive clicks): soil capped at 12 s without the WRB class, no climate."""
    if geo.is_sea(lat, lon):
        return {"lat": lat, "lon": lon, "in_water": True}
    p = geo.point_m(lat, lon)
    samples: list[tuple[float, float]] | None = None
    poly_wgs = None
    if polygon:
        try:
            poly_wgs = shape(polygon)
            if poly_wgs.geom_type == "Polygon" and poly_wgs.is_valid and not poly_wgs.is_empty:
                p = geo.to_metric(poly_wgs)
                samples = geo.sample_points(poly_wgs)
            else:
                poly_wgs = None
        except Exception:  # noqa: BLE001
            poly_wgs = None
    in_region = C.BBOX["west"] <= lon <= C.BBOX["east"] and C.BBOX["south"] <= lat <= C.BBOX["north"]
    t = geo.terrain(lat, lon)
    if samples:
        t = outline_terrain(samples, t)
    z = t["elevation_m"] if t else None
    forest = geo.forest_loss(lat, lon)
    with ThreadPoolExecutor(max_workers=5) as ex:
        f_soil = ex.submit(live.soilgrids, lat, lon, not quick, 3 if quick else 25)
        f_place = ex.submit(live.reverse_geocode, lat, lon)
        f_usgs = ex.submit(live.usgs, lat, lon)
        f_rain = ex.submit(live.rainfall_history, lat, lon)
        f_clim = ex.submit(live.climate_projection, lat, lon) if include_climate else None
        soil, place = f_soil.result(), f_place.result()
        f_usgs.result()  # warms the cache used inside seismic_cat
        rainfall = f_rain.result()
        climate = f_clim.result() if f_clim else None
    coast, coast_m = coast_cat(p, z)
    flood = flood_cat(lat, lon, p, z, samples)
    wat_m = (flood["data"].get("nearest_waterway") or {}).get("distance_m")
    cats = {
        "elevation": elevation_cat(t),
        "slope": slope_cat(t),
        "flood": flood,
        "landslide": landslide_cat(p, t, lat, lon, forest, samples),
        "seismic": seismic_cat(p, lat, lon, soil, z, coast_m, wat_m),
        "soil": soil_cat(soil),
        "forest": forest_cat(forest),
        "protected": protected_cat(p),
        "coast": coast,
        "access": access_cat(p),
    }
    out: dict[str, Any] = {
        "lat": lat, "lon": lon, "in_region": in_region, "place": place,
        "named_zone_flags": named_zone_flags(place),
        "categories": cats, "overall": composite(cats),
        "rainfall": rainfall,
    }
    cyc = geo.layer("cne_cyclone_bands")
    if cyc.available:
        hits = cyc.containing(p)
        out["cyclone_band"] = hits[0] if hits else None
    if include_climate:
        out["climate"] = climate
    if poly_wgs is not None:
        out["polygon"] = {"area_m2": round(p.area), "area_ha": round(p.area / 10_000, 2), "perimeter_m": round(p.length),
                          "corners": [[round(y, 5), round(x, 5)] for x, y in list(poly_wgs.exterior.coords)[:-1]],
                          "bounds": [round(v, 5) for v in poly_wgs.bounds], "samples": len(samples or []),
                          "elevation_min_m": t.get("elevation_min_m") if t else None,
                          "elevation_max_m": t.get("elevation_max_m") if t else None,
                          "note": "Distances and overlaps are measured from the outline edge; rasters use the worst sample inside it."}
    elif polygon:
        out["polygon"] = {"error": "outline is not a valid polygon"}
    return out
