.DEFAULT_GOAL := help
.PHONY: help install dev lint format typecheck test check up down build

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install: ## Install dependencies and git hooks
	uv sync --locked
	uv run pre-commit install

dev: ## Run the API locally with hot reload (no Docker)
	uv run uvicorn app.main:app --reload

lint: ## Lint and check formatting
	uv run ruff check .
	uv run ruff format --check .

format: ## Fix lint issues and format
	uv run ruff check --fix .
	uv run ruff format .

typecheck: ## Run mypy
	uv run mypy

test: ## Run tests with coverage
	uv run pytest

check: lint typecheck test ## Everything CI runs

up: ## Run the API in Docker with hot reload
	docker compose up --build

down: ## Stop the Docker stack
	docker compose down

build: ## Build the production image
	docker build --target runtime -t marko_api:local .
