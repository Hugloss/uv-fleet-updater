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
