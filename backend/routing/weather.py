from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from itertools import batched
from math import ceil

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .providers import ProviderTimeout, checked_response, fetch_json, nonnegative
from .risk import classify

HOUR = timedelta(hours=1)
HEATMAP_HOURS = 48
FORECAST_DAYS = 16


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

    with ThreadPoolExecutor(max_workers=3) as pool:
        batches = pool.map(fetch_batch, batched(points, 50))
        return [hourly for batch in batches for hourly in batch]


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
