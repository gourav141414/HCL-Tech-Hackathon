PY := backend/.venv/bin/python

# Settings from .env, if there is one. You can also write: make start PROMISE_KEEPS_DAYS=10
-include .env
export

PORT ?= 8000

.PHONY: setup data start dev dev-api dev-web test test-backend test-frontend reset

setup:  ## Install everything (needs internet once)
	python3 -m venv backend/.venv
	$(PY) -m pip install -q -r backend/requirements.txt
	cd frontend && npm ci --no-audit --no-fund

data:  ## Load the workbook and calculate results
	cd backend && .venv/bin/python -m app.pipeline

start: data  ## Build and run the app at http://localhost:8000 (or PORT=8001)
	cd frontend && npm run build
	cd backend && .venv/bin/python -m uvicorn app.api:app --port $(PORT)

dev:  ## Run with live reload at http://localhost:5173
	$(MAKE) -j2 dev-api dev-web

dev-api:
	cd backend && .venv/bin/python -m uvicorn app.api:app --port 8000 --reload

dev-web:
	cd frontend && npm run dev

test:  ## Run all tests
	$(MAKE) -j2 test-backend test-frontend

test-backend:
	cd backend && OMP_NUM_THREADS=2 .venv/bin/python -m pytest -q

test-frontend:
	cd frontend && npm test

reset: data  ## Put the demo back to its starting state
