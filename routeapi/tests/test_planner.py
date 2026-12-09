"""Tests for the fuel-stop planner on synthetic straight-line routes.

Run with:  python manage.py test routeapi   (or: pytest)
"""
from django.test import SimpleTestCase

from routeapi.services.geo import haversine_miles, point_to_segment_miles
from routeapi.services.planner import NoFeasiblePlan, plan_fuel_stops


def st(mile, price, name="S"):
    return {"route_mile": float(mile), "price": float(price), "name": name,
            "city": "X", "state": "TX", "address": "", "lat": 0.0, "lon": 0.0,
            "off_route_miles": 0.0}


class PlannerTests(SimpleTestCase):
    def test_known_route_optimal_plan(self):
        # 1000-mile route. Prices: start area 3.00, then 2.50 (cheap),
        # 3.50 (expensive), 2.80. Range 500, 10 mpg.
        stations = [st(10, 3.00, "start"), st(300, 2.50, "cheap"),
                    st(600, 3.50, "pricey"), st(900, 2.80, "last")]
        stops = plan_fuel_stops(1000.0, stations, 500.0, 10.0)
        # Hand-computed optimal plan:
        #  start(3.00): buy 30 gal to reach the cheaper 2.50 station -> $90
        #  cheap(2.50): no cheaper in range -> fill 50 gal -> $125
        #  pricey(3.50): arrive with 20 gal, buy 10 to reach 2.80 -> $35
        #  last(2.80): buy 10 gal to reach destination -> $28
        self.assertEqual([s["name"] for s in stops],
                         ["start", "cheap", "pricey", "last"])
        self.assertEqual([s["gallons_bought"] for s in stops],
                         [30.0, 50.0, 10.0, 10.0])
        self.assertEqual(sum(s["gallons_bought"] for s in stops), 100.0)  # 1000 mi / 10 mpg
        self.assertEqual(stops[-1]["cumulative_cost"], 278.00)
        # Never drive more than the 500-mile range between fills.
        fill_miles = [0.0] + [s["route_mile"] for s in stops[1:]] + [1000.0]
        for a, b in zip(fill_miles, fill_miles[1:]):
            self.assertLessEqual(b - a, 500.0)

    def test_short_trip_single_stop(self):
        stations = [st(5, 3.20, "only")]
        stops = plan_fuel_stops(200.0, stations, 500.0, 10.0)
        self.assertEqual(len(stops), 1)
        self.assertEqual(stops[0]["gallons_bought"], 20.0)  # 200 / 10
        self.assertEqual(stops[0]["cost"], 64.00)

    def test_skips_expensive_station_when_cheap_in_range(self):
        # Expensive station at 100 must be passed: cheap fuel at 400 covers us.
        stations = [st(10, 3.00, "start"), st(100, 4.50, "pricey"),
                    st(400, 2.60, "cheap"), st(700, 3.10, "mid")]
        stops = plan_fuel_stops(800.0, stations, 500.0, 10.0)
        names = [s["name"] for s in stops]
        self.assertNotIn("pricey", names)
        self.assertEqual(sum(s["gallons_bought"] for s in stops), 80.0)

    def test_no_stations_raises(self):
        with self.assertRaises(NoFeasiblePlan):
            plan_fuel_stops(300.0, [], 500.0, 10.0)

    def test_unreachable_gap_raises(self):
        # One station at the start, then a 900-mile gap with a 500-mile range.
        with self.assertRaises(NoFeasiblePlan):
            plan_fuel_stops(1000.0, [st(10, 3.00)], 500.0, 10.0)


class GeoTests(SimpleTestCase):
    def test_haversine_dallas_to_chicago(self):
        d = haversine_miles(32.7767, -96.7970, 41.8781, -87.6298)
        self.assertAlmostEqual(d, 801, delta=25)  # ~801 air miles

    def test_point_to_segment(self):
        # Point beside the middle of a segment: t ~ 0.5, small distance.
        dist, t = point_to_segment_miles(33.0, -96.5, 32.0, -97.0, 34.0, -96.0)
        self.assertAlmostEqual(t, 0.5, delta=0.05)
        self.assertLess(dist, 5.0)
