"""Small geographic helpers (haversine + local planar projection)."""
import math

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEG_LAT = 69.0


def haversine_miles(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def miles_per_deg_lon(lat):
    return MILES_PER_DEG_LAT * max(math.cos(math.radians(lat)), 0.01)


def point_to_segment_miles(plat, plon, alat, alon, blat, blon):
    """Distance (miles) from point P to segment A-B and the fraction t along AB.

    Uses a local equirectangular projection centred on A, which is accurate
    enough for the short segments of a route polyline.
    """
    kx = miles_per_deg_lon(alat)
    ax, ay = 0.0, 0.0
    bx, by = (blon - alon) * kx, (blat - alat) * MILES_PER_DEG_LAT
    px, py = (plon - alon) * kx, (plat - alat) * MILES_PER_DEG_LAT
    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0:
        t = 0.0
    else:
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy), t
