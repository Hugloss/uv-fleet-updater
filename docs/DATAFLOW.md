# Data flow and state ownership

UV Fleet uses one durable local state database and deterministic projections. Persistence is not spread across UI storage, JSON policy files, mutable result caches, and run stores.

## Canonical durable flow

```text
FastAPI / CLI
     │
     ▼
 LocalState ──────────────────────────────────────────────┐
     │                                                    │
     ├── locations table                                  │
     ├── exclusions table                                 │
     ├── execution_lease (ephemeral coordination)         │
     ├── workflow_definitions / workflow_executions
     └── Journal                                          │
           └── journal_entries                            │
                 ├── OPERATION                            │
                 ├── RUN_EVENT                            │
                 └── FLEET_OPERATION                     │
                       report + REPOSITORY_COMPLETED      │
                       committed atomically               │
                                                          │
                     one SQLite database ◄────────────────┘
```

`LocalDatabase` configures SQLite WAL mode and is the only application database. Writes use `BEGIN IMMEDIATE` so state mutations and execution admission are serialized before their invariants are checked. Lease heartbeat/release writes are explicitly non-revisioned coordination traffic, so they do not create fake application-state revisions.

## One consistent fleet read cut

The browser snapshot must never assemble repository scope from one state moment and operation/run projections from another.

```text
SQLite BEGIN read transaction
          │
          ├── locations
          ├── exclusions
          └── journal entries through revision N
                         │
                         ▼
                 LocalStateReadView
                         │
             immutable JournalReadView
                   revision = N
                         │
        ┌────────────────┼─────────────────┐
        ▼                ▼                 ▼
 current results     active/latest       freshness
                      fleet runs
        └────────────────┼─────────────────┘
                         ▼
                    FleetSnapshot
```

`FleetService.snapshot()` captures exactly one `LocalStateReadView`. It may not reacquire journal, location, or exclusion state while constructing that snapshot. This closes the mixed-read race that previously allowed Init freshness to be read before an Update while the Update itself was read afterward.

## Ownership table

| Fact | Canonical owner | Not an owner |
|---|---|---|
| Configured locations | SQLite `locations` via `LocalState` | React/localStorage |
| Included/excluded scope | SQLite `exclusions`; `LocalState` for app/CLI, `StandaloneSQLiteExclusionStore` only for shell/mani | React state, JSON side file |
| Historical operation fact | `OperationReport` row committed by `Journal` | stdout parsing, mutable latest-result cache |
| Fleet lifecycle fact | `FleetRunEvent` row committed by `Journal` | mutable `FleetRunState` store |
| Fleet operation acceptance | atomic `FLEET_OPERATION` journal row | two-step report/event writes |
| Current result/freshness | `JournalReadView` projection | database column/cache |
| Fleet run state/progress/outcome | canonical event replay + accepted reports | independently mutated counters |
| Paged run history | `JournalReadView` over immutable queued revisions | second history table, frontend cache as truth |
| Snapshot/readiness/guidance/summary | `core/projections/` from one pinned state view | React/service-local semantic tables |
| Active execution admission | SQLite `execution_lease` with token + heartbeat | pre-check-then-run race, process-local lock |
| Cancellation lifecycle | `RUN_CANCEL_REQUESTED` / `RUN_CANCELLED` events | UI boolean, lease row |
| Saved workflow definition/execution | SQLite workflow tables via `WorkflowStore` | React, shell task file |
| Workflow health change | projection comparing completed workflow executions | issue/health-history table |

## Restart semantics

SQLite persistence deliberately does not mean an old result remains trusted forever. Every database-backed runtime has a new `session_id`. When a `JournalReadView` selects an operation committed by an earlier application session, its freshness is `STALE` even if no later journal action invalidated it. A new Init/Plan/Update/Verify can then re-establish current facts.

Configured locations, exclusions, and immutable history survive restart. The execution lease carries an owner PID plus heartbeat and is reclaimable when the owner is dead or the heartbeat expires. Recovery never terminates a run still owned by a live lease. A persisted cancellation request is finalized as `RUN_CANCELLED`; another truly interrupted non-terminal run is converted to canonical `RUN_FAILED`.

## Fleet execution and cancellation

```text
FleetRunManager
    │
    ├── ExecutionCoordinator reserves/activates FLEET execution
    ├── validate targets/gating
    ├── RUN_QUEUED(action)
    ├── TARGETS_CAPTURED(identities)
    ├── RUN_STARTED
    ├── REPOSITORY_STARTED(repository_id)
    │          │
    │          ▼
    │    OperationService ── verifies owning lease
    │          │
    │          ▼
    │    cancellable process group
    │          │
    │          ▼
    │    OperationReport
    │          │
    │          ▼
    │ Journal.commit_operation()
    │   validates report + candidate completion
    │   writes one FLEET_OPERATION row or nothing
    │
    ├── normal: RUN_COMPLETED
    └── cancel: RUN_CANCEL_REQUESTED → terminate process tree → RUN_CANCELLED
```

The lease is acquired before any run facts are created. Target/readiness validation happens before `RUN_QUEUED`, so rejected Plan/Update admission leaves no orphan lifecycle stream. The same lease blocks competing direct CLI execution and user-driven scope mutations through `LocalState` while work is active; engine-owned exclusion side effects still commit through the standalone SQLite adapter and are observed atomically by later read cuts.

Lifecycle status and action outcome remain separate. `COMPLETED` means orchestration reached its normal completion event; `CANCELLED` is its own terminal lifecycle/outcome and does not masquerade as failure or success.

## Exclusions and standalone tools

The standalone exclusion helper and the FastAPI application both use the same SQLite exclusions table and `UV_FLEET_DB` path contract. Exclusion is checked before Git/uv inspection. An excluded repository remains visible as `EXCLUDED / NOT_CHECKED` but must not be fingerprinted, audited, tested, or updated.

## Attention, campaigns, and review preparation

The product layer does not persist issues or campaigns as new truth. `FleetAttention` groups current unresolved `FleetRepository.guidance`; a resolved repository simply leaves that projection on the next snapshot. `DependencyCampaignService` reads repository declarations/lock usage plus one pinned `LocalStateReadView`, so readiness and matching targeted Plan state come from one durable read cut.

A targeted Plan/Update carries one canonical `DependencyTarget` from fleet admission into `RUN_QUEUED` and every accepted `OperationReport`. Campaign Update is offered only after a current successful Plan for that same target. `ReviewPreparation` is derived from the latest verified Update operations minus later successful Prepare Review operations for the same target. Prepare Review creates a local branch and commit only; remote push remains an explicit user action outside UV Fleet.

## Durable history read flow

```text
JournalReadView revision N
        │
        ├── RUN_QUEUED revisions (newest first)
        │          │
        │          ▼
        │   FleetRunHistoryPage
        │     compact state/outcome only
        │
        └── selected fleet_run_id
                   │
                   ▼
             FleetRunDetail
                   │
             exact accepted
            OperationReports
```

History pagination uses the queued journal revision as an exclusive cursor. The list never copies full operation reports, and opening an item reads those reports from their canonical completion references. A browser rerun is a new fleet run through normal execution admission; historical facts are never replayed or mutated.

## Typed UV command / security / migration flow

```text
OperationTarget
  ├── DependencyTarget ──→ deterministic Plan/Update/Prepare Review
  ├── UvRecipeTarget ────→ typed UV recipe registry
  │                         ├── lock/outdated/format/check/sync/build
  │                         ├── audit ──→ FleetSecurity projection ──→ targeted remediation Plan
  │                         └── SBOM ───→ exact-run CycloneDX bundle
  └── MigrationTarget ───→ Adopt-UV safe candidates
                            └── validate expected files ──→ local review branch + commit

All three paths
  → SQLite execution lease / cancellation
  → OperationService
  → immutable OperationReport carrying the exact target
  → one append-only journal
  → target-aware projections / history / UI
```

Command-center, security, SBOM, and migration dashboards do not own mutable state. They are rebuilt from the same pinned `LocalStateReadView`/journal facts used by the rest of the application.
## Capability registry execution boundary

`core/capabilities.py` is the single semantic owner for supported execution capabilities. `OperationAction` remains vocabulary only. Fleet admission resolves the exact `(action, target)` capability before selecting repositories; target selection, readiness/Plan prerequisites, parallelism, runner kind, and invalidation come from that policy. `ProductOperationRunner` dispatches by capability runner kind, and `UvRecipeRunner` consumes registry-configured argv/parse/failure policy rather than switching on recipe IDs. `GET /api/capabilities` is the discoverable public projection. Do not add action-specific execution branches to `FleetService`, `fleet_execution`, or React when a capability definition can express the behavior. Dynamic third-party plugin loading is intentionally out of scope.



## Saved workflow / watch flow

```text
WorkflowDefinition (SQLite)
        │
        ├── ordered WorkflowStep(action + typed target)
        │          │
        │          ▼
        │    CapabilityRegistry
        │          │
        │          ▼
        └── WorkflowScheduler → FleetRunManager.start()
                                  │
                                  ▼
                         normal fleet lifecycle
                                  │
                                  ▼
                         WorkflowExecution
                                  │
                    compare completed executions
                                  ▼
              NEW_ISSUES / RESOLVED / IMPROVED / REGRESSED
```

Watch mode never executes subprocesses itself and never owns a second execution lock. Enabled schedules accept only capabilities classified `READ_ONLY`; the SQLite partial unique index permits only one unfinished execution per workflow across API processes. Browser notifications consume the derived health-change value and are presentation only.

## Python and dependency-group campaign flow

```text
PythonTarget                         DependencyGroupTarget
├── DEVELOPMENT                     └── group = dev/test/docs/...
└── MINIMUM_SUPPORTED                         │
        │                                     │
        └────────── CapabilityRegistry ───────┘
                         │
                  CAMPAIGN runner
                         │
              Plan → exact CURRENT Plan
                         │
                       Update
                         │
                  validation/tests
                         │
                  Prepare Review
```

Python minimum-supported previews retain complex `requires-python` repositories as manual-review rows but automatic fleet admission selects only simple lower-bound shapes. Dependency-group previews are derived from current `[dependency-groups]` declarations plus the same pinned `LocalStateReadView` used for targeted Plan state. No Python/group campaign table exists.
