# Code tour

UV Fleet deliberately separates **admission**, **execution**, **facts**, and **read models**.

## Write path: starting a fleet run

```text
React
  ↓ POST /api/fleet/runs
api/routes/fleet.py
  ↓
services/run_manager.py       lifecycle orchestration
  ↓
services/fleet.py             target selection + prerequisites
  ↓
core/capabilities.py          capability policy
  ↓
services/operations.py        execute + commit one operation
  ↓
integrations/product_runner.py
  ↓
engine / recipe / campaign runner
  ↓
runtime/journal.py            immutable fact commit
```

Why the boundaries exist:

- **route** owns HTTP translation only;
- **run manager** owns run lifecycle;
- **fleet service** owns admission/target selection;
- **capability registry** owns extension policy;
- **operation service** owns the operation commit boundary;
- **integration runner** performs external effects;
- **journal** owns immutable durable facts.

## Read path: showing current fleet state

```text
SQLite
  ↓ one transaction
LocalStateReadView
  ↓
JournalReadView
  ↓
core/projections/*
  ↓
FleetSnapshot
  ↓
FastAPI
  ↓
React
```

A projection is not another store. It is a pure answer derived from one pinned database cut.

## Where should my change go?

- New uv command/capability → `core/capabilities.py` + integration runner.
- New historical fact → core model + Journal write contract.
- New current-state view → `core/projections/`.
- New HTTP shape → API schema/model + generated contracts.
- New UI presentation → feature/page + i18n.
- New local coordination behavior → runtime execution coordinator/database boundary.
