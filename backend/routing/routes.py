import gzip
import json
from bisect import bisect_left
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import accumulate, pairwise
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

from django.core.cache import cache
from django.utils import timezone

from .providers import (
    NoRoute,
    ProviderError,
    ProviderTimeout,
    checked_response,
    coordinate,
    fetch_json,
    nonnegative,
)

METERS_PER_MILE = 1609.344
type Point = tuple[float, float]


@dataclass(frozen=True)
class Checkpoint:
    position: Point
    mile: float
    elapsed_seconds: int


@dataclass
class Route:
    geometry: list[Point]
    checkpoints: list[Checkpoint]
    saved_on: str | None = None


def arc_length(a: Point, b: Point) -> float:
    """Angular distance. Only relative lengths within a step are needed."""
    lon1, lat1, lon2, lat2 = map(radians, (*a, *b))
    h = (
        sin((lat2 - lat1) / 2) ** 2
        + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * asin(min(1, sqrt(h)))


def interpolate(points: list[Point], offsets: list[float], fraction: float) -> Point:
    offset = min(fraction, 1) * offsets[-1]
    i = bisect_left(offsets, offset)
    ratio = (offset - offsets[i - 1]) / (offsets[i] - offsets[i - 1])
    a, b = points[i - 1], points[i]
    return tuple(round(x + (y - x) * ratio, 6) for x, y in zip(a, b))


def sample_route(raw, interval: int) -> Route:
    geometry = [coordinate(p) for p in raw["geometry"]["coordinates"]]
    miles = round(nonnegative(raw["distance"]) / METERS_PER_MILE, 4)
    seconds = round(nonnegative(raw["duration"]))
    if len(geometry) < 2 or not miles or not seconds:
        raise ValueError("Empty route")

    checkpoints = [Checkpoint(geometry[0], 0, 0)]
    target = interval
    traveled = elapsed = 0
    # Step totals differ slightly from the route total because of provider rounding.
    steps = raw["legs"][0]["steps"]
    step_meters = sum(nonnegative(s["distance"]) for s in steps)
    step_seconds = sum(nonnegative(s["duration"]) for s in steps)
    if not step_meters or not step_seconds:
        raise ValueError("Missing route steps")

    for step in steps:
        length = step["distance"] / step_meters * miles
        duration = step["duration"] / step_seconds * seconds
        if target < miles and target <= traveled + length and length:
            points = [coordinate(p) for p in step["geometry"]["coordinates"]]
            offsets = list(
                accumulate((arc_length(a, b) for a, b in pairwise(points)), initial=0)
            )
            if not offsets[-1]:
                raise ValueError("Missing step geometry")
            while target < miles and target <= traveled + length:
                fraction = (target - traveled) / length
                position = interpolate(points, offsets, fraction)
                checkpoints.append(
                    Checkpoint(position, target, round(elapsed + fraction * duration))
                )
                target += interval
        traveled += length
        elapsed += duration

    checkpoints.append(Checkpoint(geometry[-1], miles, seconds))
    return Route(geometry, checkpoints)


@lru_cache(maxsize=1)
def example_snapshot():
    path = Path(__file__).with_name("data") / "wilmington-pittsburgh.json.gz"
    with gzip.open(path, "rt") as stream:
        return json.load(stream)


def saved_routes(key, locations, interval):
    if previous := cache.get("last-good:" + key):
        saved_on, routes = previous
        return [replace(route, saved_on=saved_on) for route in routes]

    # The captured trip has exact 25-mile checkpoints, including the destination.
    snapshot = example_snapshot()
    if snapshot["endpoints"] != locations or interval not in (25, 50):
        return []
    result = []
    for raw in snapshot["routes"]:
        points = raw["checkpoints"]
        checkpoints = [
            Checkpoint(tuple(position), mile, seconds)
            for i, (position, mile, seconds) in enumerate(points)
            if mile % interval == 0 or i == len(points) - 1
        ]
        result.append(Route(raw["geometry"], checkpoints, snapshot["saved_on"]))
    return result


def truck_routes(origin, destination, interval):
    locations = [{"lat": p["lat"], "lon": p["lon"]} for p in (origin, destination)]
    key = f"routes:{json.dumps(locations, separators=(',', ':'))}:{interval}"
    if routes := cache.get(key):
        return routes

    params = {
        "locations": locations,
        "costing": "truck",
        "alternates": 2,
        "format": "osrm",
        "shape_format": "geojson",
        "directions_type": "maneuvers",
        "exclude_locations": [],
    }
    routes = []
    # Try the normal request first. A midpoint may be shared by every path,
    # so use a different exclusion if the first detour yields no alternative.
    for fraction in (None, 0.5, 1 / 3):
        if fraction:
            avoid = []
            for route in routes:
                path = route.geometry
                if len(path) > 2:
                    lon, lat = path[int(len(path) * fraction)]
                    avoid.append({"lon": lon, "lat": lat})
            if not avoid or avoid == params["exclude_locations"]:
                break
            params["exclude_locations"] = avoid

        try:
            data = fetch_json(
                "https://valhalla1.openstreetmap.de/route",
                {"json": json.dumps(params, separators=(",", ":"))},
            )
            with checked_response("Valhalla"):
                for raw in data["routes"]:
                    route = sample_route(raw, interval)
                    if any(route.geometry == existing.geometry for existing in routes):
                        continue
                    routes.append(route)
                    if len(routes) == 3:
                        break
        except NoRoute:
            if not routes:
                raise
        except (ProviderError, ProviderTimeout):
            if not routes:
                if previous := saved_routes(key, locations, interval):
                    cache.set(key, previous, 60)
                    return previous
                raise
            break
        if len(routes) == 3 or not routes:
            break
    if not routes:
        raise NoRoute()
    cache.set("last-good:" + key, (timezone.now().date().isoformat(), routes), 86400)
    cache.set(key, routes, 3600 if len(routes) == 3 else 300)
    return routes
