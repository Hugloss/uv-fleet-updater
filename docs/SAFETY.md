# Safety model

The tool is intentionally conservative. It is designed to stop and explain rather than guess.

## Normal update invariants

A successful normal update must satisfy all of these:

1. repository began clean;
2. repository was on the configured/default branch;
3. local default branch matched its upstream;
4. baseline lock/environment/tests passed;
5. the branch and `HEAD` stayed unchanged;
6. `pyproject.toml` stayed unchanged;
7. `uv.lock` was the only Git-visible file allowed to change;
8. after `uv lock --upgrade`, the lock hash never changed again;
9. `uv sync --locked` succeeded;
10. `uv lock --check` succeeded;
11. `uv sync --check` succeeded;
12. audit policy passed;
13. `uv run --locked pytest` passed.

Breaking any invariant changes the repository verdict to `FAILED` or `MANUAL_ACTION_REQUIRED`.

## Why failed updates are left in place

If pytest fails after `uv.lock` changes, automatically reverting the lock would destroy the evidence needed to diagnose the regression.

The tool therefore leaves the change. The next update run will see the dirty repo and refuse to update it again.

If you decide to discard an update and `uv.lock` is the sole change:

```bash
mani run uv-rollback
```


## Execution admission and cancellation

Direct CLI operations and fleet operations compete for one renewable SQLite execution lease. Admission is atomic across processes, so a check-then-run race cannot allow two supported execution paths to mutate repositories concurrently. Lease heartbeat/release traffic is coordination-only and does not alter snapshot state revisions.

Fleet cancellation is a canonical lifecycle transition (`RUN_CANCEL_REQUESTED` → `RUN_CANCELLED`). The active engine subprocess is started in its own process group and cancellation terminates that group before the run becomes `CANCELLED`. An interrupted repository operation does not commit an `OperationReport`, so cancellation cannot publish a half-finished result as canonical history.

If an execution owner crashes, another process may recover admission only after the owner PID is no longer live or its renewable lease has expired. Restart recovery respects a still-live owner instead of manufacturing a second execution authority.

## Git operations the tool never performs automatically

- commit;
- push;
- force-push;
- reset;
- stash;
- rebase;
- merge divergent histories;
- resolve conflicts.

## Cleanup warning

`git clean -fdX` means **delete everything Git ignores**. That can include local secrets or developer files.

Always preview:

```bash
mani run cleanup-preview
```

Agents must not run destructive cleanup without explicit human instruction.
