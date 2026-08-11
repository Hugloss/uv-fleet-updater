# SSOT rules

## Durable facts

- `LocalDatabase` is the single application database.
- `Journal` is the only writer of operation and fleet-run facts; facts remain append-only and hash-linked.
- `OperationReport.reason_code` is the historical machine reason.
- fleet events reference operation IDs instead of copying verdict/reason/policy fields.
- captured fleet targets are immutable.

## Current state

- current/stale operation state is derived from journal chronology.
- readiness derives only from the current Init report + freshness.
- attention/review/summary/provenance are pure projections.
- one snapshot must derive from one pinned `LocalStateReadView`.
- `JournalReadView` is the only contributor-facing Journal read cut; its private indexes/cache are disposable derived state.
- a cached read view is reusable only while its verified journal head and database/WAL signature remain current.

## Identity and policy

- repository ID derives deterministically from canonical path.
- historical repository IDs must never be reassigned by mutable metadata.
- `PolicySnapshot` records effective values and their sources for the exact operation.
- policy IDs are deterministic from policy contents.

## Runtime coordination

- SQLite execution lease coordinates concurrent processes but is not business-state truth.
- `ExecutionCommitBoundary` revalidates lease ownership immediately before adapter results enter the Journal.
- `ExecutionLeaseHeartbeat` belongs to execution lifecycle; `SQLiteExecutionLeaseStore` owns synchronous persistence only.
- lease heartbeats/cancel flags do not advance durable state revision.
- lifecycle truth remains the journal event stream.
