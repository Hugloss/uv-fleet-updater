# Safety

UV Fleet is local-first and binds its backend to loopback only.

Execution safety relies on:

- SQLite cross-process execution admission through `ExecutionCoordinator`;
- cancellable process groups for external Git/uv commands;
- Git/worktree invariants before and after mutation;
- immutable captured fleet targets;
- current Plan/readiness prerequisites for mutating campaigns;
- validation/tests/audit policies after dependency updates;
- local-only Prepare Review branches/commits with no push.

If an operation needs attention, fix the repository and use the guided recheck flow rather than manually editing UV Fleet state.

## Prove before mutate

UV Fleet fails closed before external effects. After restart reconciliation, `SystemInvariantAuditor` must produce a healthy cut and `RuntimeSafetyService` records `PROVEN_SAFE` before direct execution, FleetRun admission, workflow start, or periodic workflow mutation may proceed. A failed proof puts the process in degraded safe mode: read surfaces and evidence/recovery tooling remain available, but effect admission raises `RUNTIME_SAFETY_BLOCKED`.

The proof is a **revision-bound safety proof**: it records the durable state revision and Journal revision that were stable for the complete audit. A **stale proof** is never accepted as current authority. Admission refreshes it when the durable revision changed, then SQLite compare-and-set verifies the same revision before work is claimed. Fleet admission commits **lease + RUN_ADMITTED** atomically against that revision. Lease ownership acquire/release advances the safety revision; heartbeat timestamps do not.

Health and Recovery refresh this proof from durable facts. They do not repair corruption automatically. A degraded startup also leaves periodic workflow scheduling stopped for the lifetime of that process; restart the application after recovery to resume background scheduling.

**Rejected:** fail-open startup, automatic corruption repair, force-fix startup hooks, per-feature safety bypasses, or converting invariant findings into warnings merely to keep mutations available.
