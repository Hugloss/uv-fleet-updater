.PHONY: setup locks dev lint i18n-check format format-check typecheck architecture api-schema api-types contracts generate release-stamp check-generated test test-python test-ux coverage-python quality-check quality-raise check check-python check-ux build-release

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

contracts: api-types

generate: contracts

release-stamp:
	uv run python scripts/stamp_release_version.py stamp

check-generated:
	uv run python scripts/check_generated.py

test-python:
	uv run pytest

test-ux:
	cd ux && npm run test

coverage-python:
	uv run pytest --cov=uv_fleet --cov-branch --cov-report=term --cov-report=json:coverage-python.json

quality-check: coverage-python
	uv run python scripts/check_quality_ratchet.py check --area python

quality-raise:
	uv run pytest --cov=uv_fleet --cov-branch --cov-report=json:coverage-python.json
	cd ux && npm run test:coverage
	uv run python scripts/check_quality_ratchet.py raise

test: test-python test-ux

check-python:
	uv run ruff check src tests scripts
	uv run ruff format --check src tests scripts
	uv run mypy src tests scripts
	uv run python scripts/check_quality_ratchet.py guard
	uv run pytest --cov=uv_fleet --cov-branch --cov-report=term --cov-report=json:coverage-python.json
	uv run python scripts/check_quality_ratchet.py check --area python

check-ux:
	cd ux && npm run check

check: architecture check-python check-ux

build-release:
	./scripts/build_release.sh
