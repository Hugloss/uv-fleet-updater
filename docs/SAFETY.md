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
