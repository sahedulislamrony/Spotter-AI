# Backend

Django REST Framework exposes `GET /api/health/` in `config/urls.py`. A successful request returns HTTP 200 with `{"status":"ok"}`. This checks the API process only.

## Plan a trip

Send JSON to `POST /api/routes/` directly or via the Vite proxy. This example uses the current UTC time and needs network access. No API key or database writes are required.

```sh
curl --compressed -sS http://localhost:8000/api/routes/ \
  -H 'Content-Type: application/json' \
  -d "{
    \"origin\": \"Chicago, IL\",
    \"destination\": \"Indianapolis, IN\",
    \"departure_at\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",
    \"load_weight_lb\": 35000,
    \"interval_miles\": 25
  }"
```

Use distinct place names or addresses with a region. Confirm the returned place labels because geocoding uses the first match. The default [Wilmington address](https://www.findlatitudeandlongitude.com/l/251%2C%2BLittle%2BFalls%2BDrive%2C%2BWilmington%2C%2BNew%2BCastle%2BCounty%2C%2BDelaware%2C%2B19808%2C%2BUSA/10168342/) uses verified coordinates from `KNOWN_PLACES` because Photon returned a different house number. Edited addresses go through Photon. Send a current or future ISO 8601 timestamp with an explicit UTC offset and a nonnegative whole number of pounds. The optional interval accepts 10, 25 or 50 miles and defaults to 25. Both the last arrival and the 48-hour slider must fit within the provider's 16-day forecast.

### Render the response

- `routes[].geometry` is a GeoJSON LineString. All coordinate pairs use longitude first. Each route has a one-based `id`.
- `routes[].checkpoints` includes the origin, each interval and the destination once. Each checkpoint has `coordinates`, `mile`, `eta`, `station_id`, `wind_mph`, `rain_in_hr`, `snow_in_hr` and `risk`. All response timestamps are UTC.
- `routes[].summary` includes `distance_miles`, `duration_seconds`, `arrival_at`, `miles_by_risk`, `max_risk` and `average_risk`.
- `recommended_route_id` is null when every route includes a `NO_TRAVEL` checkpoint. Show a no-travel warning in that case.
- For slider hour `h` from 0 through 48, display `heatmap.times[h]`. Plot each station at its `coordinates` using `station.hourly[h]` for weather and risk. Checkpoints sharing a location use the same zero-based index into `heatmap.stations`. Moving the slider needs no further requests. The checkpoint weather stays tied to arrival time.

Invalid input and unresolved places return HTTP 400 with field errors. No truck route returns 422. Provider failures or incomplete weather return 502 and timeouts return 504. These responses include a `detail` message.

### How the comparison works

1. [Photon](https://github.com/komoot/photon) resolves the endpoints (falling back to OpenStreetMap [Nominatim](https://nominatim.openstreetmap.org/) if Photon is unavailable or rate-limited). [Valhalla](https://valhalla.github.io/valhalla/api/route/api-reference/) uses its default truck profile and requests two alternatives. If needed, it tries up to two detours by excluding different points on known paths. Some places have fewer than three distinct routes. Cargo weight affects the weather risk rules. The truck profile uses default vehicle dimensions and gross weight.
2. The backend locates each checkpoint along the road geometry and interpolates elapsed time within each maneuver. Travel time excludes rest stops and live traffic.
3. [Open-Meteo](https://open-meteo.com/en/docs) supplies hourly forecasts in batches of up to 50 unique points, with a [NOAA NWS](https://www.weather.gov/documentation/services-web-api) gridpoint fallback for U.S. routes when Open-Meteo is unavailable or rate-limited. Wind is interpolated at the ETA. Rain plus showers and snowfall use the hour ending at or immediately after the ETA. Django caches geocoding for a day, sampled routes for an hour (five minutes for fewer than three options) and forecasts for ten minutes per process.
4. The highest condition risk wins. Shared precipitation boundaries use the higher risk band. Exactly 1 inch of rain or 3 inches of snow per hour remains severe. Each checkpoint represents the miles halfway to its neighbors. The distance-weighted mean uses `LOW` = 0, `MODERATE` = 1, `HIGH` = 2, `SEVERE` = 3 and `NO_TRAVEL` = 4.
5. Exclude routes with any `NO_TRAVEL` reading. Rank the rest by severe miles, high miles, average risk and duration, in that order.

The public endpoints are for light development use. Before hosting, check provider usage limits and display attribution for [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and [Open-Meteo](https://open-meteo.com/). This assessment uses estimated conditions and default truck dimensions.

## Run without Docker

From this directory with Python 3.14 installed, run

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000/api/health/. Native and Docker development share the ignored `db.sqlite3` file. Run one stack at a time.

## Test independently

Run `make test-backend` from the repository root. For native tests, activate the virtual environment and install the requirements as shown above, then run these commands from this directory.

```sh
python manage.py test
python manage.py test routing
python manage.py test config.tests.HealthTests
```

Tests use Django's in-process client and mock provider HTTP responses. They need no network, frontend, running server or database migrations.

## Checks and schema changes

```sh
python manage.py check
ruff check .
ruff format --check .
```

After editing models, run `python manage.py makemigrations`, review the generated migrations and apply them with `python manage.py migrate`. Commit migrations alongside model changes.
