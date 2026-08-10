# UV Fleet

**Update and verify Python/uv dependencies across many local Git repositories from one local UI.**

UV Fleet combines a React control panel, a loopback-only FastAPI service, deterministic `uv` update rules, Git safety gates, pytest verification, and optional `mani` integration.

## Why use it?

Instead of opening every repository and manually checking Git, running uv, reading test failures, and remembering what changed, UV Fleet gives you one workflow:

```text
Add repository folders
        ↓
Fast Initialize: prepare Git + check update readiness
        ↓
Attention Center: see unresolved issues and recheck safe fixes
        ↓
Plan all dependencies or target one package across affected repositories
        ↓
Update only the safe campaign targets
        ↓
Audit + pytest
        ↓
Prepare a local review branch + commit for verified changes
        ↓
Run typed UV recipes / audit / SBOM across the fleet
        ↓
Adopt UV safely in eligible non-UV repositories
```

## Start the app

Requirements: Python 3.12+, `uv` 0.12.3+, Git, Node 22.13+ and npm. `mani` is optional for the web UI.

```bash
make setup
make dev
```

Open `http://127.0.0.1:5173`.

The UI browses local folders through FastAPI, discovers Git repositories with `pyproject.toml`, and shows the reason and next action for repositories that need attention.

Current product workflows are resolution-oriented rather than history-oriented:

- **Fleet Attention** groups unresolved current problems by canonical reason/risk and lets safe rechecks target only affected repositories. Resolved problems disappear automatically from the current attention projection.
- **Dependency Campaigns** answer where one package is used (directly or transitively), require a current successful targeted Plan before offering Update, and execute only the selected safe repositories through the normal fleet-run admission path.
- **Prepare Review** is available only for verified `UPDATED` results from the latest Update run. It creates a local branch and commit for `uv.lock`; it never pushes or opens a remote pull request.
- **Fleet Command Center** runs a typed, safety-classified UV recipe registry across all or selected repositories: lock/outdated/format/type/audit/sync/build/SBOM plus argv-safe named `uv run` tasks. It is not a shell parser; preview-gated UV commands enable only their required named preview feature.
- **Fleet Security** groups current audit findings by advisory/package, shows affected repositories/fixed versions, and feeds remediation directly into the existing targeted Plan → Update → Verify workflow. CycloneDX SBOM bundles are projected from exact immutable SBOM run reports.
- **Adopt UV** scans a wider Python/Git scope, classifies migration safety, and automatically migrates only deterministic PEP 621/pip-tools shapes. A successful migration ends on a local review branch/commit and never pushes.
- **Capability Registry** is the internal extension seam for execution. `OperationAction` is vocabulary only; the registry owns target type, runner, fleet eligibility, target selection, prerequisites, parallelism, invalidation, command metadata, and recipe execution semantics. `GET /api/capabilities` exposes the supported fleet catalog, so ordinary UV recipes can appear without a new React-specific implementation.
- **Saved Fleet Workflows / Watch Mode** compose registered capabilities into repeatable runs. Manual workflows reuse the normal fleet-run path; enabled watch workflows are restricted to read-only capabilities, can run on app start or an interval, and surface new/resolved fleet health with optional browser notifications.
- **Python Runtime Campaigns** keep a local development interpreter pin (`.python-version`) distinct from raising `project.requires-python`. Complex minimum-version constraints are shown as manual-review candidates rather than rewritten automatically.
- **Dependency Group Campaigns** discover PEP 735 `[dependency-groups]`, Plan/Update one group across affected repositories, and require a current successful Plan for that exact group before Update.

## Local by design

UV Fleet is a **fully local application**. The React UI and FastAPI backend run on the same machine. Harmless presentation preferences such as the selected language may be stored in browser `localStorage` through the dedicated `ux/src/preferences/` boundary.

Canonical repository state is deliberately **not** browser-owned:

- repository locations, exclusions, operation/fleet-run history, and saved workflow definitions/executions are backend-owned and stored in one local SQLite database
- no sessionStorage or IndexedDB business-state mirror
- no cookies for application state
- no analytics or telemetry
- no persistent engine reports for UI-triggered operations (structured results are captured in an OS temp directory and deleted after parsing)

Repository locations and the exclusion list are explicit persistent local fleet state stored in the same SQLite database as operation/run history. The exclusion rows contain only canonical repo path, optional reason, and timestamp; they contain no source code or repository contents. The database path can be overridden with `UV_FLEET_DB`.

On application restart, locations, exclusions, and immutable history remain available. Operation results from an earlier application session are deliberately projected as `STALE` until the repository is revalidated. A renewable SQLite execution lease prevents cross-process execution races; interrupted runs are recovered only after their previous owner is no longer live, and an already-requested cancellation is finalized as cancelled rather than failed. The supported server command can bind only to loopback hosts, and the production API adds same-origin CSP/trusted-host protections.

Git and uv can still contact your configured Git remotes, package indexes, and security-audit services during normal maintenance. UV Fleet does not add a source-code upload or telemetry channel.

Read [Privacy](docs/PRIVACY.md) for the exact contract.

## Languages

All user-facing React copy uses `react-i18next` with bundled translation resources. English and Swedish ship with the application.

- browser language chooses the initial language
- English is the fallback
- manual language selection persists locally on this browser through the dedicated preferences boundary
- no remote translation service is used
- `i18next-cli lint/status` run in CI to catch hardcoded/missing UI strings

## Production repository layout

```text
uv-fleet-updater/
├── src/uv_fleet/           # Python application
│   ├── api/                # FastAPI transport only
│   ├── core/               # domain models + infrastructure ports
│   ├── services/           # use cases / orchestration
│   ├── integrations/       # git, uv, subprocess, engine adapters
│   ├── runtime/            # SQLite state/read views + cross-process execution lease
│   └── engine/             # isolated deterministic compatibility engine
├── ux/                     # React + TypeScript + Vite
│   └── src/
│       ├── app/            # app shell
│       ├── pages/          # page composition
│       ├── features/       # feature-owned components/hooks
│       ├── components/     # reusable presentational UI
│       ├── api/            # only browser HTTP boundary
│       ├── i18n/           # bundled translations + typed setup
│       └── styles/         # global styles/tokens
├── tests/                  # Python unit + integration tests
├── mani/                   # optional mani adapter
├── scripts/                # development/quality tooling
└── docs/                   # architecture, privacy, safety, development docs
```

Read [Architecture](docs/ARCHITECTURE.md) before adding a subsystem.

### Capability-driven execution kernel

Execution behavior is registered once under `src/uv_fleet/core/capabilities.py`. The capability registry resolves `(OperationAction, OperationTarget)` into one policy containing runner kind, target selector, prerequisites, fleet support, parallelism, invalidation, and public metadata. UV recipes additionally declare argv templates, preview feature gates, structured-output parsing, and failure semantics in that same definition.

```text
OperationAction + OperationTarget
             ↓
      CapabilityRegistry
       ├── target selector / prerequisites
       ├── parallelism / invalidation
       ├── runner kind
       └── public capability descriptor
             ↓
      ProductOperationRunner
       ├── deterministic engine
       ├── generic UV recipe runner
       └── migration runner
```

The registry is intentionally internal and typed: there is no dynamic plugin loading or arbitrary shell plugin system.

### One canonical state and lifecycle model

Repository discovery provides identity only. One backend-owned SQLite database is the durable source for configured locations, exclusion scope, and the append-only operation/fleet journal. Direct operations append one immutable `OperationReport`; fleet operations atomically append the report together with the accepting `REPOSITORY_COMPLETED` event. Current results, freshness, fleet-run state, and `FleetSnapshot` are projections rather than independently writable state. Canonical fleet intent is a discriminated `OperationTarget` (dependency, Python runtime, dependency group, UV recipe, or migration) carried from run admission into every accepted `OperationReport`; attention, command-center status, security summaries, campaigns, migration previews, and review-preparation availability are projections rather than product shadow tables.

`LocalState.read_view()` opens one SQLite read transaction and captures locations, exclusions, and the complete `JournalReadView` at one committed revision. `FleetService` must build an entire snapshot from that single read cut, so repository scope cannot come from one database moment while operation/run state comes from another. This remains the read path even while an execution lease is heartbeating; lease traffic does not advance snapshot state revisions.

Direct CLI work and fleet work compete for one SQLite execution lease. The lease is acquired atomically before execution, renewed with a heartbeat, and released afterward. Fleet cancellation is first-class (`CANCELLING` → `CANCELLED`) and terminates the active subprocess process group instead of waiting for the normal engine timeout.

```text
filesystem → repository catalog → exclusion scope
                                  ↓
                       FleetRunManager
             fleet_run_id + immutable targets
                                  ↓
                         OperationService
                                  ↓
                         OperationReport
                                  ↓
                         LocalDatabase
                  one local SQLite database
                              ↓
                         Journal
                    append-only fact rows
                              ↓
                     LocalStateReadView
              locations + exclusions + journal
                    state revision S + journal revision J / one SQL read cut
                     ↓                 ↓
          current/freshness      FleetRunDetail
                                  + run outcome
                     \                 /
                      FleetSnapshot
                           ↓
                        FastAPI
                           ↓
               deterministic OpenAPI types
                           ↓
                         React
```

### One canonical machine-state vocabulary

Machine states are not free-form strings. Python `StrEnum` definitions under `src/uv_fleet/core/models/enums.py` and `explanation.py` are the source of truth. Pydantic rejects unknown engine states, OpenAPI generates the React runtime constants, and the standalone `mani` reporter consumes a generated `state-vocabulary.json`. Human labels remain localized presentation data.

```text
canonical Python enums
      ├── OperationReport validation
      ├── OpenAPI → generated React enums
      └── generated state-vocabulary.json → mani reporter
```

A new state must be added to the canonical enum first. Do not introduce raw state literals or local sets that redefine what `READY`, `FAILED`, `STALE`, or similar states mean.

### Presence is not a state string

Phase 10 separates **what a check concluded** from **whether a value exists**. State remains typed; absent data is `null`.

```text
branch_state: DETACHED
branch: null

remote_state: NO_REMOTE
remote_name: null

python_pin readiness: OPTIONAL
python.pin: null
```

Do not encode missing values as strings such as `UNKNOWN`, `NONE`, `NOT_DECLARED`, `UNPINNED`, `NOT_CONFIGURED`, or `-`. React renders human-friendly labels from the typed state at the presentation edge.

### Identity and provenance are explicit

Phase 11 separates repository, operation, fleet-run, and snapshot identity rather than overloading a generic run ID.

```text
canonical repo path ──→ repository_id
repository operation ─→ operation_id
fleet orchestration ──→ fleet_run_id
current read model ───→ snapshot_id
```

Every included operation records timezone-aware start/finish timestamps plus before/after repository fingerprints: HEAD SHA, branch state/name, worktree state, `pyproject.toml` hash, and `uv.lock` hash. `FleetSnapshot.provenance` states exactly which operation IDs and fleet runs produced the current read model. Excluded repositories retain `before=null` / `after=null` so the exclusion gate still performs zero Git/uv inspection.

### Effective policy provenance is explicit

Phase 12 binds the exact effective maintenance policy to each included operation. `PolicySnapshot` owns both the resolved values and where each value came from, then derives a deterministic `policy_id`.

```text
fleet policy / uv environment / pyproject.toml / derived scope
                           ↓
                    PolicySnapshot
                     ├─ policy_id
                     ├─ values
                     └─ sources
                           ↓
                 OperationProvenance
                           ↓
              FleetSnapshot.provenance.policy_ids
```

This covers Git remote/default-branch policy, audit requirements and timeouts, test command, dependency cooldown, malware check, workspace mode/scope, resolution/prerelease strategy, index policy, project uv requirement, fleet minimum uv version, and Python-pin requirement.

The policy snapshot is the only owner of these settings in an operation report. Old duplicates such as top-level `workspace_scope`, `tools.uv_minimum`, and `python.pin_required` were removed. `mani run policy` shows the current effective policy ID and the provenance source for resolution, prerelease, cooldown, and index behavior.

`repository_id` is local and deterministic from the canonical repository path. Moving a checkout to a new canonical path intentionally creates a new local repository identity.

Important lifecycle behavior:

- after `Initialize`, readiness can be `READY`;
- after `Update`, that readiness becomes `STALE` because the repository has changed;
- Plan/Update require a fresh `READY` Init;
- one fleet run owns one immutable repository target set;
- only one fleet run can mutate canonical local fleet state at a time;
- Update/Failed counters come from the immutable operations of one explicit latest fleet Update run, even when a newer direct Update becomes the repository's current result.
- each `FleetSnapshot` is derived from one SQLite read transaction and records both the complete durable `state_revision` and the narrower `journal_revision`; scope, freshness, and active/latest runs cannot mix different database moments.
- fleet lifecycle status and action outcome are separate: a run may be lifecycle `COMPLETED` while its derived outcome is `ATTENTION_REQUIRED`.
- current Plan/Update/Verify failures contribute to repository guidance and fleet attention rather than being hidden by Init readiness.
- fleet lifecycle is an append-only event log; `FleetRunState` and progress are replayed projections, never separately mutated runtime truth.
- `RUN_QUEUED` owns action, `TARGETS_CAPTURED` owns the immutable target set, repository starts reference `repository_id`, and repository completions reference canonical `operation_id`.
- run events never copy verdict/reason/policy facts from operation reports.
- operation and run history survive restart and are not destructively cleared by location or include/exclude edits; the browser exposes paged fleet-run history and loads full immutable operation reports only when a run is opened.

See [Canonical data flow / SSOT](docs/DATAFLOW.md) and [Effective policy / provenance](docs/POLICY.md).

## Quality gate

```bash
make check
```

It runs:

- architecture + local-only/privacy checks
- source-size/complexity budgets
- Ruff lint + format check
- mypy strict type checking
- pytest
- ESLint 10 flat config
- i18next hardcoded-string/translation status checks
- strict TypeScript typecheck
- Vitest
- Vite production build

### Maintainability budgets

600 lines is a **hard ceiling, not a target**. Production code should normally be much smaller.

| Guardrail | Limit |
| --- | ---: |
| Python production/test file | 600 lines |
| Python function | 70 lines |
| Python class | 220 lines |
| React/TypeScript production/test file | 600 lines |
| React/TypeScript function | 80 lines |
| Frontend complexity | 12 |
| Frontend statements/function | 40 |
| CSS file | 600 lines |
| Non-engine shell file | 600 lines |

Do not raise these limits to make CI green. Split responsibility instead.


## Browser workflow

After adding one or more repository folders, use the three primary controls:

1. **Initialize** — fast readiness/safe Git preparation only.
2. Fix or explicitly exclude anything that is not READY, then rerun Initialize.
3. **Plan updates** — enabled only when all included repositories are READY.
4. **Update fleet** — enabled only when all included repositories are READY; the deterministic engine still rechecks every invariant.

The fleet summary and repository table are server-owned state. Browser refreshes do not run Git/uv checks, and the UI does not invent a second readiness status.

## Fast Initialize vs full Update

`init` and `update` intentionally answer different questions.

### `mani run init` — **Can this repository safely start an update?**

Designed to be cheap to rerun while repairing a fleet. It checks only:

- required local tools and minimum `uv` version
- `pyproject.toml`/`uv.lock` presence
- optional `.python-version` policy
- clean Git worktree
- default branch
- upstream/remote state
- safe branch switch/upstream setup/fast-forward when possible

It does **not** run `uv lock`, `uv sync`, dependency snapshots/diffs, security audit, or pytest. Init reports a compact **Update Readiness** result and is bounded-parallel across repositories.

### `mani run update` — **What changed, and is the updated repository valid?**

The expensive deterministic gates live here: baseline lock/environment validation, baseline pytest, explicit dependency resolution, locked sync, audit, post-update pytest, lock-drift/worktree invariants, dependency diff, and the detailed update verdict.

This split makes the repair loop fast:

```text
mani run init
  ↓
fix READY candidates or exclude repos you intentionally do not want checked
  ↓
mani run init again
  ↓
all INCLUDED repos READY · EXCLUDED repos remain visible/not checked
  ↓
mani run update
```


### Exclude repositories from the fleet

Not every repository has to become READY. If a repository is intentionally legacy, paused, archived, or otherwise outside the current maintenance scope, exclude it instead of repairing it just to satisfy the fleet run.

```bash
uv-fleet exclude /path/to/repo --reason "Legacy service"
uv-fleet excluded
uv-fleet include /path/to/repo
```

With mani, the safe current-repository helpers are:

```bash
cd /path/to/repo
mani run exclude-current exclusion_reason="Legacy service"
mani run include-current

# From the fleet root, show every exclusion
mani run excluded
```

An excluded repository is recognized before Git, uv, Python, lockfile, remote, audit, or pytest inspection. `mani run init` therefore shows it as `EXCLUDED / NOT_CHECKED` instead of pretending it is READY. Exclusions are shared by the browser, direct CLI, and mani through the same local SQLite state database.

## Deterministic update safety

```text
Git preflight
→ baseline validation
→ baseline pytest
→ uv lock --upgrade
→ uv sync --locked
→ lock/environment validation
→ uv audit
→ uv run --locked pytest
→ strict tracked-file + lock-drift invariants
→ structured result
```

UV Fleet never automatically pushes, commits, rebases, merges divergent branches, stashes, or hard-resets repositories.

## Direct CLI uses the same operation service

For one repository, the Python CLI can run the same canonical operation path as FastAPI:

```bash
uv-fleet run init .
uv-fleet run plan . --json
uv-fleet run update .
uv-fleet run verify .
```

The `--json` form prints the canonical `OperationReport`; human console text is presentation only and must not be parsed by application code.

## mani is optional

The React/FastAPI app does not require `mani`. The `mani/` adapter remains for terminal power users, CI, and agents.

```bash
./install.sh /path/to/repository-parent
mani run init      # fast readiness / safe Git preparation
mani run plan      # optional full preflight + resolver preview
mani run update    # full deterministic update + verification
```

## Developer docs

- [Quickstart](docs/QUICKSTART.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Canonical data flow / SSOT](docs/DATAFLOW.md)
- [Privacy](docs/PRIVACY.md)
- [Development](docs/DEVELOPMENT.md)
- [Safety](docs/SAFETY.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Agent operating contract](AGENTS.md)

## Production repository rules

- Commit `uv.lock` and `ux/package-lock.json` after the first dependency install (`make locks`).
- Keep API contracts generated from FastAPI (`make api-types`); generation is deterministic Python and `make architecture` reproduces the declaration to detect any drift.
- All React user-facing strings use i18n keys; do not add hardcoded JSX copy.
- Browser persistence is allowed only for harmless UI preferences through `ux/src/preferences/`; do not persist repository/run/result business state, add analytics/telemetry, or add external frontend endpoints.
- Browser language preference may persist locally. Repository locations and canonical operation state remain backend-owned; the explicit repository exclusion list (path + optional reason) is shared by UI/CLI/mani and never contains source code.
- New source must respect the 600-line hard ceiling and the smaller function/complexity budgets.
