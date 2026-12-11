# Weather-Aware Truck Routing

Development scaffold for the Spotter assignment. The React page checks Django through the Vite proxy. Route generation, weather sampling, risk scoring and map views are still pending.

## Start locally

Install Docker with Compose v2 or newer and Make. From the repository root, run

```sh
make dev
make smoke
```

Open [the frontend](http://localhost:5173). It should display **API connected**. The [health endpoint](http://localhost:8000/api/health/) also works directly. No external API keys are needed.

| Command | Purpose |
| --- | --- |
| `make dev` | Build and start both services in the background, applying migrations first |
| `make smoke` | Check the running API through the frontend proxy |
| `make logs` | Follow both services |
| `make build` | Build development images and compile the frontend in the Docker build stage |
| `make lint` | Run Oxlint and Ruff checks |
| `make test` | Run Django tests |
| `make check` | Build, lint and test |
| `make migrate` | Apply new Django migrations |
| `make down` | Stop and remove the containers, retaining local SQLite data |

Source edits reload automatically. Rerun `make dev` after dependency changes. Without Make, use `docker compose up --build` and `docker compose down`.

## Service guides

- [Frontend](frontend/README.md) covers React, TypeScript, Vite and the browser build.
- [Backend](backend/README.md) covers Django REST Framework, migrations and tests.

The stack is for local development. It uses development servers, Django debug mode and a public development key. Configure production settings and hosting separately. Keep provider credentials on the backend and out of Git.
