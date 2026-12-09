# Loom walkthrough script (max 5 minutes)

Goal: show the API working in Postman, then walk through the code quickly.
Start the server first: `python manage.py runserver` (inside the project,
virtualenv active). Open Postman before you start recording.

---

**0:00 – Intro (say this)**
"Hi, I am Hammad. This is my solution for the Backend Django Engineer
assessment: an API that plans a route in the USA and finds the cheapest
fuel stops along it."

**0:20 – Show the request in Postman**
- Show the POST request to `http://127.0.0.1:8000/api/route/`
- Body (JSON): `{ "start": "Dallas, TX", "finish": "Chicago, IL" }`
- Say: "The input is just a start and a finish. Both are in the USA."
- Press **Send**.

**0:40 – Show the response**
- Point at `distance_miles` — "The trip is about 966 miles."
- Point at `fuel_stops` — "These are the stops the API chose. At each stop
  it tells me the station name, the price per gallon, how many gallons to
  buy, and the cost."
- Point at one stop — "See, it buys a full tank at the cheap station, and
  only a little at the expensive one — just enough to reach cheaper fuel."
- Point at `total_fuel_cost` — "Total fuel cost for the trip: about $275."
- Point at `total_gallons` — "Total gallons is distance divided by 10 MPG,
  exactly."
- Point at `routing_api_calls: 1` — "And the routing API was called only
  one time."

**1:40 – Show the map (browser)**
- Open `http://127.0.0.1:8000/`, type Dallas, TX → Chicago, IL, press
  "Plan route".
- Say: "This is the same API, drawn on a map — the route, and a marker for
  every fuel stop. Clicking a marker shows the price and how much to buy."

**2:10 – Code walkthrough (open these files, one line each)**
1. `routeapi/views.py` — "This is the API endpoint. It takes start and
   finish, runs the pipeline, and returns JSON."
2. `routeapi/services/routing.py` — "This calls OSRM, a free routing API,
   one time, and gets the route and the distance. Results are cached, so
   repeat requests make zero calls."
3. `routeapi/services/stations.py` — "The fuel price file had no
   coordinates, only city names. I geocoded the cities one time, offline,
   and saved 8,122 stations in a JSON file. The app loads them into memory
   and finds the stations near the route."
4. `routeapi/services/planner.py` — "This is the brain. At every stop it
   looks ahead: if cheaper fuel is reachable, buy only enough to get
   there. If not, fill the tank. The car never drives more than 500 miles
   without fuel, and we never buy fuel we do not need."
5. `routeapi/tests/test_planner.py` — "And here are tests: a made-up route
   where I calculated the best plan by hand, and the code matches it."

**4:30 – Close (say this)**
"Assumptions are written in the README: the car starts with an empty tank,
10 miles per gallon, 500 miles maximum range. Thank you for watching."

---

Tips: speak slowly, keep the mouse on the number you are talking about,
and do one practice run before the real recording.
