"""Parcel rating out of 10: land (the risk reading), value (price per m² against Osa raw-land benchmarks),
and listing quality (how much the listing actually tells you). Every number is explained in `notes`."""
from __future__ import annotations

from typing import Any

# $/m² bands for raw land in the region (brief: $2–10/m² raw land; lots in town and ocean-view parcels run higher)
VALUE_BANDS = [(3, 10), (6, 9), (10, 8), (20, 7), (35, 6), (60, 5), (100, 4), (200, 3), (400, 2)]


def value_score(price: float | None, area_m2: float | None, with_building: bool) -> tuple[float | None, str]:
    if not price or not area_m2:
        return None, "price or size missing, so value cannot be judged"
    ppm2 = price / area_m2
    ref = ppm2 / 3 if with_building else ppm2  # a house on the lot justifies roughly a 3x higher $/m²
    for cap, score in VALUE_BANDS:
        if ref <= cap:
            return float(score), f"${ppm2:,.1f}/m²{' with a building' if with_building else ''}; raw land in the Osa trades around $2–10/m², ocean-view and town lots higher"
    return 1.0, f"${ppm2:,.1f}/m² is far above regional raw-land prices"


def listing_score(parcel: dict[str, Any], listing: dict[str, Any] | None) -> tuple[float, list[str], list[str]]:
    pts, notes, asks = 0.0, [], []
    if parcel.get("price_usd"):
        pts += 2
    else:
        asks.append("asking price")
    if parcel.get("area_m2"):
        pts += 2
    else:
        asks.append("exact size and the plano catastrado number")
    grade = (listing or {}).get("location_grade")
    if parcel.get("polygon"):
        pts += 2; notes.append("outline known")
    elif grade == "parcel":
        pts += 1.5; notes.append("position from the listing's map marker")
    elif grade == "manual":
        pts += 1; notes.append("position set by you")
    else:
        asks.append("coordinates or corners of the lot")
    if parcel.get("listing_url"):
        pts += 1
    tenure = (listing or {}).get("tenure")
    if tenure == "titled":
        pts += 2; notes.append("listing says titled; confirm the folio real")
    elif tenure in ("concession", "mixed"):
        pts += 0.5; notes.append("listing mentions concession or maritime zone")
        asks.append("whether any part is concession land")
    else:
        asks.append("whether the land is titled (folio real) and the title history")
    if (listing or {}).get("image"):
        pts += 0.5
    if len((listing or {}).get("description") or "") > 400 or len(parcel.get("notes") or "") > 120:
        pts += 0.5
    return min(10.0, pts), notes, asks


def rate(parcel: dict[str, Any], listing: dict[str, Any] | None = None) -> dict[str, Any]:
    risk = parcel.get("risk") or {}
    overall = risk.get("overall") or {}
    land = round(overall["score"] / 10, 1) if overall.get("score") is not None else None
    land_note = f"risk reading {overall.get('score')}/100" + (f", red: {', '.join(overall['red'])}" if overall.get("red") else "") if land is not None else "no reading yet"
    with_building = (listing or {}).get("kind") == "land+building"
    value, value_note = value_score(parcel.get("price_usd"), parcel.get("area_m2"), with_building)
    lq, lq_notes, asks = listing_score(parcel, listing)
    cats = risk.get("categories") or {}
    if cats.get("access", {}).get("level") == "none":
        asks.append("road access and surface in the wet season")
    if cats.get("soil", {}).get("level") == "none":
        asks.append("a percolation or soil test")
    if (listing or {}).get("location_grade") == "locality" and not parcel.get("polygon"):
        asks.append("a site visit before trusting slope and flood figures")
    parts = [(land, 0.5), (value, 0.3), (lq, 0.2)]
    avail = [(s, w) for s, w in parts if s is not None]
    total = round(sum(s * w for s, w in avail) / sum(w for _, w in avail), 1) if avail else None
    return {"overall": total, "land": land, "value": value, "listing": lq,
            "notes": {"land": land_note, "value": value_note, "listing": "; ".join(lq_notes) or "basic facts only"},
            "asks": asks[:5], "weights": {"land": 0.5, "value": 0.3, "listing": 0.2}}
