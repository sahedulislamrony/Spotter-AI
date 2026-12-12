from django.test import SimpleTestCase

from routing.risk import Risk, classify, recommend, summarize


class RiskTests(SimpleTestCase):
    def test_thresholds(self):
        # Shared rain/snow boundaries enter the higher band. Only values strictly
        # above 1 inch of rain or 3 inches of snow prohibit travel.
        for wind, rain, snow, expected in [
            (24.99, 0.099, 0.49, Risk.LOW),
            (25, 0, 0, Risk.MODERATE),
            (34.99, 0, 0, Risk.MODERATE),
            (35, 0, 0, Risk.HIGH),
            (44.99, 0, 0, Risk.HIGH),
            (45, 0, 0, Risk.SEVERE),
            (54.99, 0, 0, Risk.SEVERE),
            (55, 0, 0, Risk.NO_TRAVEL),
            (0, 0.1, 0, Risk.MODERATE),
            (0, 0.25, 0, Risk.HIGH),
            (0, 0.5, 0, Risk.SEVERE),
            (0, 1, 0, Risk.SEVERE),
            (0, 1.001, 0, Risk.NO_TRAVEL),
            (0, 0, 0.5, Risk.MODERATE),
            (0, 0, 1, Risk.HIGH),
            (0, 0, 2, Risk.SEVERE),
            (0, 0, 3, Risk.SEVERE),
            (0, 0, 3.001, Risk.NO_TRAVEL),
            (35, 0.15, 2.5, Risk.SEVERE),
        ]:
            with self.subTest(wind=wind, rain=rain, snow=snow):
                self.assertEqual(classify(wind, rain, snow, 0), expected)

    def test_load_thresholds_are_strict(self):
        for wind, load, expected in [
            (34.99, 40_001, Risk.MODERATE),
            (35, 40_000, Risk.HIGH),
            (35, 40_001, Risk.SEVERE),
            (44.99, 40_001, Risk.SEVERE),
            (45, 30_000, Risk.SEVERE),
            (45, 30_001, Risk.NO_TRAVEL),
            (55, 40_001, Risk.NO_TRAVEL),
        ]:
            with self.subTest(wind=wind, load=load):
                self.assertEqual(classify(wind, 0, 0, load), expected)

    def test_miles_include_both_endpoints_and_partial_interval(self):
        summary = summarize(
            [
                {"mile": 0, "risk": "LOW"},
                {"mile": 25, "risk": "HIGH"},
                {"mile": 30, "risk": "SEVERE"},
            ]
        )
        miles = summary["miles_by_risk"]
        self.assertEqual(
            (miles["LOW"], miles["HIGH"], miles["SEVERE"]), (12.5, 15, 2.5)
        )
        self.assertEqual(sum(miles.values()), 30)
        self.assertEqual(summary["average_risk"], 1.25)
        self.assertEqual(summary["max_risk"], "SEVERE")

    def test_ranking_priorities_and_no_travel_veto(self):
        def route(i, severe, high, average, seconds, blocked=False):
            return {
                "id": i,
                "summary": {
                    "miles_by_risk": {"SEVERE": severe, "HIGH": high},
                    "average_risk": average,
                    "duration_seconds": seconds,
                    "max_risk": "NO_TRAVEL" if blocked else "SEVERE",
                },
            }

        ordered = [
            route(1, 1, 5, 1.5, 200),
            route(2, 1, 5, 1.5, 300),
            route(3, 1, 5, 2, 100),
            route(4, 1, 6, 1, 90),
            route(5, 2, 0, 0.5, 60),
            route(6, 0, 0, 0.1, 30, blocked=True),
        ]
        for index in range(5):
            with self.subTest(index=index):
                self.assertEqual(recommend(reversed(ordered[index:])), index + 1)
        self.assertIsNone(recommend(ordered[-1:]))
