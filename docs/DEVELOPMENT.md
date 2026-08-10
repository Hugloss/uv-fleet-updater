# Development

## Requirements

- Python 3.12+
- uv
- Node 22.13+ (Node 24 recommended)
- npm
- Git
- mani is optional unless you use the mani adapter

## Setup

```bash
make setup
```

## Run

```bash
make dev
```

- React: http://127.0.0.1:5173
- FastAPI/OpenAPI: http://127.0.0.1:8787/docs

## Quality gate

```bash
make check
```

This runs architecture rules, Ruff, Ruff format check, mypy, pytest, ESLint, TypeScript typecheck, Vitest, and the Vite production build.

## Do not bypass size rules

Large files are architecture failures. Extract responsibilities instead of adding lint-disable comments or increasing thresholds.

## Lockfiles

Production checkouts should commit both `uv.lock` and `ux/package-lock.json`.

```bash
make locks
```

`make setup` also creates them on first install. CI uses locked installation automatically when they are present and emits a warning when bootstrapping a newly generated source archive.

## API contract

FastAPI is the source of truth for HTTP contracts.

```bash
make api-schema
make api-types
```

`api-schema` writes `ux/openapi.json` without starting the server. `api-types` generates TypeScript declarations under `ux/src/api/generated/`. Generated files are not a place for handwritten application logic.
