"""Optimal fuel-stop planner (pure functions, no Django / no I/O).

Problem: drive `total_miles` along a route. The vehicle does `mpg` miles per
gallon, its tank holds `tank_range_miles / mpg` gallons, so it can never drive
more than `tank_range_miles` between fuel stops. Fuel stations sit at known
positions along the route, each with its own price per gallon. Find the
cheapest set of stops and purchase amounts.

ASSUMPTION (also in README): the vehicle starts with an EMPTY tank and fills
up at the start of the trip at the cheapest station near the start of the
route (the "first stop"). Fuel for the whole trip is therefore bought at the
returned stops, total gallons bought == total_miles / mpg, and the vehicle
arrives at the destination empty.

Algorithm: the classic greedy for the minimum-cost refuelling problem.
At the current station (price p, fuel f in tank):
  1. If the destination is within range, buy only what is needed to reach it.
  2. Else, if a cheaper station exists within range, buy only enough fuel to
     reach the FIRST such cheaper station.
  3. Else fill the tank completely and drive to the cheapest station in the
     last stretch of the tank's range (arriving there nearly empty).
The purchase amounts this greedy chooses at each stop are optimal for a
single route with a fixed tank size; rule 3 only decides WHERE the next
stop is when every reachable station is more expensive.
"""


class NoFeasiblePlan(Exception):
    """Raised when no station is reachable within the tank range."""


def plan_fuel_stops(total_miles, stations, tank_range_miles=500.0, mpg=10.0):
    """Plan optimal fuel stops.

    total_miles: float, length of the route.
    stations: list of dicts sorted by 'route_mile', each with at least
        {'route_mile': float, 'price': float} plus any passthrough fields
        (name, city, ...) which are copied into the returned stops.
    Returns: list of stop dicts: the station fields plus
        gallons_bought, cost, cumulative_cost.
    """
    tank_capacity = tank_range_miles / mpg
    candidates = [s for s in stations if 0.0 <= s["route_mile"] <= total_miles]
    if not candidates:
        raise NoFeasiblePlan("No fuel stations found along this route.")

    # First stop: cheapest station in the start area (first 50 miles). If the
    # start area has no station, fall back to the cheapest within range.
    start_area = [s for s in candidates if s["route_mile"] <= 50.0]
    pool = start_area or [s for s in candidates if s["route_mile"] <= tank_range_miles]
    if not pool:
        raise NoFeasiblePlan("No fuel station reachable from the start of the route.")
    first = min(pool, key=lambda s: (s["price"], s["route_mile"]))
    # The first station is represented by the virtual mile-0 station below;
    # drop its real entry so the plan never "stops" there twice.
    candidates = [s for s in candidates if s is not first]

    # Virtual current station at mile 0 carrying the first stop's price and
    # identity: the trip's first fill happens at that station before departure.
    current = dict(first)
    current["route_mile"] = 0.0
    current["_real_mile"] = first["route_mile"]
    stops = []
    fuel = 0.0
    cumulative = 0.0

    def buy(station, gallons):
        nonlocal cumulative
        if gallons <= 1e-9:
            return
        cost = round(gallons * station["price"], 2)
        cumulative = round(cumulative + cost, 2)
        stop = {k: v for k, v in station.items() if not k.startswith("_")}
        stop["route_mile"] = round(station.get("_real_mile", station["route_mile"]), 1)
        stop["gallons_bought"] = round(gallons, 2)
        stop["cost"] = cost
        stop["cumulative_cost"] = cumulative
        stops.append(stop)

    while True:
        pos = current["route_mile"]
        price = current["price"]
        remaining = total_miles - pos

        # Stations strictly ahead of us, within one tank range.
        ahead = [s for s in candidates if pos < s["route_mile"] <= pos + tank_range_miles]

        cheaper = next((s for s in ahead if s["price"] < price), None)
        if cheaper is not None:
            # A cheaper station is reachable: buy only enough to reach it,
            # even if the destination is also within range.
            need = (cheaper["route_mile"] - pos) / mpg - fuel
            buy(current, max(0.0, need))
            fuel = 0.0  # arrive at the cheaper station empty
            current = cheaper
            continue

        if remaining <= tank_range_miles:
            # Destination in range and nothing cheaper ahead: buy just
            # enough to arrive empty.
            buy(current, max(0.0, remaining / mpg - fuel))
            break

        if not ahead:
            raise NoFeasiblePlan(
                f"No fuel station within {tank_range_miles:.0f} miles of route mile {pos:.0f}."
            )
        # No cheaper station in range: fill the tank completely and drive to
        # the cheapest station in the LAST stretch of the tank's range (the
        # final 100 miles reachable), so the next purchase happens with a
        # near-empty tank at the best price available there. If that stretch
        # has no station, drive to the farthest station in range instead.
        buy(current, tank_capacity - fuel)
        window = [s for s in ahead
                  if s["route_mile"] >= pos + tank_range_miles - 100.0]
        if window:
            nxt = min(window, key=lambda s: (s["price"], -s["route_mile"]))
        else:
            nxt = max(ahead, key=lambda s: s["route_mile"])
        fuel = tank_capacity - (nxt["route_mile"] - pos) / mpg
        current = nxt

    return stops
