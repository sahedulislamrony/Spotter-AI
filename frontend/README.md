# Frontend

React and TypeScript run under Vite. The planner loads an editable example for the next local hour. The form submits to [the Django routing endpoint](../backend/README.md#plan-a-trip) with an explicit UTC timestamp. Editing a field cancels a pending request and marks previous results as out of date.

- `trip.ts` holds the API contract, request and formatting helpers.
- `TripForm` and `RouteList` handle the trip inputs, recommendation and keyboard-accessible checkpoint list.
- `TripMap` owns one Leaflet map. It projects [OpenStreetMap](https://www.openstreetmap.org/copyright) tiles, line geometry and checkpoint dots. The map uses latitude first internally and converts GeoJSON longitude-first coordinates at the boundary.
- `Forecast` plays the 49 returned hours. `weather.ts` draws forecast colors on a separate canvas and schedules at most one pending redraw per animation frame. Checkpoint positions are recalculated after a map move. Slider changes make no network requests. When zoomed in, the heatmap fills gaps along the road with the nearest checkpoint’s forecast by mileage. This changes only the shading. It adds no measurements to the risk calculation.

The UI uses device-local time. The risk guide explains the load thresholds and why an unsafe trip can have no recommended route.

Open the [setup test](http://localhost:5173/test) to check React → Vite → Django. Expect **API connected**, HTTP 200 and `{"status":"ok"}`. Select **Run again** for a fresh request.

## Run without Docker

Use Node.js 24 and npm from this directory. Start the [backend](../backend/README.md) separately.

```sh
npm ci
npm run dev
```

Open http://localhost:5173. Use relative `/api/` URLs in browser code. The development proxy targets http://127.0.0.1:8000 by default. Compose sets `API_TARGET` to the backend service URL.

## Test independently

From the repository root, run `make test-frontend`. For native development, run `npm ci` once in this directory, then use

```sh
npm test
npm run test:watch
```

Vitest and React Testing Library run in jsdom with mocked fetch calls. Neither Vite's dev server nor Django needs to be running. Place new `*.test.tsx` files alongside components. To run one file, use `npm test -- src/App.test.tsx`.

## Check and build

```sh
npm run lint
npm run build
npm run preview
```

The build type-checks the project and writes static files to `dist/`. Preview serves that build locally. A deployed web server must forward `/api/` to Django. Commit package-lock.json with dependency changes.
