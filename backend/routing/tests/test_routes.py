from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from routing.providers import NoRoute
from routing.routes import METERS_PER_MILE, sample_route, truck_routes


def route_data(bend=1, seconds=3600):
    def step(points, distance, duration):
        return {
            "geometry": {"type": "LineString", "coordinates": points},
            "distance": distance * METERS_PER_MILE,
            "duration": duration,
        }

    path = [(0, 0), (bend, 0), (bend, 1), (3, 1)]
    data = step(path, 50, seconds)
    data["legs"] = [
        {
            "steps": [
                step(path[:3], 20, seconds * 0.75),
                step(path[2:], 30, seconds * 0.25),
            ]
        }
    ]
    return data


class RouteTests(SimpleTestCase):
    def test_checkpoints_follow_bends_and_step_speeds(self):
        route = sample_route(route_data(), 10)
        self.assertEqual([p.mile for p in route.checkpoints], [0, 10, 20, 30, 40, 50])
        self.assertEqual(
            [p.elapsed_seconds for p in route.checkpoints],
            [0, 1350, 2700, 3000, 3300, 3600],
        )
        self.assertEqual(route.checkpoints[1].position, (1, 0))
        self.assertEqual(route.checkpoints[2].position, (1, 1))
        self.assertEqual(route.checkpoints[3].position, (1.666667, 1))
        self.assertEqual(route.checkpoints[-1].position, (3, 1))

    def test_endpoint_is_included_once_for_short_and_exact_trips(self):
        raw = route_data()
        self.assertEqual([cp.mile for cp in sample_route(raw, 50).checkpoints], [0, 50])
        raw["distance"] = 6.75 * METERS_PER_MILE
        self.assertEqual(
            [cp.mile for cp in sample_route(raw, 25).checkpoints], [0, 6.75]
        )

    @patch("routing.routes.fetch_json")
    def test_fallback_deduplicates_and_reuses_real_routes(self, fetch):
        self.addCleanup(cache.clear)
        fetch.side_effect = [
            {"routes": [route_data(), route_data()]},
            {"routes": [route_data(2), route_data(2.5)]},
        ]
        args = ({"lat": 0, "lon": 0}, {"lat": 1, "lon": 3}, 25)
        routes = truck_routes(*args)
        self.assertEqual(len(routes), 3)
        self.assertEqual(truck_routes(*args), routes)
        self.assertEqual(fetch.call_count, 2)
        self.assertIn(
            '"exclude_locations":[{"lon":1,"lat":1}]', fetch.call_args.args[1]["json"]
        )

    @patch("routing.routes.fetch_json")
    def test_unavailable_detour_keeps_the_only_real_route(self, fetch):
        self.addCleanup(cache.clear)
        fetch.side_effect = [{"routes": [route_data()]}, NoRoute(), NoRoute()]
        self.assertEqual(
            len(truck_routes({"lat": 0, "lon": 0}, {"lat": 1, "lon": 3}, 25)), 1
        )

    @patch("routing.routes.fetch_json")
    def test_duplicate_detour_tries_a_different_road_segment(self, fetch):
        self.addCleanup(cache.clear)
        fetch.side_effect = [
            {"routes": [route_data()]},
            {"routes": [route_data()]},
            {"routes": [route_data(2), route_data(2.5)]},
        ]
        routes = truck_routes({"lat": 0, "lon": 0}, {"lat": 1, "lon": 3}, 25)
        self.assertEqual(len(routes), 3)
        self.assertNotEqual(fetch.call_args_list[1], fetch.call_args_list[2])

    @patch("routing.routes.fetch_json")
    def test_invalid_detour_does_not_discard_valid_route(self, fetch):
        self.addCleanup(cache.clear)
        fetch.side_effect = [{"routes": [route_data()]}, {"routes": [{}]}]
        routes = truck_routes({"lat": 0, "lon": 0}, {"lat": 1, "lon": 3}, 25)
        self.assertEqual(routes, [sample_route(route_data(), 25)])
