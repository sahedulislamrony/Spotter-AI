import json
import logging
import math
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import APIException, ValidationError

TRIP_LOCATION_LAYERS = ("house", "street", "locality", "district", "city")
USER_AGENT = "SpotterWeatherRouting/1.0 (+https://spotter-route-planner.onrender.com)"
logger = logging.getLogger(__name__)


def describe_error(exc) -> str:
    """Format an upstream exception safely without exposing request URLs."""
    if isinstance(exc, HTTPError):
        return f"HTTPError (HTTP {exc.code} {exc.reason})"
    if isinstance(exc, URLError):
        reason = exc.reason
        if isinstance(reason, BaseException):
            return f"URLError ({type(reason).__name__}: {reason}, HTTP n/a)"
        return f"URLError ({reason}, HTTP n/a)"
    return f"{type(exc).__name__} (HTTP {getattr(exc, 'code', 'n/a')})"


class ProviderError(APIException):
    status_code = 502
    default_detail = "Invalid data from an external service."


class ProviderTimeout(APIException):
    status_code = 504
    default_detail = "An external service timed out."


class NoRoute(APIException):
    status_code = 422
    default_detail = "No truck route found between those locations."


@contextmanager
def checked_response(provider):
    try:
        yield
    except (
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        OverflowError,
        AttributeError,
    ) as exc:
        raise ProviderError() from exc


def fetch_json(url, params=None, *, timeout=20):
    if params:
        url = f"{url}?{urlencode(params, safe=',', doseq=True)}"
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "X-Client-Id": "spotter-weather-routing",
        },
    )
    service = {
        "photon.komoot.io": "Location search",
        "nominatim.openstreetmap.org": "Location search",
        "valhalla1.openstreetmap.de": "Truck routing",
        "customer-api.open-meteo.com": "Weather forecast",
        "api.open-meteo.com": "Weather forecast",
        "api.weather.gov": "Weather forecast",
    }.get(request.host, "Trip planning")
    timeout_message = f"{service} timed out. Please try again."
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code in (408, 504):
            logger.warning(
                "Provider request failed: host=%s %s",
                request.host,
                describe_error(exc),
            )
            raise ProviderTimeout(timeout_message) from exc
        if exc.code in (400, 404) and request.host == "valhalla1.openstreetmap.de":
            with checked_response(request.host):
                error = json.load(exc)
                if error.get("code") == "TooBig" or error.get("error_code") == 154:
                    raise NoRoute(
                        "This route is too long. Choose a closer stop."
                    ) from exc
                if error.get("code") in {"NoRoute", "NoSegment"} or error.get(
                    "error_code"
                ) in {170, 171, 441, 442}:
                    raise NoRoute() from exc
        logger.warning(
            "Provider request failed: host=%s %s",
            request.host,
            describe_error(exc),
        )
        raise ProviderError(f"{service} is unavailable. Please try again.") from exc
    except (OSError, HTTPException, ValueError) as exc:
        logger.warning(
            "Provider request failed: host=%s %s",
            request.host,
            describe_error(exc),
        )
        reason = exc.reason if isinstance(exc, URLError) else exc
        if isinstance(reason, TimeoutError):
            raise ProviderTimeout(timeout_message) from exc
        raise ProviderError(f"{service} is unavailable. Please try again.") from exc


def coordinate(pair):
    lon, lat = pair
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Invalid coordinates")
    return lon, lat


def nonnegative(value):
    if isinstance(value, bool) or not math.isfinite(value) or value < 0:
        raise ValueError("Invalid measurement")
    return value


def geocode(query, field):
    if point := settings.KNOWN_PLACES.get(query.casefold()):
        lat, lon = point
        return {"name": query, "lat": lat, "lon": lon}
    key = "trip-place:" + sha256(query.encode()).hexdigest()
    return cache.get_or_set(key, lambda: _lookup_place(query, field), 86400)


def _nominatim_format_name(item, *, include_postcode):
    address = item.get("address") or {}
    street = " ".join(filter(None, (address.get("house_number"), address.get("road"))))
    city = (
        address.get("city")
        or address.get("town")
        or address.get("village")
        or address.get("municipality")
        or address.get("hamlet")
    )
    parts = [item.get("name"), street, city, address.get("state")]
    if include_postcode:
        parts.append(address.get("postcode"))
    parts.append(address.get("country"))
    return ", ".join(dict.fromkeys(filter(None, parts))) or (
        item.get("display_name") or ""
    )


def _nominatim_search(query, *, limit, include_postcode):
    data = fetch_json(
        "https://nominatim.openstreetmap.org/search",
        {
            "q": query,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": limit,
            "accept-language": "en",
        },
        timeout=10,
    )
    places = []
    with checked_response("Nominatim"):
        if not isinstance(data, list):
            raise TypeError("Expected list")
        for item in data:
            lon, lat = coordinate((float(item["lon"]), float(item["lat"])))
            name = _nominatim_format_name(item, include_postcode=include_postcode)
            if include_postcode:
                place = {"name": name, "lat": lat, "lon": lon}
                if name and len(name) <= 200 and place not in places:
                    places.append(place)
            else:
                place = {"name": name or query, "lat": lat, "lon": lon}
                if place not in places:
                    places.append(place)
    return places


def _lookup_place(query, field):
    try:
        data = fetch_json(
            "https://photon.komoot.io/api/",
            {"q": query, "lang": "en", "limit": 1, "layer": TRIP_LOCATION_LAYERS},
        )
        with checked_response("Photon"):
            if not data["features"]:
                raise ValidationError(
                    {field: ["Location not found. Include a city and region."]}
                )
            feature = data["features"][0]
            lon, lat = coordinate(feature["geometry"]["coordinates"])
            properties = feature["properties"]
            parts = [properties.get(k) for k in ("name", "city", "state", "country")]
            label = ", ".join(dict.fromkeys(filter(None, parts)))
            return {"name": label or query, "lat": lat, "lon": lon}
    except (ProviderError, ProviderTimeout) as exc:
        logger.warning(
            "Photon lookup unavailable (%s); falling back to Nominatim",
            describe_error(exc.__cause__ or exc),
        )
        matches = _nominatim_search(query, limit=1, include_postcode=False)
        if not matches:
            raise ValidationError(
                {field: ["Location not found. Include a city and region."]}
            ) from exc
        return matches[0]


def suggest_places(query):
    key = "trip-suggest:" + sha256(query.casefold().encode()).hexdigest()
    return cache.get_or_set(key, lambda: _search_places(query), 3600)


def _search_places(query):
    try:
        data = fetch_json(
            "https://photon.komoot.io/api/",
            {"q": query, "lang": "en", "limit": 5, "layer": TRIP_LOCATION_LAYERS},
        )
        places = []
        with checked_response("Photon"):
            for feature in data["features"]:
                lon, lat = coordinate(feature["geometry"]["coordinates"])
                props = feature["properties"]
                street = " ".join(
                    filter(None, (props.get("housenumber"), props.get("street")))
                )
                parts = [
                    props.get("name"),
                    street,
                    props.get("city"),
                    props.get("state"),
                    props.get("postcode"),
                    props.get("country"),
                ]
                name = ", ".join(dict.fromkeys(filter(None, parts)))
                place = {"name": name, "lat": lat, "lon": lon}
                if name and len(name) <= 200 and place not in places:
                    places.append(place)
        return places
    except (ProviderError, ProviderTimeout) as exc:
        logger.warning(
            "Photon suggestions unavailable (%s); falling back to Nominatim",
            describe_error(exc.__cause__ or exc),
        )
        return _nominatim_search(query, limit=5, include_postcode=True)
