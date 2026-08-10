# Architecture

UV Fleet has one Python execution architecture and one durable local-state boundary.

## Write path

```text
FastAPI
  -> FleetRunManager          fleet lifecycle + immutable target capture
  -> FleetService             pinned state cut + admission delegation
  -> FleetTargetSelector / FleetCapabilityAdmission
  -> RunExecutionSupervisor   owned background task lifetime
  -> CapabilityExecutor       typed adapter + owner re-check + canonical commit
  -> typed engine/adapters
  -> Journal
```

`core/capability_model.py` owns the immutable `CapabilityDefinition` contract. Narrow `core/capability_*_definitions.py` modules own engine, campaign, recipe, and migration definitions, while `core/capability_registry.py` only composes and resolves them. `OperationAction` is vocabulary only.

## Read path

```text
SQLite read transaction
  -> LocalStateReadView
  -> JournalReadView
  -> JournalProjectionContext (request-local indexes + one fold per run)
  -> focused core/projections modules
  -> FleetSnapshot/product projections
  -> FastAPI
  -> ApiClientProvider
  -> focused feature hooks
  -> app page composition
```

Snapshots use one pinned database cut and carry state/journal revisions.

## Runtime execution

`ExecutionCoordinator` is the public admission/heartbeat/cancellation boundary. The SQLite lease implementation under `runtime/execution/sqlite_lease.py` is private infrastructure. `RunExecutionSupervisor` owns submitted background tasks; `CapabilityExecutor` must re-check lease ownership after an adapter returns and before committing a journal fact.

## Durable facts

SQLite owns configured locations, exclusions, workflow definitions/executions, execution coordination and the append-only journal. Read models such as attention, readiness, summaries, campaigns and review preparation are projections, not tables.

## API

Pydantic models generate OpenAPI, which generates TypeScript contracts. See `docs/development/GENERATED_FILES.md`.


## Frontend layers

```text
src/app                  shell + providers + page orchestration + app-global state
  -> src/features/*      feature UI + focused local hooks, exposed via named feature roots
  -> src/domain          framework-agnostic contracts, rules and transforms
  -> src/components/common  UI primitives only

src/features/* -> ApiClientProvider -> createApiClient -> /api
```

Cross-feature business logic moves to `src/domain`; features do not import each other's internals. Components compose small hooks directly rather than hiding state behind controller/manager hooks. `FleetRunProvider` owns the one app-global run lifecycle. `ApiClientProvider` owns the typed client and synchronous mutation-busy store.

All writes acquire a token from `MutationController` before network execution. A second overlapping write fails immediately instead of racing. `ReadController` remains separate and owns read authority/cancellation. Both use the narrow shared generation primitive plus one causality clock so an accepted write can invalidate dependent reads at a minimum causal revision. OpenAPI generates TypeScript types, enums, and runtime JSON contracts; `createApiClient` validates every response and every request body at that boundary.
