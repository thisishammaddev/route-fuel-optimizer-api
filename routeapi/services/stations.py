"""Fuel-station data: loaded once into memory, with a spatial grid index.

Station coordinates are resolved OFFLINE by scripts/build_stations.py
(the raw assessment CSV has no coordinates) into data/stations.json, which is
committed to the repo. At runtime the app only reads that file — it never
geocodes stations per request.
"""
import json
import math
import os
import threading

from django.conf import settings

from .geo import haversine_miles, point_to_segment_miles

_lock = threading.Lock()
_stations = None
_grid = None
_CELL_DEG = 0.5  # ~34 miles of latitude per cell


def _load():
    global _stations, _grid
    if _stations is not None:
        return
    with _lock:
        if _stations is not None:
            return
        path = os.path.join(settings.BASE_DIR, "data", "stations.json")
        with open(path) as fh:
            _stations = json.load(fh)
        _grid = {}
        for idx, st in enumerate(_stations):
            key = (math.floor(st["lat"] / _CELL_DEG), math.floor(st["lon"] / _CELL_DEG))
            _grid.setdefault(key, []).append(idx)


def station_count():
    _load()
    return len(_stations)


def _candidates_near(lat, lon, radius_miles):
    """Yield station dicts within roughly radius_miles of a point (grid lookup)."""
    dlat = radius_miles / 69.0 + _CELL_DEG
    dlon = radius_miles / max(69.0 * math.cos(math.radians(lat)), 1.0) + _CELL_DEG
    lat_lo, lat_hi = math.floor((lat - dlat) / _CELL_DEG), math.floor((lat + dlat) / _CELL_DEG)
    lon_lo, lon_hi = math.floor((lon - dlon) / _CELL_DEG), math.floor((lon + dlon) / _CELL_DEG)
    seen = set()
    for la in range(lat_lo, lat_hi + 1):
        for lo in range(lon_lo, lon_hi + 1):
            for idx in _grid.get((la, lo), ()):  # pragma: no branch
                if idx not in seen:
                    seen.add(idx)
                    yield _stations[idx]


def stations_along_route(coordinates, total_miles, corridor_miles=25.0):
    """Project corridor stations onto the route polyline.

    coordinates: list of [lon, lat] (GeoJSON order) from the routing engine.
    Returns station dicts augmented with 'route_mile' (distance along the
    route of the closest point) and 'off_route_miles', sorted by route_mile.
    Distances are scaled so the geometry length matches total_miles (the
    routing engine's authoritative distance).
    """
    _load()
    pts = [(lat, lon) for lon, lat in coordinates]
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + haversine_miles(*pts[i - 1], *pts[i]))
    geom_total = cum[-1] or 1.0
    scale = total_miles / geom_total

    best = {}  # id(station) -> (off_route_miles, route_mile, station)
    for i in range(len(pts) - 1):
        alat, alon = pts[i]
        blat, blon = pts[i + 1]
        seg_len = cum[i + 1] - cum[i]
        mid_lat, mid_lon = (alat + blat) / 2, (alon + blon) / 2
        radius = corridor_miles + seg_len / 2 + 5
        for st in _candidates_near(mid_lat, mid_lon, radius):
            dist, t = point_to_segment_miles(st["lat"], st["lon"], alat, alon, blat, blon)
            if dist > corridor_miles:
                continue
            route_mile = (cum[i] + t * seg_len) * scale
            key = id(st)
            if key not in best or dist < best[key][0]:
                best[key] = (dist, route_mile, st)

    out = []
    for dist, route_mile, st in best.values():
        s = dict(st)
        s["route_mile"] = round(route_mile, 2)
        s["off_route_miles"] = round(dist, 1)
        out.append(s)
    out.sort(key=lambda s: s["route_mile"])
    return out
