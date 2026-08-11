# Architecture

UV Fleet has one explicit Python composition root, one durable local-state boundary, and deliberately domain-specific owners rather than generic orchestration/DI frameworks.

## Ownership matrix

| Concern | Canonical owner |
|---|---|
| persisted application facts | SQLite locations/exclusions + append-only `Journal` |
| verified Journal reads | `JournalReadView` |
| runtime safety observation | ephemeral `RuntimeSafetyCut` |
| runtime invariant classification | `SystemInvariantAuditor` |
| process safety proof/admission gate | `RuntimeSafetyService` / `RuntimeSafetyGate` |
| Fleet admission observation | `FleetAdmissionPlanner` |
| durable scope mutation admission | `DurableScopeMutationGuard` |
| cross-process execution ownership | `ExecutionCoordinator` + SQLite lease |
| repository effect lifecycle | shared EffectAttempt transition policy |
| completed operation result/history | Journal `OperationReport` facts |
| FleetRun lifecycle | FleetRun reducer/projector |
| derived Fleet state | named `core/projections/*` builders |
| dependency-update result precedence | `engine/operations/update_outcome.py` |
| capability meaning | `CapabilityDefinition`; boundary resolution produces `ResolvedCapabilityIntent` |
| workflow outcome progression | workflow transition reducer |
| process construction/lifecycle | `ApplicationRuntime` |
| Fleet HTTP resources | focused `api/routes/fleet_*.py` modules |
| frontend read authority | `ReadController` |
| frontend write admission | `MutationController` |
| frontend invalidation vocabulary | typed read resources |

## Write path

```text
FastAPI / CLI
  -> resolve action + target once -> ResolvedCapabilityIntent
  -> direct/workflow: RuntimeSafetyService -> Runtime Safety Cut / proof -> admission CAS
  -> Fleet: FleetAdmissionPlanner -> one SQLite observation for safety + durable Fleet state
           -> target selection from that captured state -> admission CAS
  -> FleetRunManager or direct CapabilityExecutor
  -> repository EffectAttempt: claim -> fence -> effect-start
  -> typed capability adapter
  -> ExecutionCommitBoundary      mandatory ownership re-check
  -> Journal                      canonical OperationReport/facts
```

For Fleet work, `FleetAdmissionPlanner` reads the Runtime Safety Cut and `LocalStateReadView` from the **same SQLite read transaction**, closes that transaction, then performs repository discovery/target selection against the captured durable state. `FleetRunManager` performs one CAS admission attempt; it does not loop to make separately observed revisions converge. The SQLite admission transaction still commits **lease + RUN_ADMITTED** together. Filesystem drift after the durable observation is handled by the repository effect fence, while durable drift is rejected by CAS. `FleetRunExecution` owns run lifecycle, while `FleetTargetExecution` owns repository-level serial/parallel work. Direct execution remains a synchronous single-repository orchestration path; it shares EffectAttempt semantics rather than pretending every operation is a FleetRun.

`core/capability_registry.py` resolves a `ResolvedCapabilityIntent` once at the boundary. Downstream code consumes that immutable intent rather than repeatedly interpreting `(action, target)` through global registry lookups. `CapabilityDefinition` remains domain policy; adapters remain effectful runtime/integration owners.

## Read path

```text
SQLite read transaction
  -> LocalStateReadView (locations + exclusions + Journal cut)
  -> JournalReadView
       -> verified hash-linked facts
       -> private disposable indexes
       -> FleetRun reducer/projector
  -> named core/projections builders
  -> immutable FleetSnapshot/product models
  -> FastAPI -> generated TypeScript contracts -> React
```

Projection builders own semantic derived state. Pydantic models validate structural/local invariants and do not re-run the same projection to validate what the builder just produced. Do not replace the named domain projections with a generic `StateProjection<T>` framework or persist projection authority without profiling evidence.

## Runtime execution

`ExecutionCoordinator` is the public admission/cancellation/session boundary. `SQLiteExecutionLeaseStore` is private persistence. `ExecutionLeaseHeartbeat` owns heartbeat lifecycle. `RunExecutionSupervisor` owns process-local submitted tasks. `ExecutionCommitBoundary` remains independent of admission because a worker can lose ownership after an adapter has already started.

## Workflows

Workflow definitions and execution records are durable, but workflow outcome progression has one pure transition owner. One `FleetRunDetail` observation feeds one workflow decision. Deterministic step FleetRun IDs and row `record_version` CAS remain the idempotency/concurrency boundary. Do not add a generic Saga/workflow engine for these domain-specific transitions.

## Composition

`ApplicationRuntime` remains the only process composition root. Its construction may be split into named, statically visible composition functions/bundles to keep the root readable. Do **not** replace it with a DI container, dictionary registry, or service locator: those hide constructor ownership and make API/CLI drift harder for humans and agents to detect.

## Frontend concurrency

All writes pass through `MutationController`; all asynchronous read authority/cancellation passes through `ReadController`. They remain separate because write admission and read-response authority are different semantics. Both share a narrow `CausalityClock` and typed resource vocabulary. Mutations invalidate resources; resource dependencies derive the affected read scopes, avoiding feature-to-feature invalidation tables.

## Errors

Expected service failures use `FleetDomainError` subclasses with stable `code`, `ErrorKind`, and `retryable` semantics. HTTP translates `ErrorKind` to transport status; UI consumes generated contracts rather than exception text.

## Why the strictness exists

See `docs/development/ARCHITECTURE_DECISIONS.md`. The Journal hash chain, SQLite lease, Runtime Safety Cut + admission CAS, effect fence, guarded commit boundary, separate read/write controllers, explicit composition, named projections, and domain/adapter separation are intentional. Simplification means fewer competing owners—not replacing explicit domain rules with generic frameworks.


## Local frontend toolchain

Local npm peer resolution stays strict. `eslint-plugin-jsx-a11y` 6.10.2 declares ESLint support through v9, so the root `eslint` and `@eslint/js` pair stays on matching v9.39.5 rather than forcing ESLint v10. `ux/package.json` also keeps a narrow override (`"eslint-plugin-jsx-a11y": { "eslint": "$eslint" }`) so resolution points at that compatible root dependency. Under npm 10 the override does not amend a third-party peer range; compatibility still comes from choosing a root major the plugin declares. `make setup` and `make locks` remain ordinary npm commands and must never use `--legacy-peer-deps`. Revisit the pin/override only when upstream peer metadata changes and a normal strict install/lock proves the new graph.
