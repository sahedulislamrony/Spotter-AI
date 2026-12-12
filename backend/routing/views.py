import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .providers import (
    ProviderError,
    ProviderTimeout,
    describe_error,
    geocode,
    suggest_places,
)
from .risk import recommend, summarize
from .routes import Route, truck_routes
from .serializers import TripSerializer
from .weather import HEATMAP_HOURS, HOUR, forecasts, reading


def route_result(route: Route, route_id, departure, load, stations):
    checkpoints = []
    for cp in route.checkpoints:
        eta = departure + timedelta(seconds=cp.elapsed_seconds)
        checkpoint = {
            "coordinates": cp.position,
            "mile": cp.mile,
            "eta": eta,
            "risk": None,
        }
        if stations is not None:
            station_id, hourly = stations[cp.position]
            checkpoint.update(station_id=station_id, **reading(hourly, eta, load))
        checkpoints.append(checkpoint)

    risk_summary = (
        summarize(checkpoints) if stations is not None else {"max_risk": None}
    )
    return {
        "id": route_id,
        "geometry": {"type": "LineString", "coordinates": route.geometry},
        "checkpoints": checkpoints,
        "summary": {
            **risk_summary,
            "distance_miles": route.checkpoints[-1].mile,
            "duration_seconds": route.checkpoints[-1].elapsed_seconds,
            "arrival_at": checkpoints[-1]["eta"],
        },
    }


def heatmap(stations, departure, load):
    times = [departure + hour * HOUR for hour in range(HEATMAP_HOURS + 1)]
    return {
        "times": times,
        "stations": [
            {
                "coordinates": point,
                "hourly": [reading(hourly, at, load) for at in times],
            }
            for point, (_, hourly) in stations.items()
        ],
    }


@api_view(["GET"])
def location_suggestions(request):
    query = request.query_params.get("q", "").strip()
    if not 3 <= len(query) <= 200:
        return Response([])
    return Response(suggest_places(query))


@api_view(["POST"])
def plan_trip(request):
    serializer = TripSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    trip = serializer.validated_data
    departure = trip["departure_at"]
    load = trip["load_weight_lb"]
    interval = trip["interval_miles"]

    def resolve(field):
        if coordinates := trip.get(field + "_coordinates"):
            return {"name": trip[field], **coordinates}
        return geocode(trip[field], field)

    with ThreadPoolExecutor(max_workers=2) as pool:
        origin, destination = pool.map(resolve, ("origin", "destination"))
    if (origin["lat"], origin["lon"]) == (destination["lat"], destination["lon"]):
        raise ValidationError(
            {"destination": ["Both locations resolve to the same place."]}
        )

    routes = truck_routes(origin, destination, interval)
    points = list(
        dict.fromkeys(cp.position for route in routes for cp in route.checkpoints)
    )
    latest = max(route.checkpoints[-1].elapsed_seconds for route in routes)
    try:
        weather = forecasts(points, departure, departure + timedelta(seconds=latest))
    except (ProviderError, ProviderTimeout) as exc:
        cause = exc.__cause__ or exc
        logging.getLogger(__name__).warning(
            "Forecast unavailable: %s",
            describe_error(cause),
        )
        stations = None
    else:
        stations = dict(zip(points, enumerate(weather), strict=True))
    results = [
        route_result(route, route_id, departure, load, stations)
        for route_id, route in enumerate(routes, start=1)
    ]
    return Response(
        {
            "origin": origin,
            "destination": destination,
            "departure_at": departure,
            "load_weight_lb": load,
            "interval_miles": interval,
            "routes_saved_on": routes[0].saved_on,
            "forecast_available": stations is not None,
            "recommended_route_id": recommend(results)
            if stations is not None
            else None,
            "routes": results,
            "heatmap": heatmap(stations, departure, load)
            if stations is not None
            else None,
        }
    )
