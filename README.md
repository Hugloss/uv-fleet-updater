# UV Fleet

UV Fleet is a local-first control plane for maintaining many Python repositories with `uv`.

The default GUI is intentionally simple: choose repositories, **Check fleet**, resolve issues, **Preview updates**, **Update repositories**, inspect the result, and optionally **Prepare review**. Advanced tools provide dependency campaigns, Python-version campaigns, dependency-group campaigns, security/SBOM workflows, saved health workflows, and Adopt UV migration.

## Start the app

Requirements: Python 3.12+, `uv` 0.12.3+, Git, Node 22.13+ and npm.

```bash
make setup
make dev
```

Then open `http://127.0.0.1:5173`.

The development server starts the loopback-only FastAPI backend and React frontend. See [docs/QUICKSTART.md](docs/QUICKSTART.md) for the first-run walkthrough.

## Normal workflow

1. Add the folder containing your repositories.
2. Select repositories.
3. Run **Check fleet**.
4. Resolve anything marked **Needs attention** and recheck those repositories.
5. Run **Preview updates**.
6. Run **Update repositories** for the safe set.
7. Inspect the current run/results.
8. Use **Prepare review** when a verified current update is ready. This creates a local branch and commit; UV Fleet never pushes it.

## Architecture

UV Fleet has one execution architecture. There is no standalone shell/mani engine and no compatibility runtime.

```text
WRITE PATH
React
  -> FastAPI
  -> FleetRunManager           fleet lifecycle + immutable target capture
  -> FleetService              one pinned state cut + admission delegation
  -> FleetTargetSelector / FleetCapabilityAdmission
  -> RunExecutionSupervisor    owned background task lifecycle
  -> CapabilityExecutor        typed adapter + ownership re-check + commit
  -> typed Python engine/adapters
  -> Journal

READ PATH
SQLite transaction
  -> LocalStateReadView
  -> JournalReadView
  -> JournalProjectionContext  one indexed/folded request-local cut
  -> core/projections/*
  -> FleetSnapshot
  -> FastAPI
  -> page-owned React hooks
```

Execution admission/cancellation goes through `ExecutionCoordinator`; its SQLite lease store is private runtime infrastructure. `RunExecutionSupervisor` owns process-local background task lifetime but never replaces lease or journal authority.

`core/capability_model.py` defines the capability contract, narrow `core/capability_*_definitions.py` modules own each capability family, and `core/capability_registry.py` composes/resolves them. `OperationAction` is vocabulary only. New normal features should be described in the owning capability-definition module and executed through `CapabilityExecutor`, not by adding feature-specific orchestration branches.

## Repository layout

```text
src/uv_fleet/
  api/                 FastAPI routes/contracts
  core/                domain models, vocabulary, capabilities, projections
  engine/              native typed Python Git/uv operation engine
  integrations/        recipe, campaign and migration adapters
  runtime/             SQLite state, journal, execution coordination
  services/            fleet admission, lifecycle and product projections
ux/src/
  app/                 shell, providers, recovery boundaries, diagnostics
  features/            feature-owned UI and focused hooks
  domain/              framework-agnostic contracts, transforms, concurrency
  components/common/   business-free UI primitives
  testing/             service-free in-memory app fixture
scripts/               architecture and contract generation checks
docs/development/      contributor code tour and ownership rules
```

## Reliability quality gates

Frontend writes use scoped admission tokens: a late response is discarded when its UI identity has been superseded. Full-app UX tests can inject the in-memory `ApiClient` fixture and run without a backend or mock server. App-wide and feature-local error boundaries provide hierarchical render recovery.

Coverage floors live in `quality-floors.json`; `make quality-check` prevents regression and `make quality-raise` only moves recorded floors upward. `npm run i18n:check` includes a dependency-free static parity audit that fails when a used translation key is absent from any supported locale.

## CLI

The CLI uses the exact same Python engine/runtime as the GUI:

```bash
uv run uv-fleet doctor
uv run uv-fleet run init /path/to/repo
uv run uv-fleet run plan /path/to/repo
uv run uv-fleet run update /path/to/repo
uv run uv-fleet run verify /path/to/repo
uv run uv-fleet dev explain-run <fleet-run-id>
uv run uv-fleet dev architecture
```

## Generated contracts

Generated API files are:

- `ux/openapi.json`
- `ux/src/api/generated/schema.d.ts`
- `ux/src/api/generated/enums.ts`

Do not edit them manually.

```bash
make generate
make check-generated
```

## Contributor checks

```bash
make architecture
make check-generated
make check
```

Start with [AGENTS.md](AGENTS.md) and [docs/development/CODE_TOUR.md](docs/development/CODE_TOUR.md).
