# Architecture

UV Fleet has one Python execution architecture and one durable local-state boundary.

## Write path

```text
FastAPI
  -> FleetRunManager          fleet lifecycle
  -> FleetService             admission + immutable target selection
  -> CapabilityExecutor       one-repository execution + canonical commit
  -> typed engine/adapters
  -> Journal
```

`core/capabilities.py` owns capability policy: target selector, prerequisites, parallel safety, invalidation and runner kind. `OperationAction` is vocabulary only.

## Read path

```text
SQLite read transaction
  -> LocalStateReadView
  -> JournalReadView
  -> focused core/projections modules
  -> FleetSnapshot/product projections
  -> FastAPI
  -> ApiClientProvider
  -> focused feature hooks
  -> app page composition
```

Snapshots use one pinned database cut and carry state/journal revisions.

## Runtime execution

`ExecutionCoordinator` is the public admission/heartbeat/cancellation boundary. The SQLite lease implementation under `runtime/execution/sqlite_lease.py` is private infrastructure.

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

All writes acquire a token from `MutationController` before network execution. A second overlapping write fails immediately instead of racing. OpenAPI generates TypeScript types, enums, and runtime JSON contracts; `createApiClient` validates every response and every request body at that boundary.
