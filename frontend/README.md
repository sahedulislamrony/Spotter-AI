# Frontend

React and TypeScript run under Vite. `src/main.tsx` mounts `src/App.tsx`, which checks the API on load.

## Run without Docker

Use Node.js 24 and npm from this directory. Start the [backend](../backend/README.md) separately.

```sh
npm ci
npm run dev
```

Open http://localhost:5173. Use relative `/api/` URLs in browser code. The development proxy targets http://127.0.0.1:8000 by default. Compose sets `API_TARGET` to the backend service URL.

## Check and build

```sh
npm run lint
npm run build
npm run preview
```

The build type-checks the project and writes static files to `dist/`. Preview serves that build locally. A deployed web server must forward `/api/` to Django. Commit package-lock.json with dependency changes.
