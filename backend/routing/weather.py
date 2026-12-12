import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import batched
from math import ceil
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .providers import (
    ProviderError,
    ProviderTimeout,
    checked_response,
    describe_error,
    fetch_json,
    nonnegative,
)
from .risk import classify

HOUR = timedelta(hours=1)
HEATMAP_HOURS = 48
FORECAST_DAYS = 16
ISO_DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
logger = logging.getLogger(__name__)


def _in_us_bounds(lon, lat):
    return (
        (24.0 <= lat <= 50.0 and -125.5 <= lon <= -66.5)
        or (51.0 <= lat <= 72.0 and (-180.0 <= lon <= -129.0 or 172.0 <= lon <= 180.0))
        or (18.5 <= lat <= 23.0 and -161.0 <= lon <= -154.0)
        or (17.5 <= lat <= 19.0 and -68.0 <= lon <= -64.0)
    )


def _parse_valid_time(valid_time):
    start_str, duration_str = valid_time.split("/", 1)
    match = ISO_DURATION.fullmatch(duration_str)
    if not match or not any(match.groups()):
        raise ValueError("Invalid NWS duration")
    days, hours, minutes, seconds = (int(group or 0) for group in match.groups())
    duration_seconds = days * 86400 + hours * 3600 + minutes * 60 + seconds
    if duration_seconds <= 0:
        raise ValueError("Non-positive NWS duration")
    start_ts = int(datetime.fromisoformat(start_str).timestamp())
    return start_ts, start_ts + duration_seconds


def _wind_to_mph(value, uom):
    if uom == "wmoUnit:km_h-1":
        return value / 1.609344
    if uom == "wmoUnit:m_s-1":
        return value * 2.2369362920544
    if uom in ("wmoUnit:kn", "wmoUnit:kt"):
        return value * 1.1507794480235
    if uom in ("wmoUnit:mi_h-1", "nwsUnit:mi_h-1"):
        return float(value)
    raise ValueError("Unsupported NWS wind unit")


def _precip_to_inches(value, uom):
    if uom == "wmoUnit:mm":
        return value / 25.4
    if uom == "wmoUnit:cm":
        return value / 2.54
    if uom == "wmoUnit:m":
        return value * 1000 / 25.4
    if uom in ("wmoUnit:in", "nwsUnit:in"):
        return float(value)
    raise ValueError("Unsupported NWS precipitation unit")


def _expand_nws_series(series, times, *, convert, accumulation):
    uom = series["uom"]
    values = series["values"]
    if not values:
        raise ValueError("Empty NWS series")
    intervals = [
        (*_parse_valid_time(item["validTime"]), item["value"]) for item in values
    ]
    last_end = intervals[-1][1]
    first_start = intervals[0][0]
    first_end = intervals[0][1]
    expanded = []
    for t in times:
        matched = None
        if not accumulation:
            for t0, t1, raw in intervals:
                if t0 <= t < t1 or (t == last_end and t == t1):
                    matched = (t0, t1, raw)
                    break
        else:
            for t0, t1, raw in intervals:
                if t0 < t <= t1 or (
                    t == first_start and t0 == first_start and t1 == first_end
                ):
                    matched = (t0, t1, raw)
                    break
        if matched is None:
            raise ValueError("Incomplete NWS forecast coverage")
        t0, t1, raw = matched
        value = convert(nonnegative(raw), uom)
        if accumulation:
            value /= (t1 - t0) / 3600
        expanded.append(value)
    return expanded


def _nws_grid_url(lon, lat):
    coord = f"{lat:.4f},{lon:.4f}"

    def load():
        data = fetch_json(f"https://api.weather.gov/points/{coord}", timeout=8)
        with checked_response("NOAA NWS"):
            grid_url = data["properties"]["forecastGridData"]
            parts = urlsplit(grid_url) if isinstance(grid_url, str) else None
            if (
                not parts
                or parts.scheme != "https"
                or parts.hostname != "api.weather.gov"
            ):
                raise ValueError("Invalid NWS grid URL")
            return grid_url

    return cache.get_or_set(f"nws-point:{coord}", load, 86400)


def _nws_grid_properties(grid_url):
    key = "nws-grid:" + sha256(grid_url.encode()).hexdigest()

    def load():
        try:
            data = fetch_json(grid_url, timeout=10)
        except ProviderTimeout:
            data = fetch_json(grid_url, timeout=10)
        with checked_response("NOAA NWS"):
            props = data["properties"]
            return {
                "windSpeed": props["windSpeed"],
                "quantitativePrecipitation": props["quantitativePrecipitation"],
                "snowfallAmount": props["snowfallAmount"],
            }

    return cache.get_or_set(key, load, 600)


def _fetch_nws_forecasts(points, start, end):
    times = list(range(int(start.timestamp()), int(end.timestamp()) + 1, 3600))
    with ThreadPoolExecutor(max_workers=6) as pool:
        grid_urls = list(pool.map(lambda p: _nws_grid_url(*p), points))
        unique_urls = list(dict.fromkeys(grid_urls))
        props_by_url = dict(
            zip(
                unique_urls,
                pool.map(_nws_grid_properties, unique_urls),
                strict=True,
            )
        )
    hourly_by_url = {}
    with checked_response("NOAA NWS"):
        for url, props in props_by_url.items():
            hourly_by_url[url] = {
                "time": times,
                "wind_speed_10m": _expand_nws_series(
                    props["windSpeed"],
                    times,
                    convert=_wind_to_mph,
                    accumulation=False,
                ),
                "rain": _expand_nws_series(
                    props["quantitativePrecipitation"],
                    times,
                    convert=_precip_to_inches,
                    accumulation=True,
                ),
                "showers": [0.0] * len(times),
                "snowfall": _expand_nws_series(
                    props["snowfallAmount"],
                    times,
                    convert=_precip_to_inches,
                    accumulation=True,
                ),
            }
    return [hourly_by_url[url] for url in grid_urls]


def last_forecast_hour():
    today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=FORECAST_DAYS) - HOUR


def forecasts(points, departure, arrival):
    start = departure.replace(minute=0, second=0, microsecond=0)
    last = max(departure + HEATMAP_HOURS * HOUR, arrival)
    end = start + ceil((last - start) / HOUR) * HOUR
    if end > last_forecast_hour():
        raise ValidationError(
            {
                "departure_at": [
                    "The trip extends beyond the forecast. Choose an earlier departure."
                ]
            }
        )

    def fetch_batch(batch):
        key = "weather:" + sha256(f"{start}:{end}:{batch}".encode()).hexdigest()

        def load():
            try:
                return _fetch_hourly(batch, start, end)
            except ProviderTimeout:
                return _fetch_hourly(batch, start, end)

        return cache.get_or_set(key, load, 600)

    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            batches = pool.map(fetch_batch, batched(points, 50))
            return [hourly for batch in batches for hourly in batch]
    except (ProviderError, ProviderTimeout) as exc:
        if not all(_in_us_bounds(lon, lat) for lon, lat in points):
            raise
        logger.warning(
            "Open-Meteo unavailable (%s); falling back to NOAA NWS",
            describe_error(exc.__cause__ or exc),
        )
        try:
            return _fetch_nws_forecasts(points, start, end)
        except (ProviderError, ProviderTimeout) as nws_exc:
            logger.warning(
                "NOAA NWS fallback unavailable: %s",
                describe_error(nws_exc.__cause__ or nws_exc),
            )
            raise


def _fetch_hourly(batch, start, end):
    times = list(range(int(start.timestamp()), int(end.timestamp()) + 1, 3600))
    params = {
        "latitude": ",".join(str(lat) for lon, lat in batch),
        "longitude": ",".join(str(lon) for lon, lat in batch),
        "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
        "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
        "hourly": "wind_speed_10m,rain,showers,snowfall",
        "timeformat": "unixtime",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
    }
    host = "api.open-meteo.com"
    if settings.OPEN_METEO_API_KEY:
        host = "customer-api.open-meteo.com"
        params["apikey"] = settings.OPEN_METEO_API_KEY
    data = fetch_json(f"https://{host}/v1/forecast", params, timeout=8)
    with checked_response("Open-Meteo"):
        rows = [data] if isinstance(data, dict) else data
        if len(rows) != len(batch):
            raise ValueError("Missing locations")
        result = []
        for row in rows:
            hourly = row["hourly"]
            if hourly["time"] != times:
                raise ValueError("Incomplete hourly coverage")
            for key in ("wind_speed_10m", "rain", "showers", "snowfall"):
                if len(hourly[key]) != len(times):
                    raise ValueError("Incomplete weather measurements")
                for value in hourly[key]:
                    nonnegative(value)
            result.append(hourly)
        return result


def reading(hourly, at, load):
    # Wind is instantaneous. Rain, showers and snow are totals for the preceding hour.
    offset = (at.timestamp() - hourly["time"][0]) / 3600
    left, right = int(offset), ceil(offset)
    speeds = hourly["wind_speed_10m"]
    wind = round(speeds[left] + (speeds[right] - speeds[left]) * (offset - left), 3)
    rain = round(hourly["rain"][right] + hourly["showers"][right], 3)
    snow = hourly["snowfall"][right]
    return {
        "wind_mph": wind,
        "rain_in_hr": rain,
        "snow_in_hr": snow,
        "risk": classify(wind, rain, snow, load).name,
    }
