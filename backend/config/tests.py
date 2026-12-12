from django.test import SimpleTestCase


class HealthTests(SimpleTestCase):
    def test_anonymous_request_returns_json_by_default(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"status": "ok"})

    def test_write_methods_are_rejected(self):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            with self.subTest(method=method):
                response = self.client.generic(method, "/api/health/")
                self.assertEqual(response.status_code, 405)
                self.assertIn("GET", response["Allow"])
                self.assertNotIn(method, response["Allow"])

    def test_unsupported_response_format_is_rejected(self):
        response = self.client.get("/api/health/", HTTP_ACCEPT="application/xml")
        self.assertEqual(response.status_code, 406)
