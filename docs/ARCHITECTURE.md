# Architecture

UV Fleet is a fully local React + FastAPI application with a typed execution boundary and a modular deterministic standalone engine. The architecture favors explicit ownership and immutable facts over convenience caches.

## Dependency direction

```text
React → HTTP/OpenAPI → api → services → core
                                  ↓
                          integrations / runtime
```

`core` owns domain models, canonical state vocabulary, provenance, policy semantics, run replay, and deterministic read-model builders. `services` orchestrate use cases. `integrations` call Git/uv/subprocess or provide standalone adapters. `runtime` owns local persistence/read cuts and process coordination. FastAPI routes remain transport adapters.

## Durable local state boundary

`src/uv_fleet/runtime/database.py` owns one SQLite database. It configures WAL mode, schema versioning, foreign-key checking, busy timeout, and file permissions. The database contains:

- ordered configured repository locations;
- exclusion policy;
- the append-only journal;
- one renewable execution lease used only for cross-process admission/cancellation coordination.

Do not add a second JSON/SQLite/result database for product state. `UV_FLEET_DB` may override the one database path. The `execution_lease` row is coordination metadata, not a second run-state owner: lifecycle remains derived from journal events and lease heartbeats do not advance `state_revision`.

`Journal` is the only writer of immutable operation and fleet-run facts. It has no in-memory fact list or mutable latest-result/run indexes. A fleet operation is one durable `FLEET_OPERATION` row containing both the `OperationReport` and accepting `REPOSITORY_COMPLETED` event, validated together before insertion.

`JournalReadView` is immutable and projection-only. Current operations, freshness, historical run details, progress, lifecycle status, and run outcomes are derived from journal chronology and canonical event replay. Paged run history is also projected here from immutable `RUN_QUEUED` journal revisions; there is no history table or denormalized run-summary cache.

## Transactionally consistent read models

`LocalState.read_view()` opens one SQLite read transaction and reads locations, exclusions, and journal rows before closing it. The resulting `LocalStateReadView` is the only supported source for multi-part fleet projections.

`FleetService.snapshot()` uses one such view for the whole snapshot. It must not call independent journal/location/exclusion reads while building repository rows, active run state, latest run state, summary, or provenance. SQLite snapshot isolation plus the immutable view closes the read-cut race during concurrent operations.

Snapshot provenance records both `state_revision` and `journal_revision`. `state_revision` advances for every successful durable state write, including location/scope changes; `journal_revision` is the highest committed journal row visible to the same read transaction. Together they make the complete database cut and the operation/run fact cut explicit.

## Restart contract

Durable state survives process restart, but trust is session-scoped:

- locations and exclusions remain configured;
- immutable operation and run history remains queryable;
- results committed by an earlier application session project as `STALE` until revalidated;
- a non-terminal run left by an interrupted backend is recovered only when no live execution lease still owns it;
- a previously requested cancellation is finalized as `CANCELLED`, while another interrupted non-terminal run is recorded as failed.

This avoids treating persisted READY state as proof that a repository did not change while UV Fleet was stopped.

## Discovery, execution, projection

Discovery owns repository identity/scope discovery only; it does not run Git/uv or calculate readiness. Services use `ExecutionCoordinator` / `ExecutionSession` as the single admission, heartbeat, cancellation, and cleanup boundary; `ExecutionLeaseManager` is the low-level SQLite coordination implementation underneath it. `OperationService` executes an explicit action through `ProductOperationRunner` and commits the validated `OperationReport`. `FleetRunManager` owns orchestration against an immutable captured target list and records cancellation through `RUN_CANCEL_REQUESTED` / `RUN_CANCELLED`. Focused pure modules under `core/projections/` own explanation, readiness/repository views, attention, review preparation, provenance, summaries, and `FleetSnapshot` construction.

Engine subprocesses run in their own process group. Cancellation reaches the active process tree rather than merely changing UI state and waiting for the normal command timeout.

React consumes generated OpenAPI contracts and canonical backend projections. It does not infer business state from stdout or persist business facts locally. The run-history list uses compact projected run states; opening one run loads its exact `FleetRunDetail` and immutable `OperationReport` evidence on demand. Rerun actions always enter through normal fleet admission rather than replaying historical commands.

## Typed UV control plane

Fleet execution intent is canonical and discriminated: `DependencyTarget`, `UvRecipeTarget`, or `MigrationTarget`. The target is captured on the run and must match every accepted operation report. `ProductOperationRunner` is the only application execution adapter and delegates to the deterministic dependency engine, typed UV recipe runner, or conservative migration runner while reusing the same execution coordinator/cancellation/journal lifecycle.

The Fleet Command Center, Security Center, SBOM bundles, and Adopt-UV preview are read projections. Do not add recipe-result, security-finding, SBOM, campaign, or migration-candidate tables. Recipe current-state lookup is target-aware so one command result cannot overwrite the semantic visibility of another. Custom tasks are argv-tokenized `uv run --locked` invocations, never shell strings. Preview UV recipes explicitly opt into only their named feature gate (`format-command`, `check-command`, `audit-command`/`json-output`, or `sbom-export`) rather than enabling every preview feature.

Security remediation reuses the dependency campaign target and exact affected repository IDs. Adopt UV deliberately has wider discovery than normal UV-project discovery; only candidates classified `SAFE_AUTOMATIC` may execute. Successful automatic migrations produce a local review branch/commit and never push.

## Attention, campaigns, and review preparation

The product layer does not persist issues or campaigns as new truth. `FleetAttention` groups current unresolved `FleetRepository.guidance`; a resolved repository simply leaves that projection on the next snapshot. `DependencyCampaignService` reads repository declarations/lock usage plus one pinned `LocalStateReadView`, so readiness and matching targeted Plan state come from one durable read cut.

A targeted Plan/Update carries one canonical `DependencyTarget` from fleet admission into `RUN_QUEUED` and every accepted `OperationReport`. Campaign Update is offered only after a current successful Plan for that same target. `ReviewPreparation` is derived from the latest verified Update operations minus later successful Prepare Review operations for the same target. Prepare Review creates a local branch and commit only; remote push remains an explicit user action outside UV Fleet.

## Local security boundary

The production server binds to loopback only, uses trusted-host and same-origin/CSP protections, and exposes no telemetry/source-upload path. Browser storage is restricted to harmless presentation preferences through `ux/src/preferences/`. Git/uv can still contact user-configured remotes, indexes, and audit services as part of normal dependency maintenance.

## Quality enforcement

`scripts/check_architecture.py` and the focused architecture contracts reject duplicate persistence stores, direct SQLite use outside the approved boundary, mutable journal fact stores, process-local execution ownership, mixed-cut snapshot reads, generated-contract drift, forbidden dependency directions, and source-size violations.
## Capability registry execution boundary

`core/capabilities.py` is the single semantic owner for supported execution capabilities. `OperationAction` remains vocabulary only. Fleet admission resolves the exact `(action, target)` capability before selecting repositories; target selection, readiness/Plan prerequisites, parallelism, runner kind, and invalidation come from that policy. `ProductOperationRunner` dispatches by capability runner kind, and `UvRecipeRunner` consumes registry-configured argv/parse/failure policy rather than switching on recipe IDs. `GET /api/capabilities` is the discoverable public projection. Do not add action-specific execution branches to `FleetService`, `fleet_execution`, or React when a capability definition can express the behavior. Dynamic third-party plugin loading is intentionally out of scope.



## Workflow automation and campaign capabilities

Saved workflow configuration/execution facts use the same local SQLite database, but workflow health is never persisted as a second issue ledger. `WorkflowScheduler` can only advance `WorkflowExecution` by calling `FleetRunManager`; it has no subprocess adapter or execution lock of its own. Enabled watch workflows are restricted to `CommandSafety.READ_ONLY`, and SQLite enforces one unfinished execution per workflow across processes.

`PythonTarget` and `DependencyGroupTarget` extend canonical `OperationTarget`. Their Plan/Update/Prepare Review policies are registered in `CapabilityRegistry` and dispatched through `CapabilityRunnerKind.CAMPAIGN`. `FleetService` selects eligible repositories through capability selectors and applies generic prerequisites, including the exact-target `CURRENT_PLAN` rule. Campaign previews consume one pinned `LocalStateReadView`; complex minimum-Python constraints stay visible as manual-review candidates and are never auto-rewritten.

## Junior-first frontend composition (v36)

The React application deliberately uses progressive disclosure. Backend capability growth must not turn the Fleet page into a capability catalog.

```text
AppShell
├── Fleet      normal task flow
├── History    exact durable run evidence
├── Tools      one specialist tool at a time
├── Settings   preferences + repository locations
│   └── Advanced diagnostics
└── Help       task-oriented guidance
```

The normal Fleet workflow is a projection over canonical backend state:

```text
repository selection (ephemeral UI intent)
              +
FleetSnapshot / active run / ReviewPreparation
              ↓
       maintenanceState()
              ↓
Check → Resolve → Preview → Update → Prepare review
```

`maintenanceState()` does not persist lifecycle state and must not become a second operation vocabulary. It uses generated machine enums and current backend projections. Repository selection is deliberately ephemeral UI intent for the next run; include/exclude scope remains backend-owned SQLite state.

Standard mode is the default. Specialist tools and technical evidence are progressively disclosed rather than removed. See `scripts/architecture/junior_ux_contract.py` for the enforced composition rules.


## Contributor-oriented decomposition (v41)

The deterministic standalone engine entrypoint is intentionally tiny. Responsibilities are split across `engine/shell/` modules, while application execution enters through the typed `EngineInvocation` / `EngineRunner` boundary. Pure read-model logic is split by projection domain under `core/projections/`; machine vocabulary is split by domain under `core/vocabulary/`. Do not collapse either area back into a monolith.

The low-level SQLite execution lease remains testable in `runtime/execution.py`, but services must depend on `ExecutionCoordinator` / `ExecutionSession`, not lease tokens or heartbeat mechanics. Generated artifacts live in explicit generated locations and are regenerated through `make generate`; contributors should not edit them manually. The complete contributor path is documented under `docs/development/`.
