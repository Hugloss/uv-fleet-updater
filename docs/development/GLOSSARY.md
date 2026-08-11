# Glossary

**OperationReport** — immutable result of one repository operation.

**Journal** — append-only, hash-linked durable writer of operation/run facts; the authoritative operation/run SSOT.

**JournalReadView** — immutable, integrity-verified read cut pinned to a journal revision. It owns private indexes/folds and may be reused only through the disposable revision/file-signature cache.

**JournalReadCache** — process-local derived-state cache for a verified `JournalReadView`. It is never authority and is invalidated when the journal/database/WAL signature changes.

**LocalStateReadView** — one SQLite transactionally consistent cut containing scope + `JournalReadView`.

**CapabilityDefinition** — immutable domain policy defining capability identity, target kind, prerequisites, runner family, safety, and invalidation. Effectful adapters do not live in the definition layer.

**ExecutionCommitBoundary** — mandatory execution boundary that re-proves lease ownership after an adapter returns and immediately before `Journal.commit_operation`.

**ExecutionCoordinator** — runtime admission/cancellation facade over the SQLite execution lease; explicitly owns `ExecutionLeaseHeartbeat`.

**ExecutionLeaseHeartbeat** — managed worker lifecycle that renews an acquired lease. SQLite lease storage itself remains synchronous.

**ErrorKind** — transport-independent semantic category (`INVALID_REQUEST`, `NOT_FOUND`, `CONFLICT`, `INTERNAL`) carried by `FleetDomainError`; HTTP only translates the kind.

**Projection** — pure derived current state; never persisted as a second truth.

**Architecture rule** — executable invariant with a stable rule ID, owner, rationale, and remediation. Use `uv run uv-fleet dev architecture explain <RULE-ID>`.


**ApplicationRuntime** — explicit single process composition root for database/state, execution infrastructure, services and managed background lifecycle.

**FleetRunFailure** — durable structured asynchronous failure fact containing machine code, semantic `ErrorKind`, retryability, failure stage and message.

**WorkflowScheduler** — runtime-owned managed periodic worker. It observes scheduler failures; it does not own workflow domain semantics.

**httpTransport** — frontend owner of raw loopback HTTP, read retry/timeout and request-correlation parsing.

**mutationTransport** — frontend owner of mutation admission, canonical `WriteCommandResult` conversion and diagnostic recording.
