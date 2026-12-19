.PHONY: setup run test lint typecheck check data requirements frontend-check frontend-dev docker

setup:  ## Install dependencies and create .env from the example
	uv sync
	test -f .env || cp .env.example .env

run:  ## Start the development server on http://127.0.0.1:8000
	uv run python manage.py runserver

test:  ## Run the test suite with coverage
	uv run pytest --cov --cov-report=term-missing

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy .

check: lint typecheck test frontend-check  ## Everything CI runs

data:  ## Rebuild data/stops.csv from public sources (needs internet)
	uv run python manage.py build_stops

requirements:  ## Refresh requirements*.txt from uv.lock
	uv export --quiet --no-dev --no-emit-project -o requirements.txt
	uv export --quiet --no-emit-project -o requirements-dev.txt

frontend-check:  ## Frontend lint, types and tests
	cd frontend && npm run check

frontend-dev:  ## Frontend dev server on http://localhost:5173 (API proxied to port 8000)
	cd frontend && npm run dev

docker:  ## Build and run the API in Docker on http://127.0.0.1:8000
	docker compose up --build
