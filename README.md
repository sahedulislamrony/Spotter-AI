# Weather-Aware Truck Routing

Django compares truck routes using forecast conditions at each checkpoint and the truck's load. The [trip planning API](backend/README.md#plan-a-trip) returns GeoJSON routes, ETAs, risk summaries, a recommendation and 49 hourly heatmap frames. The React planner shows the routes and checkpoint conditions on an interactive Leaflet map.

## Start locally

Install Make, Docker Engine 25 or newer, and Docker Compose with support for `start_interval`. From the repository root, run

```sh
make dev
make smoke
```

Open [the planner](http://localhost:5173). It requests a live trip from **251 Little Falls Dr, Wilmington, DE 19808** to **Pittsburgh, PA**. Expand **Trip details** on a phone. Edit either location, departure, load or checkpoint spacing and select **Find routes**. No API keys are needed. The map and trip providers require internet access.

Select a route by its line, its numbered map summary or its entry in the list. The planner asks for three distinct routes and flags trips where the provider returns fewer. Open its chevron to see the checkpoints and select one to compare its arrival conditions with the forecast. Play or drag the 0–48 hour timeline to explore the corridor. The selected route and ETA readings stay fixed while the overlay changes.

The [health endpoint](http://localhost:8000/api/health/) checks Django independently of the providers.

Docker checks Django every 2 seconds during the 15-second startup period. After the first success or the end of that period, it checks every 30 seconds. Each check times out after 5 seconds. Three consecutive failures outside the startup grace period mark the backend unhealthy.

Open the [setup test](http://localhost:5173/test) to check React → Vite → Django. Expect **API connected**, HTTP 200 and `{"status":"ok"}`. Select **Run again** for a fresh request.

| Command | Purpose |
| --- | --- |
| `make dev` | Build and start both services in the background, applying migrations first |
| `make smoke` | Check the running API through the frontend proxy |
| `make logs` | Follow both services |
| `make build` | Build development images and compile the frontend in the Docker build stage |
| `make lint` | Run Oxlint and Ruff checks |
| `make test-frontend` | Run React tests with Vitest and jsdom |
| `make test-backend` | Run Django API tests |
| `make test` | Run both suites |
| `make check` | Build, lint and test |
| `make migrate` | Apply new Django migrations |
| `make down` | Stop and remove the containers, retaining local SQLite data |

Source edits reload automatically. Rerun `make dev` after dependency changes. Without Make, use `docker compose up --build` and `docker compose down`.

## Independent tests

Run either test target directly from the repository root with Docker running. Each builds only its own image and runs in a disposable container. No need to start the development stack. React tests mock HTTP requests, and Django tests use the in-process test client. Use `make smoke` after `make dev` to check the live connection.

## Service guides

- [Frontend](frontend/README.md) covers React, TypeScript, Vite and the browser build.
- [Backend](backend/README.md) covers Django REST Framework, migrations and tests.
- [Technical report](docs/technical_report.pdf) ([LaTeX source](docs/technical_report.tex)) covers the architecture, routing and weather algorithms, risk rules, provider fallbacks, caching and heatmap performance.

The stack is for local development. It uses development servers, Django debug mode and a public development key. Configure production settings and hosting separately. Keep provider credentials on the backend and out of Git.

## Deploy on Render

Merge the deployment changes into `main`. In Render, choose **New → Blueprint**, connect this repository, select `main`, and apply the root `render.yaml`. It creates a free Django web service and a React static site, generates the Django secret, and supplies the API URL to the frontend build.

After Render assigns the static site its URL, copy its HTTPS origin. Open **spotter-route-api → Environment**, set `FRONTEND_ORIGIN` to that origin, and save and deploy. Open the static site's `/test` page and confirm **API connected**, then try **Find routes**. A free API may take a minute to wake up on the first visit. If the health check page times out, select **Run again**.

Subsequent merges into `main` deploy the affected services. The demo does not persist trip history. Its local SQLite file is ephemeral.


If Photon location search is blocked or rate-limited on Render, the backend automatically falls back to OpenStreetMap [Nominatim](https://nominatim.openstreetmap.org/). Likewise, if Open-Meteo is unavailable or rate-limited for a U.S. route, the backend falls back to [NOAA NWS](https://www.weather.gov/documentation/services-web-api) gridpoint forecasts without requiring an API key.

If forecasts fail on Render, check the API logs for `Forecast unavailable`. HTTP 429 indicates a provider rate limit. The planner keeps route geometry and ETAs available and marks risk as unassessed. Select **Find routes** to retry. If you have an Open-Meteo customer subscription, set `OPEN_METEO_API_KEY` on the backend to use its customer forecast endpoint.
