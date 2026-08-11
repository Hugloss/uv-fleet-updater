# Read path

Read truth starts from one transactionally pinned durable cut:

```text
SQLite transaction
  -> LocalStateReadView
  -> JournalReadView
       -> verify canonical Journal hash chain when a new cut is required
       -> build private repository/run indexes
       -> fold each run once
       -> optionally reuse this verified immutable view while the cache key is unchanged
  -> core/projections/*
  -> FleetSnapshot / product read model
  -> API
  -> frontend ReadResource
```

`JournalReadView` is the only contributor-facing Journal read abstraction. The former public `JournalProjectionContext` was removed because it added a conceptual hop without separate authority.

The process-local read cache is **not** another source of truth. It is keyed by journal revision/head hash plus database/WAL file signature and is invalidated by every Journal append. Any detected file change causes a full decode/hash verification before another view can be cached.

Do not:

- query the mutable Journal repeatedly while assembling one response;
- persist readiness/attention/FleetSnapshot as a second truth source;
- let a projection mutate durable state;
- add persistent checkpoints before profiling real replay cost.

Measure current cold/warm behavior with:

```bash
uv run uv-fleet dev projection-profile --samples 10
```
