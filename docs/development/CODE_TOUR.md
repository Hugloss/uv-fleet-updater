# Code tour

UV Fleet separates **process composition**, **admission**, **fleet lifecycle**, **one-repository execution**, **facts**, and **read models**.

`src/uv_fleet/application.py::ApplicationRuntime` is the only process composition root. FastAPI dependency functions resolve its fields; stateful CLI commands build the same runtime and close it. Developer architecture/capability introspection remains state-free.

## Write path

```text
React
  ↓ POST /api/fleet/runs
api/routes/fleet_runs.py        FleetRun HTTP translation only
  ↓
services/run_manager.py          idempotent run identity + one CAS admission + submission
  ↓
services/fleet_admission.py      one SQLite safety/Fleet-state observation + immutable plan
  ↓
services/fleet.py                target selection from the captured LocalStateReadView
  ↓
services/capability_admission.py + target_selection.py
  ↓
core/capability_model.py         capability contract
core/capability_*_definitions.py narrow capability-family definitions
core/capability_registry.py      registry composition/resolution
  ↓
runtime/execution/run_supervisor.py  owned background task lifecycle
  ↓
services/capability_executor.py  typed adapter resolution + execution
  ↓
engine / recipe / focused campaign / migration adapter
  ↓
runtime/execution/commit_boundary.py owner re-check + guarded commit
  ↓
runtime/journal.py               immutable fact commit
```

Ownership:

- route: HTTP translation only;
- FleetRunManager: idempotent FleetRun identity, one admission CAS attempt, cancellation/query/submission; it does not reconstruct or retry admission observations;
- FleetAdmissionPlanner: one SQLite observation for Runtime Safety Cut + durable Fleet state, followed by target selection from that captured state;
- RunExecutionSupervisor: owned process-local background task lifetime;
- FleetService: Fleet snapshot projection and target selection from a caller-supplied durable state cut;
- FleetTargetSelector/FleetCapabilityAdmission: which repositories may run and why;
- Capability Registry: one immutable definition for metadata, runner, selector, prerequisites and invalidation policy;
- CapabilityExecutor: invoke one typed adapter and pass its result to the guarded commit boundary;
- ExecutionCommitBoundary: re-prove execution ownership immediately before the Journal commit;
- engine/adapters: external Git/uv effects; `CampaignRunner` is only a thin router to focused Python/group/review owners;
- Journal: immutable durable operation/run facts; failed asynchronous runs persist `FleetRunFailure`, not an exception string.
- WorkflowScheduler: runtime-owned non-daemon periodic worker; WorkflowService contains no threading lifecycle.

## Read path

```text
SQLite
  ↓ one transaction
LocalStateReadView
  ↓
JournalReadView
  ↓ integrity-verified immutable cut with private indexes/folds
core/projections/*
  ↓
FleetSnapshot / product projections
  ↓
FastAPI
  ↓
ApiClientProvider + runtime contracts
  -> createApiClient endpoint map
  -> httpTransport / mutationTransport policy owners
  ↓
focused feature hooks
  ↓
app page composition
```

A projection is not another store. It is a pure answer derived from one pinned database cut. `JournalReadView` may reuse a previously verified immutable cut only while its revision/head/file signature remains current.

## Where should my change go?

- New uv command/capability → owning `core/capability_*_definitions.py` module + typed engine/adapter.
- New historical fact → core model + Journal write contract.
- New current-state view → `core/projections/`.
- New HTTP shape → API model/route + generated contracts.
- New feature UI data → one focused feature hook through `ApiClientProvider`; shared business logic → `domain`; app-global lifecycle only → `app` provider. Do not create aggregator/controller hooks.
- New execution coordination rule → `runtime/execution/` behind `ExecutionCoordinator`.


## Fleet HTTP route ownership

The public `/api/fleet/...` URL family is deliberately implemented by focused modules rather than one `fleet.py` router: `fleet_snapshot.py`, `fleet_runs.py`, `fleet_campaigns.py`, `fleet_command_center.py`, `fleet_security.py`, and `fleet_migration.py`. Splitting implementation ownership does not require changing the public URL hierarchy. Do not restore a broad route aggregator merely to reduce imports in `api/app.py`.
