# Route Fuel Optimizer API

A Django API that plans the **cheapest way to fuel a road trip** across the USA.

Give it a start and a finish location. It returns:

1. The **driving route** (geometry, distance, duration) — viewable on a map.
2. The **optimal fuel stops** along the route — the cheapest stations to buy
   fuel at, and how much to buy at each one.
3. The **total money spent on fuel** for the whole trip.

Built for the Spotter **Backend Django Engineer** coding assessment.

---

## Quick start

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

Then open **http://127.0.0.1:8000/** for the interactive map, or call the API:

```bash
curl -X POST http://127.0.0.1:8000/api/route/ \
  -H 'Content-Type: application/json' \
  -d '{"start": "Dallas, TX", "finish": "Chicago, IL"}'
```

No database setup or migrations are needed — station data ships as a JSON
file in the repo (see *Data* below). No API keys are needed either: routing
and geocoding use free OpenStreetMap services.

---

## API

### `POST /api/route/` (also `GET /api/route/?start=...&finish=...`)

Request body (JSON):

```json
{ "start": "Dallas, TX", "finish": "Chicago, IL" }
```

`start` / `finish` accept place names (`"Dallas, TX"`) or `"lat,lon"` pairs.
Both must be in the USA.

Sample response (trimmed):

```json
{
  "start": "Dallas, TX",
  "finish": "Chicago, IL",
  "distance_miles": 966.45,
  "duration_minutes": 1020,
  "assumptions": {
    "vehicle_range_miles": 500.0,
    "miles_per_gallon": 10.0,
    "tank_capacity_gallons": 50.0,
    "starts_with": "empty tank; first fill at the cheapest station near the start",
    "station_corridor_miles": 25.0
  },
  "fuel_stops": [
    {
      "name": "One9 #1248", "address": "I-45, EXIT 272", "city": "Wilmer",
      "state": "TX", "price_per_gallon": 2.7557, "lat": 32.59, "lon": -96.68,
      "route_mile": 0.9, "off_route_miles": 0.8,
      "gallons_bought": 50.0, "cost": 137.78, "cumulative_cost": 137.78
    },
    {
      "name": "BLU STATION- LAMAR AVE", "city": "Memphis", "state": "TN",
      "price_per_gallon": 2.969, "route_mile": 443.4,
      "gallons_bought": 14.94, "cost": 44.34, "cumulative_cost": 182.12
    },
    {
      "name": "HUCKS FOOD & FUEL #379", "city": "Marion", "state": "IL",
      "price_per_gallon": 2.929, "route_mile": 649.4,
      "gallons_bought": 31.71, "cost": 92.88, "cumulative_cost": 275.0
    }
  ],
  "total_gallons": 96.65,
  "total_fuel_cost": 275.0,
  "routing_api_calls": 1,
  "stations_loaded": 8122,
  "route_geometry": { "type": "LineString", "coordinates": [[-96.79, 32.77], "..."] }
}
```

Errors are JSON with a clear message: unknown place → `400`, no feasible
fuel plan → `422`, missing parameters → `400`.

### Map UI — `GET /`

A Leaflet/OpenStreetMap page (served by Django) with a start/finish form. It
calls the API, draws the route, marks every fuel stop, and shows the stop
table with the total cost.

---

## Assumptions

- **Vehicle range: 500 miles** per full tank, **10 MPG** → 50-gallon tank.
- **The vehicle starts with an EMPTY tank.** The first fill happens at the
  cheapest station near the start of the route, so *all* fuel used on the
  trip is bought at the returned stops: `total_gallons == distance / 10`
  exactly, and the vehicle arrives at the destination empty.
- A station counts as "on the route" if it is within a **25-mile corridor**
  of the route line (widened to 50 miles only if no feasible plan exists at
  25 — reported back in `assumptions.station_corridor_miles`).
- Prices are the `Retail Price` values from the provided CSV.

## The fuel-stop algorithm

`routeapi/services/planner.py` — the classic greedy for the minimum-cost
refuelling problem. Stations are projected onto the route (each gets a
"route mile"), then, at the current station:

1. If a **cheaper station is reachable** within the tank range, buy only
   enough fuel to reach it.
2. Else if the **destination is reachable**, buy only enough to arrive empty.
3. Else **fill the tank** and drive to the cheapest station in the last
   stretch of the tank's range.

The purchase amounts this greedy chooses are optimal for a single route
with a fixed tank size. Stops are therefore never more than 500 miles
apart, expensive stations are skipped whenever cheaper fuel is reachable,
and no fuel is ever bought that the trip does not need.

## Data

The assessment CSV (`data/fuel-prices.csv`, 8,151 rows) has **no
coordinates** — only city/state. Coordinates were resolved **once, offline**
by `scripts/build_stations.py`:

- Unique (City, State) pairs were matched against the free **GeoNames**
  populated-places dump; the remainder were geocoded with **Nominatim**
  (paced at ~1 req/s). Results are cached in `data/city_coords.json`.
- Duplicate rows were removed → **8,122 stations** in `data/stations.json`,
  which is committed to the repo.

At runtime the app loads `stations.json` into memory once and indexes it in
a lat/lon grid, so station lookups are fast and **no station is ever
geocoded per request**. To rebuild: `python scripts/build_stations.py`.

## Performance

The assessment asks for fast responses and minimal routing-API usage:

- **Exactly ONE routing call per trip** — OSRM (`router.project-osrm.org`,
  free, no key) returns distance, duration and full geometry in one call.
- **Geocoding (Nominatim) results are cached** in memory, and **whole trips
  are cached**: a repeated start/finish pair makes **zero** external calls.
- Stations are **preloaded into memory** with a spatial grid index; the
  corridor projection only touches stations near the route.
- Measured locally: Dallas → Chicago (966 miles, 540 corridor stations)
  answers in ~5 s cold (2 geocodes + 1 routing call + planning) and
  instantly on repeat.

## Project layout

```
config/                 Django project settings & URLs
routeapi/
  views.py              API endpoint + trip pipeline (with trip cache)
  services/
    routing.py          Nominatim geocoding + OSRM routing (cached, 1 call)
    stations.py         stations.json loading, grid index, route projection
    planner.py          optimal fuel-stop algorithm (pure functions)
    geo.py              haversine / point-to-segment helpers
  templates/map.html    Leaflet map UI
  tests/                planner, geo and API tests
data/                   fuel-prices.csv, city_coords.json, stations.json
scripts/build_stations.py   offline station-coordinate build step
```

## Tests

```bash
python manage.py test routeapi     # or: pytest
```

The planner is tested on synthetic straight-line routes with hand-computed
expected stops and totals (including the exact-optimal $278.00 plan for a
1,000-mile route), plus API shape tests with the routing service mocked.

## Tech

Django 6.1 (latest stable), Python 3.12, OSRM + Nominatim + Leaflet —
all free, no API keys.
