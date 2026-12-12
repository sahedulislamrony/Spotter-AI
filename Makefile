.PHONY: dev down logs build check test test-frontend test-backend lint migrate smoke
dev:
	docker compose up --build -d --wait
down:
	docker compose down
logs:
	docker compose logs -f
build:
	docker compose build
	docker build --target build -t spotter-frontend-build ./frontend
check: build lint test
lint:
	docker compose run --rm --no-deps frontend npm run lint
	docker compose run --rm --no-deps backend ruff check .
	docker compose run --rm --no-deps backend ruff format --check .
test: test-frontend test-backend
test-frontend:
	docker compose run --build --rm --no-deps frontend npm test
test-backend:
	docker compose run --build --rm --no-deps backend python manage.py test
migrate:
	docker compose run --rm --no-deps backend python manage.py migrate
smoke:
	curl -fsS --retry 5 --retry-connrefused http://localhost:5173/api/health/ | grep -F '"status":"ok"'
