"""API tests with the routing service mocked (no network)."""
from unittest import mock

from django.test import Client, SimpleTestCase

FAKE_ROUTE = {
    "distance_miles": 300.0,
    "duration_minutes": 280,
    "coordinates": [[-96.8, 32.78], [-96.0, 33.5], [-95.0, 34.2]],
    "start_coords": {"lat": 32.78, "lon": -96.8},
    "finish_coords": {"lat": 34.2, "lon": -95.0},
    "routing_api_calls": 1,
}

FAKE_STATIONS = [
    {"name": "A", "address": "", "city": "X", "state": "TX", "price": 3.00,
     "lat": 32.9, "lon": -96.7, "route_mile": 8.0, "off_route_miles": 1.0},
    {"name": "B", "address": "", "city": "Y", "state": "TX", "price": 2.90,
     "lat": 33.5, "lon": -96.0, "route_mile": 150.0, "off_route_miles": 2.0},
]


class RouteApiTests(SimpleTestCase):
    def setUp(self):
        self.client = Client()

    def test_missing_params_returns_400(self):
        resp = self.client.get("/api/route/")
        self.assertEqual(resp.status_code, 400)

    @mock.patch("routeapi.views.stations.station_count", return_value=8122)
    @mock.patch("routeapi.views.stations.stations_along_route", return_value=FAKE_STATIONS)
    @mock.patch("routeapi.views.routing.get_route", return_value=FAKE_ROUTE)
    def test_route_response_shape(self, _route, _along, _count):
        resp = self.client.post("/api/route/", data='{"start": "A, TX", "finish": "B, TX"}',
                                content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["distance_miles"], 300.0)
        self.assertEqual(data["routing_api_calls"], 1)
        self.assertEqual(data["total_gallons"], 30.0)  # 300 miles / 10 mpg
        self.assertGreater(data["total_fuel_cost"], 0)
        self.assertEqual(data["route_geometry"]["type"], "LineString")
        for stop in data["fuel_stops"]:
            self.assertIn("price_per_gallon", stop)
            self.assertIn("gallons_bought", stop)

    def test_map_page_loads(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Route Fuel Optimizer")
