.PHONY: setup locks dev lint i18n-check format format-check typecheck architecture api-schema api-types state-vocabulary contracts generate check-generated test test-python test-ux check check-python check-ux legacy-test build-release

setup:
	uv sync --group dev
	cd ux && npm install

locks:
	uv lock
	cd ux && npm install --package-lock-only

dev:
	./scripts/dev.sh

lint:
	uv run ruff check src tests scripts
	cd ux && npm run lint

i18n-check:
	cd ux && npm run i18n:check

format:
	uv run ruff format src tests scripts
	cd ux && npm run lint:fix

format-check:
	uv run ruff format --check src tests scripts

typecheck:
	uv run mypy src tests scripts
	cd ux && npm run typecheck

architecture:
	uv run python scripts/check_architecture.py

api-schema:
	uv run python scripts/export_openapi.py

api-types: api-schema
	uv run python scripts/generate_api_types.py

state-vocabulary:
	uv run python scripts/export_state_vocabulary.py

contracts: api-types state-vocabulary

generate: contracts

check-generated:
	python scripts/check_generated.py

test-python:
	uv run pytest

test-ux:
	cd ux && npm run test

test: test-python test-ux

check-python:
	uv run ruff check src tests scripts
	uv run ruff format --check src tests scripts
	uv run mypy src tests scripts
	uv run pytest

check-ux:
	cd ux && npm run check

check: architecture check-python check-ux

legacy-test:
	UV_FLEET_SKIP_REAL_UV=true ./tests/legacy-test.sh

build-release:
	./scripts/build_release.sh
