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
make generate
make check-generated
```

`make generate` regenerates OpenAPI, TypeScript declarations/runtime enums, and the standalone engine state vocabulary. `make check-generated` regenerates them in place and fails if committed bytes were stale. Generated files are not a place for handwritten application logic; see `docs/development/GENERATED_FILES.md`.

## UX development contract

Start the full local development application with `make dev` and use `http://127.0.0.1:5173` for manual UX review.

When changing the GUI, test the junior path first:

1. no configured locations → first-run onboarding;
2. add a repository folder;
3. select repositories;
4. Check fleet;
5. resolve an issue and recheck only the affected repository;
6. Preview updates;
7. Update;
8. inspect the current result;
9. Prepare review when available.

Do not add a new product panel directly to Fleet. Put specialist capabilities in Tools and technical diagnostics in Settings → Advanced unless the capability is truly part of the guided maintenance path.

## Contributor orientation

Start with `docs/development/CODE_TOUR.md`. The write path, read path, SSOT rules, engine boundary, capability extension path, API contract, generated files, debugging guide, and glossary are split into focused documents under `docs/development/`.

Trace a durable run with:

```bash
uv run uv-fleet dev explain-run <fleet-run-id>
```

This prints the resolved capability/target, lifecycle events, accepted operations, verdicts, and reason codes without requiring manual traversal of the journal and projection layers.
