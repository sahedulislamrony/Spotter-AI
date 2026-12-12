from bisect import bisect_right
from enum import IntEnum
from itertools import pairwise


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


def classify(wind_mph, rain_in_hr, snow_in_hr, load_weight_lb) -> Risk:
    if (
        wind_mph >= 55
        or (wind_mph >= 45 and load_weight_lb > 30_000)
        or rain_in_hr > 1
        or snow_in_hr > 3
    ):
        return Risk.NO_TRAVEL

    wind = bisect_right((25, 35, 45), wind_mph)
    if wind_mph >= 35 and load_weight_lb > 40_000:
        wind = Risk.SEVERE
    rain = bisect_right((0.10, 0.25, 0.50), rain_in_hr)
    snow = bisect_right((0.5, 1, 2), snow_in_hr)
    return Risk(max(wind, rain, snow))


def summarize(checkpoints):
    # Each reading covers the road halfway to its neighbors, including short tails.
    miles = dict.fromkeys(Risk, 0.0)
    for start, end in pairwise(checkpoints):
        half = (end["mile"] - start["mile"]) / 2
        miles[Risk[start["risk"]]] += half
        miles[Risk[end["risk"]]] += half

    distance = checkpoints[-1]["mile"]
    return {
        "distance_miles": distance,
        "miles_by_risk": {risk.name: round(value, 5) for risk, value in miles.items()},
        "average_risk": round(sum(k * v for k, v in miles.items()) / distance, 8),
        "max_risk": max(risk for risk, value in miles.items() if value > 0).name,
    }


def recommend(routes):
    def priority(route):
        summary = route["summary"]
        miles = summary["miles_by_risk"]
        return (
            miles["SEVERE"],
            miles["HIGH"],
            summary["average_risk"],
            summary["duration_seconds"],
        )

    eligible = (r for r in routes if r["summary"]["max_risk"] != "NO_TRAVEL")
    best = min(eligible, key=priority, default=None)
    return best["id"] if best else None
