# Code tour

UV Fleet separates **admission**, **fleet lifecycle**, **one-repository execution**, **facts**, and **read models**.

## Write path

```text
React
  ↓ POST /api/fleet/runs
api/routes/fleet.py
  ↓
services/run_manager.py          fleet lifecycle + parallel orchestration
  ↓
services/fleet.py                target selection + prerequisites
  ↓
core/capabilities.py             capability policy
  ↓
services/capability_executor.py  execute + commit one repository result
  ↓
engine / recipe / campaign / migration adapter
  ↓
runtime/journal.py               immutable fact commit
```

Ownership:

- route: HTTP translation only;
- FleetRunManager: lifecycle of one fleet run;
- FleetService: which repositories may run and why;
- Capability Registry: extension/admission policy;
- CapabilityExecutor: perform one resolved capability and commit its report;
- engine/adapters: external Git/uv effects;
- Journal: immutable durable operation/run facts.

## Read path

```text
SQLite
  ↓ one transaction
LocalStateReadView
  ↓
JournalReadView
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

- New uv command/capability → `core/capabilities.py` + owning typed engine/adapter.
- New historical fact → core model + Journal write contract.
- New current-state view → `core/projections/`.
- New HTTP shape → API model/route + generated contracts.
- New feature UI data → one focused feature hook through `ApiClientProvider`; shared business logic → `domain`; app-global lifecycle only → `app` provider. Do not create aggregator/controller hooks.
- New execution coordination rule → `runtime/execution/` behind `ExecutionCoordinator`.
