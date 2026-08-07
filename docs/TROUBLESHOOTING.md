# Troubleshooting by state

Use the report's `Reason` and `Next Action` first. This page explains common states.

## DIRTY

The repository had local changes before preparation.

```bash
git status
```

Decide yourself whether those changes should be committed, preserved, or discarded. The updater will not stash/reset them.

## Remote State: UNAVAILABLE

The fleet could not fetch or compare the configured remote. Remote network operations are bounded by `UV_FLEET_GIT_TIMEOUT` (30 seconds by default), so an unreachable host or stuck authentication flow becomes a report instead of hanging forever.

Check the remote first:

```bash
git remote -v
git fetch --prune
```

Then fix authentication/network access or, when a slower remote is expected, explicitly increase the timeout before rerunning `init`.

## AHEAD

Your default branch contains local commits that are not on its upstream.

Review them and push or otherwise resolve them using your team workflow. The updater will not push.

## DIVERGED

Local and remote default branches both contain unique commits.

Resolve the divergence manually. The updater deliberately does not choose merge vs rebase.

## WRONG_UPSTREAM / NO_UPSTREAM

`init` may create the obvious missing upstream when it is safe. A wrong upstream is not rewritten automatically because it may be intentional.

## uv.lock MISSING or INVALID

`init` does not create a missing lockfile. Create/review it explicitly in the repository, commit it, then rerun `init`.

An invalid lock means `uv lock --check` says the committed lock does not match project inputs.

## Tests FAILED during init

This is a baseline failure. It existed before dependency updating.

Fix the repository until:

```bash
uv run --locked pytest
```

returns success, then rerun `init`.

## Tests FAILED after update

The updater leaves `uv.lock` changed so you can investigate.

```bash
git diff -- uv.lock
uv run --locked pytest
```

If you want to discard the dependency update and `uv.lock` is the only change:

```bash
mani run uv-rollback
```

## Worktree Invariant FAILED

Something besides `uv.lock` changed during the update. The report lists the files.

This often means tests or generators write tracked snapshots/files. Review those changes manually. The updater does not decide whether they are legitimate.

## Lock Drift DETECTED

`uv.lock` changed after the explicit `uv lock --upgrade` phase. This violates the deterministic contract.

Do not commit the result until you understand which later command modified the lock.

## Security Audit UNAVAILABLE

The audit command exists but its service/network request could not complete.

If `UV_FLEET_REQUIRE_AUDIT=true`, this blocks success. Fix network/service access and retry.

## Security Audit VULNERABILITIES_FOUND

The resolved dependency set contains reportable vulnerabilities/adverse statuses. Inspect `uv audit --frozen` directly for details.

## Python pin required

When fleet policy requires `.python-version`:

```bash
mani run python-status
mani run python-pin version=3.12
```

Review/commit `.python-version`, then rerun `init`.

## uv too old

```bash
mani run uv-doctor
```

Upgrade uv until the fleet minimum and required capabilities pass.
