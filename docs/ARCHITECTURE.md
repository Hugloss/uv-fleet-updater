# Architecture

UV Fleet has one Python execution architecture and one durable local-state boundary.

## Write path

```text
FastAPI / CLI
  -> FleetRunManager              admission/query/cancel
  -> FleetService                 pinned state cut + admission delegation
  -> FleetTargetSelector / FleetCapabilityAdmission
  -> RunExecutionSupervisor       owned process-local task lifetime
  -> FleetRunExecution / FleetTargetExecution
  -> CapabilityExecutor           typed capability + adapter execution
  -> ExecutionCommitBoundary      mandatory ownership re-check
  -> Journal                      append canonical fact
```

`core/capability_model.py` owns the immutable `CapabilityDefinition` contract. Narrow `core/capability_*_definitions.py` modules own engine, campaign, recipe and migration definitions; `core/capability_registry.py` composes/resolves them. `OperationAction` is vocabulary only.

Adapter completion is not commit authority. `ExecutionCommitBoundary` re-proves lease ownership after the adapter returns and immediately before `Journal.commit_operation()`. The raw Journal stays independent of lease mechanics.

## Read path

```text
SQLite read transaction
  -> LocalStateReadView
  -> JournalReadView
       -> verified Journal fact chain
       -> private request/read-cut indexes
       -> one fold per run
       -> disposable revision-aware process cache when unchanged
  -> focused core/projections modules
  -> FleetSnapshot / product projections
  -> FastAPI
  -> ApiClientProvider
  -> focused feature hooks
  -> app page composition
```

`JournalReadView` is the only public Journal read abstraction. Snapshots use one pinned database cut and carry state/journal revisions. A cached read view is never durable authority and is discarded when the Journal head or DB/WAL signature changes.

## Runtime execution

`ExecutionCoordinator` is the public admission/cancellation/session boundary. `SQLiteExecutionLeaseStore` is a synchronous private persistence adapter. `ExecutionLeaseHeartbeat` owns the managed heartbeat worker and is explicitly owned by the coordinator. `RunExecutionSupervisor` owns submitted background tasks. SQLite lease authority and Journal authority remain separate from process-local task ownership.

## Durable facts

SQLite owns configured locations, exclusions, workflow definitions/executions, execution coordination and the append-only hash-linked Journal. Read models such as attention, readiness, summaries, campaigns and review preparation are projections, not tables.

## Errors

Expected service failures use `FleetDomainError` subclasses with stable `code`, `ErrorKind` and `retryable` semantics. HTTP translates `ErrorKind` to status codes; domain meaning is not encoded in HTTP-specific `isinstance()` trees.

## Frontend layers

```text
src/app                     shell + providers + page orchestration + app-global state
  -> src/features/*         feature UI + focused local hooks, named public roots
  -> src/domain             framework-agnostic contracts/rules/transforms
  -> src/components/common business-free UI primitives

src/features/* -> ApiClientProvider -> createApiClient -> /api
```

All writes acquire a token from `MutationController`; there is no untracked mutation path. `ReadController` remains separate and owns read authority/cancellation. Both share only narrow generation/causality primitives so accepted writes can invalidate dependent reads without merging the controllers.

## Why the strictness exists

See `docs/development/ARCHITECTURE_DECISIONS.md`. In particular, the Journal hash chain, SQLite lease, guarded commit boundary, separate read/write controllers, domain/adapter separation, and frontend import governance are intentional safety/maintainability choices and should not be removed as convenience refactors.

## API contracts

Pydantic models generate OpenAPI, which generates strict TypeScript contracts. See `docs/development/GENERATED_FILES.md`.
