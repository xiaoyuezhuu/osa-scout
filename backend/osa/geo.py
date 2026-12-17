"""Lazy loaders and spatial helpers over the local data pack."""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pyproj
import rasterio
from rasterio.windows import Window
from shapely import STRtree
from shapely.geometry import Point, shape
from shapely.ops import nearest_points
from shapely.ops import transform as shp_transform

from . import config as C

_fwd = pyproj.Transformer.from_crs("EPSG:4326", C.METRIC_CRS, always_xy=True)
_to_metric = _fwd.transform
_to_wgs = pyproj.Transformer.from_crs(C.METRIC_CRS, "EPSG:4326", always_xy=True).transform


def to_metric(geom):
    return shp_transform(_to_metric, geom)


def to_wgs(geom):
    return shp_transform(_to_wgs, geom)


def point_m(lat: float, lon: float) -> Point:
    return to_metric(Point(lon, lat))


class VectorLayer:
    """GeoJSON layer with an STRtree in metric CRS for distance/containment queries."""

    def __init__(self, path: Path):
        self.path = path
        self.available = path.exists()
        self.features: list[dict[str, Any]] = []
        self.geoms: list = []
        self.tree: STRtree | None = None
        self.meta: dict[str, Any] = {}
        if not self.available:
            return
        d = json.loads(path.read_text())
        self.meta = d.get("_meta", {})
        for f in d.get("features", []):
            try:
                g = to_metric(shape(f["geometry"]))
            except Exception:  # noqa: BLE001
                continue
            if g.is_empty:
                continue
            self.features.append(f)
            self.geoms.append(g)
        if self.geoms:
            self.tree = STRtree(self.geoms)

    def __len__(self) -> int:
        return len(self.geoms)

    def nearest(self, p: Point) -> tuple[float, dict[str, Any], Any] | None:
        """(distance_m, properties, nearest point on feature in metric CRS)"""
        if not self.tree:
            return None
        i = int(self.tree.nearest(p))
        g = self.geoms[i]
        return g.distance(p), self.features[i]["properties"], nearest_points(p, g)[1]

    def within(self, p: Point, radius_m: float) -> list[tuple[float, dict[str, Any]]]:
        if not self.tree:
            return []
        idx = self.tree.query(p.buffer(radius_m), predicate="intersects")
        out = [(self.geoms[int(i)].distance(p), self.features[int(i)]["properties"]) for i in idx]
        return sorted(out, key=lambda t: t[0])

    def containing(self, g) -> list[dict[str, Any]]:
        """Features that contain a point, or that intersect a polygon (partial overlap counts)."""
        if not self.tree:
            return []
        pred = "within" if g.geom_type == "Point" else "intersects"
        idx = self.tree.query(g, predicate=pred)
        return [self.features[int(i)]["properties"] for i in idx]


def reload_layers() -> None:
    """Forget cached vector layers so files written after startup (data-pack rebuild) are picked up."""
    layer.cache_clear()
    sublayer.cache_clear()


@lru_cache(maxsize=None)
def layer(name: str) -> VectorLayer:
    return VectorLayer(C.DATA_DIR / f"{name}.geojson")


@lru_cache(maxsize=None)
def sublayer(name: str, prop: str, value) -> VectorLayer:
    """A VectorLayer restricted to features whose property equals value (e.g. main roads)."""
    base = layer(name)
    sub = VectorLayer.__new__(VectorLayer)
    sub.path, sub.available, sub.meta = base.path, base.available, base.meta
    idx = [i for i, f in enumerate(base.features) if f["properties"].get(prop) == value]
    sub.features = [base.features[i] for i in idx]
    sub.geoms = [base.geoms[i] for i in idx]
    sub.tree = STRtree(sub.geoms) if sub.geoms else None
    return sub


def raster_path(name: str) -> Path:
    return C.DATA_DIR / f"{name}.tif"


def sample_raster(name: str, lat: float, lon: float) -> float | None:
    p = raster_path(name)
    if not p.exists():
        return None
    with rasterio.open(p) as ds:
        if not (ds.bounds.left <= lon <= ds.bounds.right and ds.bounds.bottom <= lat <= ds.bounds.top):
            return None
        v = float(list(ds.sample([(lon, lat)]))[0][0])
        if ds.nodata is not None and v == ds.nodata:
            return None
        return v


def elevation_at(lat: float, lon: float) -> float | None:
    return sample_raster("dem_cop30_N08_W084", lat, lon)


def is_sea(lat: float, lon: float) -> bool:
    """Copernicus DEM holds exactly 0 over the ocean. A 0 m cell more than 40 m from the mapped
    coastline is treated as open water; mangrove and beach cells at 0 m within 40 m still count as land."""
    z = elevation_at(lat, lon)
    if z is None or z != 0.0:
        return False
    cl = layer("osm_coastline")
    if not cl.available or not len(cl):
        return True
    d, _, _ = cl.nearest(point_m(lat, lon))  # type: ignore[misc]
    return d > 40


def sample_points(polygon_wgs, max_points: int = 16) -> list[tuple[float, float]]:
    """(lat, lon) samples covering a polygon: vertices, centroid and a coarse interior grid."""
    pts = [(y, x) for x, y in list(polygon_wgs.exterior.coords)[:-1]]
    c = polygon_wgs.centroid
    pts.append((c.y, c.x))
    minx, miny, maxx, maxy = polygon_wgs.bounds
    n = 4
    for i in range(1, n):
        for j in range(1, n):
            x = minx + (maxx - minx) * i / n
            y = miny + (maxy - miny) * j / n
            if polygon_wgs.contains(Point(x, y)):
                pts.append((y, x))
    # de-duplicate and cap
    seen, out = set(), []
    for lat, lon in pts:
        k = (round(lat, 5), round(lon, 5))
        if k not in seen:
            seen.add(k)
            out.append((lat, lon))
    return out[:max_points]


def dem_window(lat: float, lon: float, half: int = 3) -> tuple[np.ndarray, float, float] | None:
    p = raster_path("dem_cop30_N08_W084")
    if not p.exists():
        return None
    with rasterio.open(p) as ds:
        if not (ds.bounds.left <= lon <= ds.bounds.right and ds.bounds.bottom <= lat <= ds.bounds.top):
            return None
        r, c = ds.index(lon, lat)
        n = 2 * half + 1
        w = ds.read(1, window=Window(c - half, r - half, n, n), boundless=True, fill_value=0).astype(float)
        dy = ds.res[1] * 111_320
        dx = ds.res[0] * 111_320 * math.cos(math.radians(lat))
        return w, dx, dy


def terrain(lat: float, lon: float) -> dict[str, Any] | None:
    """Elevation, slope, aspect and a curvature-style landform class from the 30 m DEM."""
    res = dem_window(lat, lon, half=3)
    if res is None:
        return None
    w, dx, dy = res
    a = w[2:5, 2:5]
    z = float(w[3, 3])
    gx = ((a[0, 2] + 2 * a[1, 2] + a[2, 2]) - (a[0, 0] + 2 * a[1, 0] + a[2, 0])) / (8 * dx)
    gy = ((a[2, 0] + 2 * a[2, 1] + a[2, 2]) - (a[0, 0] + 2 * a[0, 1] + a[0, 2])) / (8 * dy)
    slope_deg = math.degrees(math.atan(math.hypot(gx, gy)))
    aspect = (math.degrees(math.atan2(gy, -gx)) + 360) % 360 if slope_deg > 0.5 else None
    ring = np.concatenate([w[0, :], w[6, :], w[1:6, 0], w[1:6, 6]])
    tpi = z - float(ring.mean())
    if tpi > 4:
        landform = "ridge / convex"
    elif tpi < -4:
        landform = "valley / bowl"
    else:
        landform = "planar slope" if slope_deg >= 3 else "flat"
    return {
        "elevation_m": round(z, 1),
        "slope_deg": round(slope_deg, 1),
        "slope_pct": round(100 * math.tan(math.radians(slope_deg)), 1),
        "aspect_deg": round(aspect) if aspect is not None else None,
        "tpi_m": round(tpi, 1),
        "landform": landform,
        "local_relief_m": round(float(w.max() - w.min()), 1),
        "source": "Copernicus GLO-30 DEM (30 m); Horn slope on 3x3, TPI on 7x7",
    }


def forest_loss(lat: float, lon: float, radius_m: float = 500) -> dict[str, Any] | None:
    p = raster_path("hansen_lossyear_10N_090W")
    if not p.exists():
        return None
    with rasterio.open(p) as ds:
        if not (ds.bounds.left <= lon <= ds.bounds.right and ds.bounds.bottom <= lat <= ds.bounds.top):
            return None
        r, c = ds.index(lon, lat)
        R = max(1, int(round(radius_m / 30)))
        w = ds.read(1, window=Window(c - R, r - R, 2 * R + 1, 2 * R + 1), boundless=True, fill_value=0).astype(int)
        yy, xx = np.ogrid[-R:R + 1, -R:R + 1]
        m = (xx * xx + yy * yy) <= R * R
        vals = w[m]
        lost = vals[vals > 0]
        years = {str(2000 + int(y)): int((lost == y).sum()) for y in np.unique(lost)}
        return {
            "radius_m": radius_m,
            "pixels": int(m.sum()),
            "lost_pixels": int(len(lost)),
            "lost_pct": round(100 * len(lost) / m.sum(), 1),
            "lost_ha": round(len(lost) * 0.09, 2),
            "by_year": years,
            "last_loss_year": (2000 + int(lost.max())) if len(lost) else None,
            "source": "Hansen Global Forest Change 2024 v1.12 (30 m), loss 2001-2024",
        }


def data_pack_status() -> dict[str, Any]:
    manifest = C.DATA_DIR / "manifest.json"
    expected = ["dem_cop30_N08_W084.tif", "hansen_lossyear_10N_090W.tif", "lhasa_susceptibility.tif",
                *(f"{k}.tif" for k in C.GLOFAS_FILES), "gem_faults_region.geojson", "osm_waterways.geojson",
                "osm_protected_areas.geojson", "osm_coastline.geojson", "osm_roads.geojson", "osm_places.geojson",
                *(f"{k}.geojson" for k in C.CNE_LAYERS)]
    present = {f: (C.DATA_DIR / f).exists() for f in expected}
    return {"built": json.loads(manifest.read_text()).get("built") if manifest.exists() else None,
            "present": present, "missing": [f for f, ok in present.items() if not ok]}
