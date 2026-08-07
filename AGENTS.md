# AGENTS.md — safe agent rules for uv-fleet-updater

This file is written for coding/AI agents and junior automation agents.

## Mission

Use `uv-fleet-updater` to inspect, prepare, update, and verify Python/uv repositories **without destroying developer work or silently changing Git history**.

The default test contract is:

```bash
uv run --locked pytest
```

## Core rule

**Stop and report ambiguity. Do not repair risky Git states automatically.**

A `MANUAL_ACTION_REQUIRED` result is a successful safety outcome. Do not work around it with destructive Git commands.

Use the public `mani` tasks instead of bypassing the safety runner. In particular, do not replace `mani run update` with ad-hoc fleet loops around `uv lock --upgrade`, and do not replace cleanup tasks with direct destructive `git clean` calls.

## Required workflow for dependency updates

When the user asks to update dependencies across the fleet:

```bash
mani run init
```

1. Read every non-READY result.
2. Do not bypass dirty/ahead/diverged/wrong-upstream states.
3. If the user has asked you to fix repository code/config, make the necessary safe changes using normal repository instructions.
4. Rerun `mani run init` until affected repositories are `READY`.
5. Optionally run `mani run plan` when preview is useful.
6. Run `mani run update` only after the baseline is ready.
7. Review `./.mani/uv-fleet-report --action update` and `mani run retry`.
8. Investigate `FAILED` repos individually.

## Commands agents may run for inspection without extra permission

```text
mani run help
mani run status
mani run git-ready
mani run git-status
mani run git-changed
mani run python-status
mani run uv-doctor
mani run uv-outdated
mani run policy
mani run plan
mani run report
mani run retry
mani run cleanup-preview
mani run uv-diff
```

Notes:

- `git-ready`/`status` may fetch remote metadata but do not intentionally change tracked project files.
- `plan` may build/sync ignored environment state while proving the baseline, but it must not change tracked files or `uv.lock`.

## Commands requiring clear task intent

Run these only when the user's task calls for the corresponding mutation:

```text
mani run init
mani run update
mani run verify
mani run uv-update-package ...
mani run uv-update-group ...
mani run uv-update-lock
mani run uv-sync
mani run uv-recreate-env
mani run verify-lowest
```

`init` may switch a **clean** repo to its default branch and fast-forward a branch that is only behind. That is allowed by the tool's safety contract.

## Commands requiring explicit human intent

Do not invoke these merely to make a failing run pass:

```text
mani run python-pin version=...
mani run uv-fresh
mani run uv-rollback
mani run cleanup-interactive
mani run cleanup
```

`cleanup` executes `git clean -fdX` and can delete ignored `.env`, local credentials, IDE state, caches, and other local-only files.

## Forbidden autonomous actions

Never run any of the following to bypass a fleet safety gate unless the user explicitly requests that exact Git operation and it is appropriate for the repository:

```text
git reset --hard
git clean -fdx
git stash
git stash pop
git rebase
git push
git push --force
git push --force-with-lease
git commit
git merge (to resolve divergence)
```

Never delete a developer's local changes to make `init` report READY.

Never automatically create commits or pull requests. That is outside this project's scope.

## Deterministic update invariants

Treat these as hard acceptance criteria:

```text
HEAD Invariant: PASSED
Worktree Invariant: PASSED
Lock Drift: NONE
Lockfile: VALID
Environment: VALID
Tests: PASSED
```

During a normal update:

- `uv lock --upgrade` is the explicit resolution phase;
- `pyproject.toml` must remain unchanged;
- the default branch and `HEAD` must remain unchanged;
- only `uv.lock` may become Git-visible;
- `uv.lock` must not change after resolution;
- later commands must use the resolved lock;
- a failed update remains visible for diagnosis.

If an invariant fails, report it. Do not hide it or auto-revert it.

## Handling common verdicts

### READY

Safe to proceed to plan/update.

### UPDATED

Review the dependency diff. Do not commit/push unless the user explicitly asks for that separate action.

### UNCHANGED

No dependency update was required and verification passed.

### FAILED

Inspect the named failed gate and listed changed packages/files. Preserve evidence unless the user chooses rollback.

### MANUAL_ACTION_REQUIRED

Stop automated dependency mutation for that repo. Explain the Reason and Next Action.

## Python policy

Use:

```bash
mani run python-status
```

Do not create/change `.python-version` automatically. `python-pin` is an explicit configuration change and should be reviewed/committed separately.

## Lower-bound testing

`mani run verify-lowest` is optional and mainly useful for libraries. It uses an isolated Git worktree. Do not substitute it for the normal update verification.

## Installation safety

Do not install this package into an arbitrary workspace merely because it is available. Run `install.sh` only when the user intends that workspace to be managed by uv-fleet-updater. The installer edits the workspace mani configuration and copies files under `.mani/`, but it does not modify individual application repositories.

## When modifying uv-fleet-updater itself

1. Prefer native Git/uv/mani behavior over custom reimplementations.
2. Keep dependencies for helper scripts in the Python standard library.
3. Never parse private `uv.lock` package structure for reporting; use PEP 751 export.
4. Every new mutation must have a named safety gate or clear explicit intent.
5. Every safety change needs a regression test.
6. Run:

```bash
make check
make test
```

7. Update `README.md`, `docs/`, `CHANGELOG.md`, and `VERSION` when behavior changes.

## Safe implementation philosophy

Prefer this:

```text
inspect → validate → explicit mutation → validate → explain
```

over this:

```text
mutate → guess → repair → hide differences
```
