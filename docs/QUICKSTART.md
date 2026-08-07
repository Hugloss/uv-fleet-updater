# Junior quickstart

You do not need to understand the implementation to use uv-fleet-updater safely.

## Remember this

```bash
mani run init
mani run plan      # optional
mani run update
./.mani/uv-fleet-report --action update
```

## First time

```bash
mani run help
mani run status
mani run init
```

If every repository says `READY`, continue.

If a repository says `MANUAL_ACTION_REQUIRED`, read its **Reason** and **Next Action**. Fix that repo manually, then rerun `mani run init`.

Do not use Git reset/stash/rebase just to make the report green.

## Before changing dependencies

```bash
mani run plan
```

This previews resolution. It should not change tracked files.

## Update

```bash
mani run update
```

A good result is either:

```text
Repository Verdict: UPDATED
```

or:

```text
Repository Verdict: UNCHANGED
```

A failed pytest run is intentionally left for you to inspect.

## Review

```bash
./.mani/uv-fleet-report --action update
mani run retry
```

For an updated repository:

```bash
cd path/to/repo
git diff -- uv.lock
uv run --locked pytest
```

If you accept it, commit it using your normal team process. uv-fleet-updater never commits or pushes for you.

## If something failed

Read the exact gate:

```text
Tests: FAILED
Lock Drift: DETECTED
Worktree Invariant: FAILED
Security Audit: VULNERABILITIES_FOUND
Remote State: DIVERGED
```

Then open `docs/TROUBLESHOOTING.md`.

## Commands to avoid until you understand them

```text
uv-fresh
python-pin
uv-rollback
cleanup
```

These are useful, but they intentionally modify or delete state.
