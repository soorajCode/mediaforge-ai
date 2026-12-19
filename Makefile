# MediaForge AI developer commands. Run `make help` for the list.
SHELL := /bin/bash
.DEFAULT_GOAL := help
UV ?= uv
NPM ?= npm

.PHONY: help setup init dev api worker web demo-inc1 test test-fast test-postgres test-web lint typecheck \
        contract check backup audit clean

help: ## Show this help
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[1m%-14s\033[0m %s\n",$$1,$$2}'

setup: ## Install Python and web dependencies
	$(UV) sync
	$(NPM) --prefix web ci

init: ## Migrate the database and create the owner token (printed once)
	$(UV) run mediaforge init

dev: ## Start API (127.0.0.1:8000), worker and Studio (127.0.0.1:5173) together
	$(UV) run mediaforge migrate
	$(UV) run honcho start

api: ## Start only the API
	$(UV) run mediaforge serve

worker: ## Start only the worker
	$(UV) run mediaforge worker

web: ## Start only Studio
	$(NPM) --prefix web run dev

demo-inc1: ## Seed the Increment 1 demo brand, accounts, 25 topics and budgets
	$(UV) run mediaforge demo-inc1

test: ## Run the whole automated suite (Python + Studio)
	$(UV) run pytest
	$(NPM) --prefix web test

test-fast: ## Python suite without slow tests
	$(UV) run pytest -m "not slow"

test-postgres: ## Run the Python suite against PostgreSQL as well (needs MEDIAFORGE_TEST_POSTGRES_URL)
	@test -n "$$MEDIAFORGE_TEST_POSTGRES_URL" || (echo "set MEDIAFORGE_TEST_POSTGRES_URL" && exit 1)
	$(UV) run pytest

test-web: ## Studio type check and tests
	$(NPM) --prefix web run typecheck
	$(NPM) --prefix web test

lint: ## Ruff, import rules
	$(UV) run ruff check src tests clients migrations scripts
	$(UV) run ruff format --check src tests clients migrations scripts
	$(UV) run lint-imports

typecheck: ## mypy (strict) and Studio tsc
	$(UV) run mypy
	$(UV) run mypy --strict clients/mock_client/src
	$(NPM) --prefix web run typecheck

contract: ## Regenerate the OpenAPI export, product contract and Studio client types
	$(UV) run python scripts/sync_contract.py
	$(NPM) --prefix web run gen:api

check: lint typecheck test ## Everything CI runs locally

backup: ## Online SQLite backup into var/backups
	$(UV) run mediaforge backup

audit: ## Dependency vulnerability audit
	$(UV) run pip-audit --skip-editable
	$(NPM) --prefix web audit --omit=dev

clean: ## Remove build and test caches (keeps var/ data)
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis web/dist htmlcov .coverage
