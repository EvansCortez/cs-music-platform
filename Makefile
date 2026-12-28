.PHONY: dev test test-frontend test-backend

test-frontend:
	node --test tests/*.test.cjs

test-backend:
	cd backend && .venv/bin/pytest

test: test-frontend test-backend

dev:
	@echo "Starting FastAPI backend (:8001) and frontend (:8000)..."
	@(cd backend && .venv/bin/uvicorn main:app --reload --port 8001) & \
	python3 -m http.server 8000
