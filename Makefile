# One Makefile for both sides. Needs uv (Python) and Node 22 or newer.
.PHONY: help setup dev test lint typecheck check build data requirements docker

BACKEND := backend
FRONTEND := frontend

help:  ## List the targets
	@grep -E '^[a-z-]+:.*## ' Makefile | sed 's/:.*## /\t/'

$(BACKEND)/.venv: $(BACKEND)/uv.lock
	cd $(BACKEND) && uv sync --locked
	@touch $@

$(BACKEND)/.env:
	cp $(BACKEND)/.env.example $@

$(FRONTEND)/node_modules: $(FRONTEND)/package-lock.json
	cd $(FRONTEND) && npm ci
	@touch $@

setup: $(BACKEND)/.venv $(BACKEND)/.env $(FRONTEND)/node_modules  ## Install everything (run by dev and check)

dev: setup  ## API on :8000 and the app on http://localhost:5173, together; Ctrl+C stops both
	@trap 'kill 0' INT TERM EXIT; \
	(cd $(BACKEND) && uv run python manage.py runserver 127.0.0.1:8000) & \
	(cd $(FRONTEND) && npm run dev -- --host 127.0.0.1) & \
	wait

test: setup  ## Backend and frontend tests, with coverage
	cd $(BACKEND) && uv run pytest --cov --cov-report=term-missing
	cd $(FRONTEND) && npm run test -- --coverage

lint: setup  ## ruff, oxlint and Prettier
	cd $(BACKEND) && uv run ruff check . && uv run ruff format --check .
	cd $(FRONTEND) && npm run lint

typecheck: setup  ## mypy (strict) and TypeScript
	cd $(BACKEND) && uv run mypy .
	cd $(FRONTEND) && npm run typecheck

check: lint typecheck test  ## Everything CI runs

build: setup  ## Production build of the app
	cd $(FRONTEND) && npm run build

data: setup  ## Rebuild backend/data/stops.csv from public sources (needs internet)
	cd $(BACKEND) && uv run python manage.py build_stops

requirements:  ## Refresh backend/requirements*.txt from uv.lock
	cd $(BACKEND) && uv export --quiet --no-dev --no-emit-project -o requirements.txt
	cd $(BACKEND) && uv export --quiet --no-emit-project -o requirements-dev.txt

docker:  ## Both sides in Docker: the app on http://localhost:8080
	docker compose up --build
