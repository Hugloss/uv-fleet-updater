# Glossary

**OperationReport** — immutable result of one repository operation.

**Journal** — append-only durable writer of operation/run facts.

**JournalReadView** — immutable projection reader pinned to a journal cut.

**LocalStateReadView** — one SQLite transactionally consistent cut containing scope + journal.

**Capability** — registered execution policy defining target kind, prerequisites, runner, safety, and invalidation.

**ExecutionCoordinator** — runtime admission/heartbeat/cancellation façade over the SQLite lease.

**Projection** — pure derived current state; never persisted as a second truth.
