# Code tour

UV Fleet separates **admission**, **fleet lifecycle**, **one-repository execution**, **facts**, and **read models**.

## Write path

```text
React
  ↓ POST /api/fleet/runs
api/routes/fleet.py
  ↓
services/run_manager.py          fleet domain lifecycle + target capture
  ↓
services/fleet.py                capture one state cut + request admission
  ↓
services/capability_admission.py + target_selection.py
  ↓
core/capability_model.py         capability contract
core/capability_*_definitions.py narrow capability-family definitions
core/capability_registry.py      registry composition/resolution
  ↓
runtime/execution/run_supervisor.py  owned background task lifecycle
  ↓
services/capability_executor.py  typed adapter + owner re-check + commit
  ↓
engine / recipe / campaign / migration adapter
  ↓
runtime/journal.py               immutable fact commit
```

Ownership:

- route: HTTP translation only;
- FleetRunManager: domain lifecycle of one fleet run;
- RunExecutionSupervisor: owned process-local background task lifetime;
- FleetService: capture the durable state cut and delegate admission;
- FleetTargetSelector/FleetCapabilityAdmission: which repositories may run and why;
- Capability Registry: one immutable definition for metadata, runner, selector, prerequisites and invalidation policy;
- CapabilityExecutor: invoke one typed adapter, re-prove execution ownership, then commit its report;
- engine/adapters: external Git/uv effects;
- Journal: immutable durable operation/run facts.

## Read path

```text
SQLite
  ↓ one transaction
LocalStateReadView
  ↓
JournalReadView
  ↓ request-local indexed/folded cut
JournalProjectionContext
  ↓
core/projections/*
  ↓
FleetSnapshot / product projections
  ↓
FastAPI
  ↓
ApiClientProvider + runtime contracts
  ↓
focused feature hooks
  ↓
app page composition
```

A projection is not another store. It is a pure answer derived from one pinned database cut.

## Where should my change go?

- New uv command/capability → owning `core/capability_*_definitions.py` module + typed engine/adapter.
- New historical fact → core model + Journal write contract.
- New current-state view → `core/projections/`.
- New HTTP shape → API model/route + generated contracts.
- New feature UI data → one focused feature hook through `ApiClientProvider`; shared business logic → `domain`; app-global lifecycle only → `app` provider. Do not create aggregator/controller hooks.
- New execution coordination rule → `runtime/execution/` behind `ExecutionCoordinator`.
