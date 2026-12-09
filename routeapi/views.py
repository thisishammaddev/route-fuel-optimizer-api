import json

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .services import routing, stations
from .services.planner import NoFeasiblePlan, plan_fuel_stops

TANK_RANGE_MILES = 500.0
MPG = 10.0
CORRIDOR_MILES = 25.0


def _clean_stop(stop):
    return {
        "name": stop["name"],
        "address": stop["address"],
        "city": stop["city"],
        "state": stop["state"],
        "price_per_gallon": stop["price"],
        "lat": stop["lat"],
        "lon": stop["lon"],
        "route_mile": stop["route_mile"],
        "off_route_miles": stop.get("off_route_miles"),
        "gallons_bought": stop["gallons_bought"],
        "cost": stop["cost"],
        "cumulative_cost": stop["cumulative_cost"],
    }


_trip_cache = {}


def compute_trip(start, finish):
    """Full pipeline: 1 routing call -> corridor stations -> optimal stops."""
    cache_key = (start.strip().lower(), finish.strip().lower())
    if cache_key in _trip_cache:
        return _trip_cache[cache_key]
    result = _compute_trip(start, finish)
    _trip_cache[cache_key] = result
    return result


def _compute_trip(start, finish):
    route = routing.get_route(start, finish)
    total_miles = route["distance_miles"]

    stops = None
    corridor = CORRIDOR_MILES
    for corridor in (CORRIDOR_MILES, 50.0):  # widen only if no feasible plan
        along = stations.stations_along_route(route["coordinates"], total_miles, corridor)
        try:
            stops = plan_fuel_stops(total_miles, along, TANK_RANGE_MILES, MPG)
            break
        except NoFeasiblePlan:
            continue
    if stops is None:
        raise NoFeasiblePlan("No feasible fuel plan: a stretch of this route "
                             "has no fuel station within reach of the tank range.")

    total_cost = round(sum(s["cost"] for s in stops), 2)
    total_gallons = round(sum(s["gallons_bought"] for s in stops), 2)
    return {
        "start": start,
        "finish": finish,
        "start_coords": route["start_coords"],
        "finish_coords": route["finish_coords"],
        "distance_miles": total_miles,
        "duration_minutes": route["duration_minutes"],
        "assumptions": {
            "vehicle_range_miles": TANK_RANGE_MILES,
            "miles_per_gallon": MPG,
            "tank_capacity_gallons": TANK_RANGE_MILES / MPG,
            "starts_with": "empty tank; first fill at the cheapest station near the start",
            "station_corridor_miles": corridor,
        },
        "fuel_stops": [_clean_stop(s) for s in stops],
        "total_gallons": total_gallons,
        "total_fuel_cost": total_cost,
        "routing_api_calls": route["routing_api_calls"],
        "stations_loaded": stations.station_count(),
        "route_geometry": {"type": "LineString", "coordinates": route["coordinates"]},
    }


@csrf_exempt
@require_http_methods(["GET", "POST"])
def route_api(request):
    if request.method == "POST":
        try:
            payload = json.loads(request.body or b"{}")
        except ValueError:
            return JsonResponse({"error": "Request body must be valid JSON."}, status=400)
        start = payload.get("start")
        finish = payload.get("finish")
    else:
        start = request.GET.get("start")
        finish = request.GET.get("finish")
    if not start or not finish:
        return JsonResponse(
            {"error": "Both 'start' and 'finish' are required, e.g. "
                      "{\"start\": \"Dallas, TX\", \"finish\": \"Chicago, IL\"}."},
            status=400,
        )
    try:
        return JsonResponse(compute_trip(start, finish))
    except routing.RoutingError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except NoFeasiblePlan as exc:
        return JsonResponse({"error": str(exc)}, status=422)


def map_page(request):
    return render(request, "map.html")
