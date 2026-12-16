.PHONY: help up down migrate seed test test-backend test-web lint

help:
	@echo "Procura MVP v1.0 Targets:"
	@echo "  make up            - Start Docker Compose stack"
	@echo "  make down          - Stop Docker Compose stack"
	@echo "  make migrate       - Run Alembic migrations"
	@echo "  make seed          - Load clearly labelled Kenya demo seed data"
	@echo "  make test-backend  - Run backend pytest suite"
	@echo "  make test-web      - Run frontend typecheck/build/tests"

up:
	docker compose up -d --build

down:
	docker compose down

migrate:
	alembic upgrade head

seed:
	python scripts/seed_demo.py

test-backend:
	pytest -v

test-web:
	cd apps/web && npm run build

test: test-backend test-web
