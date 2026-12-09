"""External geo services: Nominatim geocoding + OSRM routing.

Performance contract (see README):
- Exactly ONE OSRM routing call per route request.
- Geocoding results and whole routes are cached in memory, so repeat
  requests for the same start/finish pair make ZERO external calls.
- Station coordinates are never geocoded at runtime (offline build step).
"""
import threading

import requests
from django.conf import settings

_lock = threading.Lock()
_geocode_cache = {}
_route_cache = {}

_HEADERS = {"User-Agent": "route-fuel-optimizer/1.0 (Spotter backend assessment)"}


class RoutingError(Exception):
    pass


def _parse_latlon(text):
    try:
        lat, lon = (float(p.strip()) for p in text.split(",", 1))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    except (ValueError, AttributeError):
        pass
    return None


def geocode(place):
    """Resolve 'Dallas, TX' (or '32.78,-96.80') to (lat, lon). Cached."""
    key = place.strip().lower()
    with _lock:
        if key in _geocode_cache:
            return _geocode_cache[key]
    parsed = _parse_latlon(place)
    if parsed is not None:
        result = parsed
    else:
        try:
            resp = requests.get(
                settings.NOMINATIM_URL,
                params={"q": place, "format": "json", "limit": 1, "countrycodes": "us"},
                headers=_HEADERS,
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise RoutingError(f"Geocoding failed for '{place}': {exc}") from exc
        if not data:
            raise RoutingError(f"Could not find location: '{place}'")
        result = (float(data[0]["lat"]), float(data[0]["lon"]))
    with _lock:
        _geocode_cache[key] = result
    return result


def get_route(start, finish):
    """Return {'distance_miles', 'duration_minutes', 'coordinates'} for a trip.

    Makes exactly one OSRM call (cached afterwards). `coordinates` is the
    route geometry as [lon, lat] pairs (GeoJSON order).
    """
    key = (start.strip().lower(), finish.strip().lower())
    with _lock:
        if key in _route_cache:
            return _route_cache[key]
    slat, slon = geocode(start)
    flat, flon = geocode(finish)
    url = f"{settings.OSRM_URL}/route/v1/driving/{slon},{slat};{flon},{flat}"
    try:
        resp = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            headers=_HEADERS,
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise RoutingError(f"Routing failed: {exc}") from exc
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError(f"No driving route found from '{start}' to '{finish}'.")
    route = data["routes"][0]
    result = {
        "distance_miles": round(route["distance"] / 1609.344, 2),
        "duration_minutes": round(route["duration"] / 60),
        "coordinates": route["geometry"]["coordinates"],
        "start_coords": {"lat": slat, "lon": slon},
        "finish_coords": {"lat": flat, "lon": flon},
        "routing_api_calls": 1,
    }
    with _lock:
        _route_cache[key] = result
    return result
