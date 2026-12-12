import gzip
import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from django.core.cache import cache
from django.test import SimpleTestCase
from django.utils import timezone

from routing.tests.test_routes import route_data
from routing.weather import forecasts


def json_body(data):
    return BytesIO(json.dumps(data).encode())


class TripAPITests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.departure = (timezone.now() + timedelta(days=1)).replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        self.payload = {
            "origin": "Start",
            "destination": "End",
            "departure_at": self.departure.astimezone(
                timezone.get_fixed_timezone(360)
            ).isoformat(),
            "load_weight_lb": 40_001,
        }
        self.http = self.enterContext(
            patch("routing.providers.urlopen", side_effect=self.respond)
        )
        self.wind = 20
        self.options = [route_data(), route_data(2, 5400), route_data(2.5, 7200)]

    def respond(self, request, timeout):
        query = parse_qs(urlsplit(request.full_url).query)
        if request.host == "photon.komoot.io":
            name = query["q"][0]
            if name == "Unknown":
                return json_body({"features": []})
            point = [0, 0] if name == "Start" else [3, 1]
            return json_body(
                {
                    "features": [
                        {
                            "geometry": {"coordinates": point},
                            "properties": {"name": name},
                        }
                    ]
                }
            )
        if request.host == "valhalla1.openstreetmap.de":
            params = json.loads(query["json"][0])
            self.assertEqual(params["costing"], "truck")
            self.assertEqual(params["alternates"], 2)
            return json_body({"routes": self.options})
        self.assertEqual(request.host, "api.open-meteo.com")
        self.assertEqual(query["wind_speed_unit"], ["mph"])
        self.assertEqual(query["precipitation_unit"], ["inch"])
        start, end = [
            int(datetime.fromisoformat(query[k][0]).replace(tzinfo=UTC).timestamp())
            for k in ("start_hour", "end_hour")
        ]
        times = list(range(start, end + 1, 3600))
        rows = []
        for lon in query["longitude"][0].split(","):
            # Storm at the shared destination only during the first arrival.
            winds = [self.wind] * len(times)
            if float(lon) == 3:
                winds[1] = 50
            rows.append(
                {
                    "hourly": {
                        "time": times,
                        "wind_speed_10m": winds,
                        "rain": [0, 0.07] + [0] * (len(times) - 2),
                        "showers": [0, 0.03] + [0] * (len(times) - 2),
                        "snowfall": [0] * len(times),
                    }
                }
            )
        return json_body(rows[0] if len(rows) == 1 else rows)

    def post(self, **changes):
        return self.client.post(
            "/api/routes/", self.payload | changes, content_type="application/json"
        )

    def test_plan_uses_each_eta_and_shared_forecast_stations(self):
        response = self.post()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["interval_miles"], 25)
        self.assertEqual(
            data["departure_at"], self.departure.strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        first, second, third = data["routes"]
        self.assertEqual(first["geometry"]["type"], "LineString")
        self.assertEqual([p["mile"] for p in first["checkpoints"]], [0, 25, 50])
        self.assertEqual(first["checkpoints"][1]["rain_in_hr"], 0.1)
        self.assertEqual(first["summary"]["max_risk"], "NO_TRAVEL")
        self.assertEqual(second["checkpoints"][-1]["wind_mph"], 35)
        self.assertEqual(second["summary"]["max_risk"], "SEVERE")
        self.assertEqual(third["summary"]["max_risk"], "LOW")
        self.assertEqual(data["recommended_route_id"], 3)
        heatmap = data["heatmap"]
        self.assertEqual(len(heatmap["times"]), 49)
        self.assertEqual(
            datetime.fromisoformat(heatmap["times"][-1]),
            self.departure + timedelta(hours=48),
        )
        self.assertEqual(len(heatmap["stations"]), 5)
        station_id = first["checkpoints"][-1]["station_id"]
        self.assertEqual(third["checkpoints"][-1]["station_id"], station_id)
        series = heatmap["stations"][station_id]["hourly"]
        self.assertEqual(len(series), 49)
        self.assertEqual(series[1]["risk"], "NO_TRAVEL")
        self.assertEqual(series[2]["risk"], "LOW")
        self.assertEqual(self.http.call_count, 4)

        # Changing cargo reuses weather, but risk must be recalculated.
        lighter = self.post(load_weight_lb=0).json()
        self.assertEqual(lighter["routes"][0]["summary"]["max_risk"], "SEVERE")
        self.assertEqual(self.http.call_count, 4)

    def test_all_blocked_and_subhour_departure(self):
        self.wind = 55
        response = self.post(
            departure_at=(self.departure + timedelta(minutes=45)).isoformat(),
            interval_miles=10,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["recommended_route_id"])
        self.assertEqual(
            response.json()["heatmap"]["stations"][0]["hourly"][48]["risk"], "NO_TRAVEL"
        )

    def test_compressed_response(self):
        response = self.client.post(
            "/api/routes/",
            self.payload,
            content_type="application/json",
            HTTP_ACCEPT_ENCODING="gzip",
        )
        self.assertEqual(response["Content-Encoding"], "gzip")
        self.assertEqual(
            len(json.loads(gzip.decompress(response.content))["routes"]), 3
        )

    def test_invalid_input_never_calls_providers(self):
        for field, value in [
            ("origin", " "),
            ("destination", " START "),
            ("load_weight_lb", -1),
            ("load_weight_lb", 0.5),
            ("interval_miles", 20),
            ("departure_at", self.departure.replace(tzinfo=None).isoformat()),
            ("departure_at", (self.departure - timedelta(days=2)).isoformat()),
            ("departure_at", (self.departure + timedelta(days=16)).isoformat()),
        ]:
            with self.subTest(field=field, value=value):
                response = self.post(**{field: value})
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
        self.assertEqual(self.client.get("/api/routes/").status_code, 405)
        self.http.assert_not_called()

    def test_verified_address_bypasses_incorrect_photon_match(self):
        address = "251 Little Falls Dr, Wilmington, DE 19808"
        response = self.post(origin=address)
        self.assertEqual(
            response.json()["origin"],
            {
                "name": address,
                "lat": 39.761176,
                "lon": -75.623026,
            },
        )
        self.assertEqual(self.http.call_count, 3)

    def test_example_trip_can_be_planned_while_geocoder_is_down(self):
        def without_geocoding(request, timeout):
            if request.host == "photon.komoot.io":
                self.fail("Default endpoints should resolve locally")
            return self.respond(request, timeout)

        self.http.side_effect = without_geocoding
        response = self.post(
            origin="251 Little Falls Dr, Wilmington, DE 19808",
            destination="Pittsburgh, PA",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["destination"]["lat"], 40.4406968)
        self.assertEqual(response.json()["destination"]["lon"], -80.0025666)
        self.assertEqual(self.http.call_count, 2)

    def test_default_trip_uses_saved_roads_and_current_weather_on_timeout(self):
        def routing_unavailable(request, timeout):
            if request.host == "valhalla1.openstreetmap.de":
                raise URLError(TimeoutError())
            return self.respond(request, timeout)

        self.http.side_effect = routing_unavailable
        self.wind = 65
        for interval in (25, 50):
            data = self.post(
                origin="251 Little Falls Dr, Wilmington, DE 19808",
                destination="Pittsburgh, PA",
                interval_miles=interval,
            ).json()
            self.assertEqual(data["routes_saved_on"], "2026-12-11")
            self.assertEqual(len(data["routes"]), 3)
            self.assertIsNone(data["recommended_route_id"])
            for route in data["routes"]:
                start, second = route["checkpoints"][:2]
                self.assertEqual(second["mile"], interval)
                self.assertEqual(datetime.fromisoformat(start["eta"]), self.departure)
                self.assertEqual(start["wind_mph"], 65)
                self.assertEqual(start["risk"], "NO_TRAVEL")

    def test_unknown_and_identical_places(self):
        self.assertIn("origin", self.post(origin="Unknown").json())
        self.assertIn("destination", self.post(origin="End alias").json())

    def test_trip_search_requests_specific_places_for_both_entry_paths(self):
        self.client.get("/api/locations/", {"q": "Washington"})
        self.post(origin="Washington")
        lookups = [
            parse_qs(urlsplit(call.args[0].full_url).query)
            for call in self.http.call_args_list
            if call.args[0].host == "photon.komoot.io"
        ]
        self.assertEqual(len(lookups), 3)
        for params in lookups:
            self.assertCountEqual(params["layer"], ["house", "street", "locality", "district", "city"])

    def test_unreachable_and_overlong_routes_return_actionable_errors(self):
        for error, detail in [
            ({"error_code": 171}, "No truck route"),
            ({"code": "TooBig"}, "Choose a closer stop"),
        ]:
            def refuse_route(request, timeout, error=error):
                if request.host == "valhalla1.openstreetmap.de":
                    raise HTTPError(request.full_url, 400, "private", {}, json_body(error))
                return self.respond(request, timeout)

            self.http.side_effect = refuse_route
            response = self.post()
            self.assertEqual(response.status_code, 422)
            self.assertIn(detail, response.json()["detail"])

    def test_no_route(self):
        self.options = []
        self.assertEqual(self.post().status_code, 422)

    def test_provider_failure_does_not_expose_exception_details(self):
        for error, status in [
            (URLError(TimeoutError("private")), 504),
            (HTTPError("url", 429, "private", {}, None), 502),
            (URLError("private"), 502),
        ]:
            with self.subTest(error=error):
                self.http.side_effect = error
                response = self.post()
                self.assertEqual(response.status_code, status)
                self.assertNotIn("private", response.json()["detail"])
                if status == 504:
                    self.assertIn("Location search timed out", response.json()["detail"])

    def test_weather_timeout_recovers_on_second_attempt(self):
        attempts = 0

        def timeout_once(request, timeout):
            nonlocal attempts
            if request.host == "api.open-meteo.com":
                attempts += 1
                if attempts == 1:
                    raise URLError(TimeoutError())
            return self.respond(request, timeout)

        self.http.side_effect = timeout_once
        result = self.post().json()
        self.assertTrue(result["forecast_available"])
        self.assertEqual(attempts, 2)
        self.assertEqual(len(result["heatmap"]["times"]), 49)

    def test_weather_rate_limit_keeps_routes_and_logs_only_diagnostics(self):
        def rate_limited(request, timeout):
            if request.host == "api.open-meteo.com":
                raise HTTPError(request.full_url, 429, "Too many requests", {}, None)
            return self.respond(request, timeout)

        self.http.side_effect = rate_limited
        with self.assertLogs("routing.views", level="WARNING") as logs:
            response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["routes"]), 3)
        self.assertFalse(response.json()["forecast_available"])
        self.assertIn("HTTP 429", logs.output[0])
        self.assertNotIn("latitude", logs.output[0])

    def test_missing_weather_is_never_scored_as_safe(self):
        self.wind = None
        response = self.post()
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertFalse(result["forecast_available"])
        self.assertIsNone(result["recommended_route_id"])
        self.assertIsNone(result["heatmap"])
        for route in result["routes"]:
            self.assertGreater(route["summary"]["distance_miles"], 0)
            self.assertIsNone(route["summary"]["max_risk"])
            for point in route["checkpoints"]:
                self.assertIsNone(point["risk"])
                self.assertNotIn("wind_mph", point)
        self.wind = 15
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.http.call_count, 5)

    def test_batches_and_late_arrival_extend_weather_window(self):
        points = [(i, 0) for i in range(51)]
        result = forecasts(
            points, self.departure, self.departure + timedelta(hours=55, minutes=10)
        )
        self.assertEqual(self.http.call_count, 2)
        self.assertEqual(len(result), 51)
        self.assertEqual(len(result[-1]["time"]), 57)
        self.assertEqual(result[3]["wind_speed_10m"][1], 50)
