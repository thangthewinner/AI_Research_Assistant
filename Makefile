.PHONY: install install-backend install-frontend dev dev-backend dev-frontend test test-backend test-frontend e2e lint clean

install: install-backend install-frontend

install-backend:
	uv sync

install-frontend:
	npm --prefix frontend install

dev:
	@echo "Run backend and frontend in separate terminals:"
	@echo "  make dev-backend"
	@echo "  make dev-frontend"

dev-backend:
	uv run python main.py

dev-frontend:
	npm --prefix frontend run dev

test: test-backend test-frontend

test-backend:
	uv run pytest

test-frontend:
	npm --prefix frontend test

e2e:
	npm --prefix frontend run test:e2e

lint:
	npm --prefix frontend run lint

clean:
	rm -rf test-results frontend/test-results playwright-report frontend/playwright-report coverage frontend/coverage
	rm -f workspaces/*.db workspaces/*.db-shm workspaces/*.db-wal
