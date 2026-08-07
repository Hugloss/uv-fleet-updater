# uv-fleet-updater

**A safe, deterministic, local dependency updater for many Python/uv repositories.**

It gives you a Dependabot-like maintenance loop on your own machine:

- prepare every repository;
- prove the current code already passes before changing dependencies;
- preview available dependency upgrades;
- update `uv.lock` deterministically;
- rebuild the environment from that exact lock;
- audit dependencies;
- run `pytest`;
- report exactly what changed and which repositories need a person.

`mani` is the fleet runner. `uv` remains the dependency resolver. Git remains the source of truth.

## The 30-second version

After installation, remember these three commands:

```bash
mani run init
mani run plan      # optional preview
mani run update
```

Then review the fleet result:

```bash
./.mani/uv-fleet-report --action update
```

If you are unsure what to do:

```bash
mani run help
```

## Why use this?

When you maintain many Python repositories, dependency work is repetitive and easy to do inconsistently. One repo may be on a feature branch, another may have a stale `main`, another may already have failing tests, and another may resolve a new dependency but fail after sync.

`uv-fleet-updater` turns that into one repeatable contract:

```text
clean default branch
        ↓
known-good baseline
        ↓
explicit dependency resolution
        ↓
locked environment sync
        ↓
security audit
        ↓
pytest
        ↓
strict Git/lock invariants
        ↓
clear verdict
```

### The main gains

**You know whether the repo was healthy before the update.** A pre-existing pytest failure is not blamed on a dependency upgrade.

**Only one normal phase may change dependency resolution.** `uv lock --upgrade` resolves; later steps use `--locked`/`--frozen` behavior.

**Only `uv.lock` may change during a normal dependency update.** If tests, generators, or tools modify another Git-visible file, the update fails its worktree invariant.

**The resolved lock cannot drift later.** The updater hashes `uv.lock` immediately after resolution and verifies that sync, audit, and pytest did not change it.

**You get one fleet report instead of inspecting every repo manually.** The report separates `UPDATED`, `UNCHANGED`, `FAILED`, and `MANUAL_ACTION_REQUIRED`.

**It remains local and conservative.** It does not automatically commit, push, rebase, reset, stash, resolve conflicts, or open pull requests.

## What it does not replace

This tool replaces much of the *local version-update workflow* of Dependabot. It does not replace hosted GitHub features such as always-on vulnerability notifications, pull-request creation, cloud scheduling, or organization security dashboards.

That separation is intentional.

---

# Beginner workflow

## Step 0 — see the fleet without changing tracked files

```bash
mani run status
```

This tells you which repositories are already ready and which need attention.

## Step 1 — initialize / prepare

```bash
mani run init
```

`init` is the safety gate. It may safely switch a **clean** repository to its remote default branch and fast-forward a branch that is only behind. It then proves the existing lock, environment, Python selection, audit capability, and pytest baseline.

Keep fixing repositories marked:

```text
Repository Verdict: MANUAL_ACTION_REQUIRED
```

and rerun:

```bash
mani run init
```

until they report:

```text
Repository Verdict: READY
```

## Step 2 — preview the upgrade

```bash
mani run plan
```

`plan` uses a dry-run resolution. It must not change tracked files or `uv.lock`.

This step is optional but recommended when learning the tool or when the fleet is large.

## Step 3 — update

```bash
mani run update
```

The deterministic update sequence is:

```text
Git readiness
→ baseline uv lock --check
→ baseline uv sync --locked
→ baseline uv sync --check
→ baseline uv run --locked pytest
→ PEP 751 dependency snapshot
→ uv lock --upgrade
→ capture resolved uv.lock hash
→ uv sync --locked
→ uv lock --check
→ uv sync --check
→ uv audit --frozen (when supported)
→ uv run --locked pytest
→ verify uv.lock hash did not drift
→ verify HEAD did not change
→ verify only uv.lock changed
→ second PEP 751 snapshot
→ dependency diff
→ final verdict + JSON report
```

## Step 4 — review the result

```bash
./.mani/uv-fleet-report --action update
```

Example:

```text
Fleet Verdict: ATTENTION_REQUIRED
Repositories: 8
UPDATED: 5
UNCHANGED: 1
FAILED: 1
MANUAL_ACTION_REQUIRED: 1

Repository   Verdict                 Remote       uv.lock    Worktree  Lock Drift  Audit   Tests
api          UPDATED                 UP_TO_DATE   CHANGED    PASSED    NONE        PASSED  PASSED
worker       UNCHANGED               UP_TO_DATE   UNCHANGED  PASSED    NONE        PASSED  PASSED
scheduler    FAILED                  UP_TO_DATE   CHANGED    PASSED    NONE        PASSED  FAILED
legacy       MANUAL_ACTION_REQUIRED  DIVERGED     UNCHANGED  NOT_RUN   NOT_RUN     NOT_RUN NOT_RUN
```

List only repositories that still need work:

```bash
mani run retry
```

Or create a plain repository-name file for scripting:

```bash
./.mani/uv-fleet-report \
  --action update \
  --retry-file /tmp/uv-fleet-retry.txt
```

---

# How to read a repository result

A repository gets two top-level states.

## Execution Status

Did the workflow itself run?

- `COMPLETED` — the workflow reached its normal end;
- `BLOCKED` — a precondition prevented it from running safely;
- `FAILED` — the operation itself failed.

## Repository Verdict

Is the repository in the state we want?

- `READY` — safe baseline/verification passed;
- `UPDATED` — dependencies changed and all gates passed;
- `UNCHANGED` — no dependency update was needed and all gates passed;
- `FAILED` — the operation ran but a verification/invariant failed;
- `MANUAL_ACTION_REQUIRED` — the tool deliberately refused to guess or repair something risky.

A successful command can therefore still produce a failed repository verdict. That is deliberate:

```text
Execution Status: COMPLETED
Repository Verdict: FAILED
Tests: FAILED
```

The updater completed its job and correctly discovered that the resulting repository is not acceptable.

## Determinism gates

Normal updates explicitly report:

```text
HEAD Invariant: PASSED
Worktree Invariant: PASSED
Lock Drift: NONE
```

These mean:

- **HEAD Invariant** — no commit/branch movement happened during dependency resolution and verification;
- **Worktree Invariant** — `uv.lock` is the only Git-visible file allowed to change;
- **Lock Drift** — `uv.lock` remained byte-for-byte the same after the explicit resolution phase.

---

# Installation

Requirements:

- Bash;
- Git;
- Python 3.11+ (standard library only for the helper scripts);
- `uv` (fleet minimum defaults to `0.10.0`, plus capability checks);
- `mani`;
- every managed repo is a Python project with a root `pyproject.toml`;
- every managed repo can run `uv run --locked pytest` successfully.

Install into the directory that contains/manages your repositories:

```bash
./install.sh /path/to/workspace
```

If no mani config exists, the installer runs `mani init`. It copies the reusable files under `.mani/`, imports the task file into the existing mani config, validates it, and runs `mani refresh` unless disabled:

```bash
./install.sh /path/to/workspace --no-refresh
```

The installer never copies scripts into individual application repositories.

After installing:

```bash
cd /path/to/workspace
mani run help
mani run status
mani run init
```

## Repository discovery

Repository discovery belongs to `mani`, not this project:

```bash
mani init
mani refresh
mani sync
```

`mani` can also scaffold from supported remote sources such as a GitHub organization and refresh that source later.

---

# Git safety model

`uv-fleet-updater` automatically handles only low-risk Git operations.

## It may do automatically during `init`

- fetch/prune the selected remote;
- discover the remote default branch;
- switch a **clean** repository to that branch;
- create the obvious upstream mapping when missing;
- fast-forward when local is only behind remote.

## It deliberately refuses to automate

- dirty working trees;
- local commits that are ahead of the remote;
- diverged branches;
- ambiguous remotes/default branches;
- merge conflicts;
- stash/pop;
- reset;
- rebase;
- commit;
- push or force-push.

Those states produce `MANUAL_ACTION_REQUIRED`.

Useful Git tasks:

```bash
mani run git-ready
mani run git-prepare
mani run git-status
mani run git-changed
mani run uv-diff
```

---

# Python and uv toolchain baseline

Inspect Python/tooling:

```bash
mani run python-status
mani run uv-doctor
```

The report includes:

```text
requires-python: >=3.12
.python-version: 3.12
Selected Python: 3.12.x
Fleet Minimum uv: 0.10.0
Repository uv Requirement: >=...
```

The updater uses `.python-version` when a repo has one, but does not create it automatically by default.

To make Python pins mandatory for the fleet:

```yaml
env:
  UV_FLEET_REQUIRE_PYTHON_PIN: "true"
```

To explicitly pin clean repositories:

```bash
mani run python-pin version=3.12
```

`python-pin` changes `.python-version`, so review and commit it separately before running `init` again.

Repositories may also use uv's native requirement:

```toml
[tool.uv]
required-version = ">=0.10.0"
```

The fleet additionally has its own minimum:

```yaml
UV_FLEET_MIN_UV_VERSION: "0.10.0"
```

Capability checks remain authoritative because uv features can matter more than the version string alone.

---

# Dependency reporting

The updater does **not** parse uv's private `uv.lock` structure to explain package changes.

Before and after resolution it exports the frozen dependency set as standardized PEP 751 `pylock.toml`, then compares those temporary snapshots.

Reports distinguish:

- direct dependency changes;
- transitive dependency changes;
- additions;
- removals;
- version changes;
- source changes (index/VCS/directory/archive source);
- artifact changes (wheel/sdist/hash metadata);
- artifact-only changes where the version stayed the same.

Example:

```text
Dependency Change Summary
  Packages Changed: 7
  Direct Changed: 2
  Transitive Changed: 5
  Added: 0
  Removed: 0
  Version Changes: 6
  Source Changes: 0
  Artifact Changes: 6
  Artifact-only Changes: 0

Changed Packages
  fastapi [direct]: 0.116.1 -> 0.117.0 (VERSION,ARTIFACT)
  anyio [transitive]: 4.9.0 -> 4.10.0 (VERSION,ARTIFACT)
```

Temporary snapshots live outside the repository lifecycle and are removed after the comparison.

---

# Resolution policy

Show the effective policy:

```bash
mani run policy
```

Reports include:

```text
Resolution Strategy: highest
Pre-release Policy: if-necessary-or-explicit
Exclude Newer: 3 days
Index Policy: PROJECT_CONFIGURED
```

Fleet overrides are optional:

```yaml
env:
  UV_FLEET_RESOLUTION: ""
  UV_FLEET_PRERELEASE: ""
  UV_FLEET_EXCLUDE_NEWER: "3 days"
```

An empty fleet value means normal uv/project/user configuration is inherited.

## Lower-bound verification for libraries

Libraries that publish broad lower bounds can optionally test them in an isolated Git worktree:

```bash
mani run verify-lowest
```

This runs a separate `lowest-direct` resolution and pytest without replacing the real repository's `uv.lock` or `.venv`.

It is intentionally outside the normal application update flow.

---

# Security

Audit the frozen dependency set:

```bash
mani run uv-audit
```

Audit states are explicit:

- `PASSED`;
- `VULNERABILITIES_FOUND`;
- `UNAVAILABLE` (for example vulnerability-service/network failure);
- `NOT_SUPPORTED`;
- `NOT_RUN`.

Default policy:

```yaml
UV_FLEET_REQUIRE_AUDIT: "false"
UV_FLEET_FAIL_ON_AUDIT: "true"
UV_FLEET_AUDIT_TIMEOUT: "20"
UV_FLEET_GIT_TIMEOUT: "30"
```

So a supported audit that finds vulnerabilities fails an update, while an older uv without audit capability does not block unless audit capability is explicitly required. Audit calls are time-bounded by default so a vulnerability-service/network problem cannot hang the fleet indefinitely. Git remote checks are also bounded (`UV_FLEET_GIT_TIMEOUT`, 30 seconds by default), so an unreachable remote becomes a clear readiness failure instead of an endless wait.

Optional malware checking:

```bash
mani run update UV_FLEET_MALWARE_CHECK=true
```

Optional dependency cooldown:

```bash
mani run plan UV_FLEET_EXCLUDE_NEWER='3 days'
mani run update UV_FLEET_EXCLUDE_NEWER='3 days'
```

Export CycloneDX SBOMs:

```bash
mani run uv-sbom
```

SBOMs and reports live outside managed repositories.

---

# Reports and run IDs

Reports default to:

```text
$XDG_STATE_HOME/uv-fleet-updater/<workspace-id>/
```

or:

```text
~/.local/state/uv-fleet-updater/<workspace-id>/
```

Override:

```bash
mani run update UV_FLEET_REPORT_DIR=/tmp/fleet-reports
```

Every report contains a `run_id`, tool versions, Python selection, effective policy, Git state, dependency diff, invariants, validation results, reason, and next action.

For external automation you may provide a stable run ID:

```bash
mani run update UV_FLEET_RUN_ID=my-maintenance-2026-08-07
```

Aggregate formats:

```bash
./.mani/uv-fleet-report --action update
./.mani/uv-fleet-report --action update --format markdown
./.mani/uv-fleet-report --action update --format json
```

The reporter selects the most recent `run_id` by default, so stale per-repository files from an older run are not mixed into today's fleet verdict. Advanced usage can select `--run-id <id>` explicitly or use `--all-runs` for diagnostics.

---

# Targeted updates

Update one package through the full deterministic pipeline:

```bash
mani run uv-update-package package=requests
```

Or:

```bash
mani run uv-update-package package='requests==2.33.0'
```

Update one dependency group when supported by the installed uv:

```bash
mani run uv-update-group group=dev
```

Lock-only lower-level update:

```bash
mani run uv-update-lock
```

Prefer `mani run update` for normal maintenance because it also syncs, audits, tests, checks drift, and reports the resulting dependency graph.

---

# Environment and recovery

```bash
mani run uv-check
mani run test
mani run verify
mani run uv-sync
mani run uv-recreate-env
```

`uv-recreate-env` removes `.venv` then recreates it from the existing lock.

A deliberately stronger recovery command exists:

```bash
mani run uv-fresh
```

It removes `.venv` and `uv.lock` and resolves from scratch. **Do not use it as the normal dependency-update command.**

## Safe rollback

If a failed update leaves **only `uv.lock` changed**:

```bash
mani run uv-rollback
```

The rollback refuses to run when any other Git-visible file is changed.

---

# Cleanup

Preview first:

```bash
mani run cleanup-preview
```

Equivalent to:

```bash
git clean -ndX
```

Interactive cleanup:

```bash
mani run cleanup-interactive
```

Explicit destructive cleanup:

```bash
mani run cleanup
```

Equivalent to:

```bash
git clean -fdX
```

**Important:** `-X` removes all ignored files and directories. Ignored `.env`, credentials, IDE state, or developer-only files can therefore be deleted. Agents must never run `cleanup` automatically.

The project never uses lowercase `git clean -x`.

---

# Command safety map

## Green — inspection / preview

Safe default commands for people and agents:

```text
help
status
git-ready
git-status
git-changed
python-status
uv-doctor
uv-outdated
policy
plan
report
retry
cleanup-preview
uv-diff
```

Some read-only commands may fetch remote metadata or create temporary/ignored environment state, but they do not intentionally modify tracked project files.

## Yellow — controlled mutation

Run intentionally:

```text
init              safe Git preparation + baseline environment sync
update            dependency update; only uv.lock may change
verify            environment sync + checks/tests
uv-update-package
uv-update-group
uv-update-lock
uv-sync
uv-recreate-env
verify-lowest      temporary isolated worktree
```

## Red — explicit recovery/destructive commands

Never run casually or automatically:

```text
python-pin         changes .python-version
uv-fresh           deletes .venv and uv.lock before re-resolving
uv-rollback        discards the update-produced uv.lock change
cleanup-interactive
cleanup            deletes all Git-ignored paths
```

See [docs/SAFETY.md](docs/SAFETY.md) and [AGENTS.md](AGENTS.md).

---

# Workspace / monorepo support

uv workspaces share one lockfile. The updater detects a root `[tool.uv.workspace]` table and can include all members for sync/export.

```yaml
UV_FLEET_WORKSPACE_MODE: auto
```

Modes:

- `auto` — all packages when a workspace root is detected;
- `all` — force all-package workspace operations;
- `root` — root package only where uv supports it.

Direct dependency classification also inspects declared dependencies from workspace member `pyproject.toml` files.

---

# Parallelism

Mutation workflows remain serial by default:

```text
init
update
rollback
cleanup
```

Read-only/preview fleet operations use a modest four-worker mani spec where appropriate, including status/policy/doctor/outdated/plan reporting. You can override mani's execution flags at runtime when needed.

This avoids turning dependency maintenance into an accidental package-index/test-suite load test.

---

# For junior developers

Start with [docs/QUICKSTART.md](docs/QUICKSTART.md).

If a repository is blocked, use [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md). Do **not** guess with `git reset`, `git stash`, `git rebase`, or `uv-fresh`.

If an AI/coding agent will use this tool, have it read [AGENTS.md](AGENTS.md) first.

---

# Development

Validate syntax and helper code:

```bash
make check
```

Run the integration/smoke suite:

```bash
make test
```

The test suite covers Git preparation, alternate default branches, dirty/diverged protection, deterministic lock updates, lock drift, unexpected tracked changes, Python/toolchain reporting, standardized PEP 751 dependency diffs, rollback, audit states, reporting, workspaces, and cleanup safety.

## Project principles

When adding a feature:

1. prefer a native Git or uv primitive over custom reimplementation;
2. make unsafe ambiguity a `MANUAL_ACTION_REQUIRED` result;
3. do not silently repair user work;
4. keep normal update resolution isolated to one explicit phase;
5. prove baseline health before attributing a failure to an update;
6. produce both human and machine-readable explanations;
7. add a regression test for every new safety invariant.
