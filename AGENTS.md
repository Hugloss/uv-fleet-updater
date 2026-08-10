# AGENTS.md — UV Fleet operating contract

This repository is intentionally safe for junior developers and coding agents. Follow these rules even when a task appears simple.

## 1. Know the two applications

- Python/FastAPI: `src/uv_fleet/`
- React/TypeScript: `ux/`
- Do not put product logic into root shell scripts.
- `src/uv_fleet/engine/` is a compatibility boundary; do not add new product behavior there unless the task explicitly concerns engine compatibility.

## 2. Respect dependency direction

Backend:

```text
api → services → core
         ↓
 integrations / runtime
```

- `core` must not import API, services, runtime, or integrations.
- `services` must not import FastAPI/API routes.
- subprocess/Git/uv calls belong only in `integrations`.
- Canonical repository/run/result state belongs in the backend. `runtime/` owns the SQLite persistence/read-view boundary and the cross-process execution lease; harmless UI preferences may persist through `ux/src/preferences/`.
- `LocalDatabase` is the one durable application database. Locations, exclusions, and journal facts must not acquire separate persistence files or browser mirrors.
- FastAPI routes validate/translate, call a service, and return a model. Do not build workflows in routes.

Frontend:

```text
app → pages → features → components
             ↓
           api / i18n
```

- reusable `components/` must not import feature/page code.
- `api/` must not import UI components/features/pages.
- features must not import pages.
- browser HTTP goes through `ux/src/api/`; do not add ad-hoc `fetch()` calls.
- pages compose features; they do not contain Git/uv/domain logic.


## 2a. Preserve the Canonical Fleet State and Lifecycle SSOT

The following ownership is non-negotiable:

- `DiscoveryService` owns repository **identity discovery only**. Never add Git status, branch, readiness, tests, uv facts, or progress there.
- `LocalState` owns application INCLUDED/EXCLUDED scope mutations. `StandaloneSQLiteExclusionStore` is only the stdlib-only shell/mani adapter to the same SQLite table; do not use it as a second application service store.
- `OperationReport` is the canonical fact result of every repository operation, including init/plan/update/verify, typed UV recipes, Prepare Review, and Adopt UV. Never parse human stdout to recover business state.
- `Journal` is the only writer of immutable operation and fleet-run facts in SQLite. `JournalReadView` is projection-only and pins one revision. Never reintroduce separate operation/run stores, overwrite older facts, destructively clear history, or let a multi-projection snapshot reacquire different journal cuts.
- `LocalState.read_view()` is the canonical fleet read cut: locations, exclusions, and journal facts are captured in one SQLite read transaction. `FleetService` must use one `LocalStateReadView` for an entire snapshot/target decision; do not perform independent state reads inside one projection.
- `ExecutionLeaseManager` is the only execution-admission owner. Direct and fleet execution must acquire the same SQLite lease; do not restore pre-check-then-run admission, process-local operation locks, or a second active-execution cache. Heartbeats/release are coordination writes and must not advance `state_revision`.
- Cancellation is journal lifecycle, not lease state: `RUN_CANCEL_REQUESTED` / `RUN_CANCELLED` are canonical. The lease may carry a cancellation signal only to wake/stop the active process and must never become the user-facing lifecycle truth.
- Results committed by a previous application session project as `STALE` after restart until revalidated. Do not restore persisted `CURRENT` readiness by timestamp guessing or filesystem mtimes.
- Current action results and `ResultFreshness` are projections of journal chronology plus canonical `OperationAction.invalidates_result()` semantics.
- Fleet lifecycle events also live in `Journal`. Target identity, lifecycle status, progress, active/latest run selection, and failure state are projections of journal events, not separately writable runtime facts.
- `FleetRunDetail` is the canonical run-result view: one projected `FleetRunState` plus the immutable journal operations referenced by that run's accepted `REPOSITORY_COMPLETED` events.
- `FleetRunManager` accepts asynchronous fleet runs and must execute the exact captured target list. Never re-discover targets after a run has been accepted.
- `core.projections` owns deterministic read-model derivation: readiness, explanations/guidance, repository operation views, fleet attention, review-preparation availability, `FleetSummary`, snapshot provenance, and `FleetSnapshot` construction. `FleetService` orchestrates those builders; React must not recompute them.
- `OperationTarget` is canonical fleet intent: `DependencyTarget`, `PythonTarget`, `DependencyGroupTarget`, `UvRecipeTarget`, or `MigrationTarget`. The exact target must match from `RUN_QUEUED` through every accepted `OperationReport`; do not add separate campaign/recipe/security/migration state tables.
- `ProductOperationRunner` is the application execution adapter for canonical targets. Engine actions, UV recipes, migrations, and Python/dependency-group campaigns reuse the same execution lease, cancellation, journal commit, and history path; do not add another runner lifecycle.
- Saved workflows persist only workflow definitions and execution orchestration facts. Every step must resolve through `CapabilityRegistry` and execute through `FleetRunManager`; never run commands directly from the scheduler. Enabled watch workflows may contain only `CommandSafety.READ_ONLY` capabilities. Workflow health/new/resolved state is a projection over completed executions, not a second issue table.
- Python and dependency-group campaign Update admission requires a CURRENT successful Plan for the exact same typed target. Complex `requires-python` constraints must remain manual-review candidates rather than being auto-rewritten by heuristics.
- Recipe/security/migration dashboards are projections from one pinned `LocalStateReadView`; they must not own mutable result tables or browser state. Custom UV tasks are argv-tokenized and must never become arbitrary shell strings.
- Adopt-UV automatic execution is restricted to candidates classified `SAFE_AUTOMATIC`; successful execution may create only a local review branch/commit and must never push.
- Dependency campaign safety is a current projection: repository is READY + matching targeted Plan is CURRENT + Plan verdict is READY. The browser must not invent a looser rule.
- Prepare Review is gated by a current successful matching Update and may create only a local review branch/commit. It must not push, open pull requests, or become a second update path.
- Update/Plan gating must derive readiness from the current journal Init result. Presence of any historical Init report is not sufficient.
- A later Update makes the previous Init projection stale. Require another fast Init before another Plan/Update cycle, while retaining older reports in the journal.
- Update summary counts must come from the immutable operations in the latest Update detail inside generic `latest_fleet_runs`; never mix current per-repository results from unrelated runs.
- `FleetRunDetail.outcome` is derived, never stored. Keep lifecycle status (`QUEUED/RUNNING/COMPLETED/FAILED`) separate from action outcome (`IN_PROGRESS/SUCCESS/ATTENTION_REQUIRED/FAILED`).
- Current Plan/Update/Verify failures must remain visible in repository guidance and fleet attention. Do not reduce guidance back to Init-only readiness.
- FastAPI/OpenAPI owns the HTTP contract. `scripts/generate_api_types.py` deterministically owns the generated TypeScript declarations; never hand-edit `schema.d.ts` or add duplicate interfaces.
- Repository location and include/exclude edits change current scope only; they must not erase operation/run history. Scope/location changes are forbidden while a fleet run is active.
- Browser single-repository API operations must not become a second writer while a fleet run is active.
- The pre-live API has one fleet execution path: asynchronous `/api/fleet/runs`. Do not add compatibility endpoints/models/facades for superseded internal designs.

If a new screen needs a state that is not present in `FleetSnapshot`, `FleetRunState`, or `OperationReport`, extend the canonical backend model first rather than deriving a second truth in React.

### Machine-state vocabulary rule

- Canonical machine values live in `src/uv_fleet/core/models/enums.py` or `core/models/explanation.py`. Add a state there first.
- Never add a local `{Verdict.X, ...}`, `{ReadinessState.X, ...}`, or equivalent semantic set outside the canonical enum. Add a domain property such as `needs_attention` or `can_update` instead.
- Never handwrite React state unions or compare against raw strings like `"READY"`/`"FAILED"`; import generated runtime constants from `ux/src/api/generated/enums.ts`.
- Never hand-edit `src/uv_fleet/engine/state-vocabulary.json`; regenerate it with `make state-vocabulary` / `make contracts`.
- The standalone mani reporter must consume the generated vocabulary rather than redefining verdict/readiness semantics.
- Unknown engine state values are contract failures. Do not add normalization code that silently accepts typos or undocumented states.
- Missing machine values must be `None`/JSON `null`, not sentinel strings such as `UNKNOWN`, `NONE`, `NOT_DECLARED`, `UNPINNED`, `NOT_CONFIGURED`, or `-`.
- When absence needs explanation, add/use a typed state field (for example `GitBranchState.DETACHED`) instead of encoding state inside the value.
- Do not introduce mutable “latest result” or freshness caches beside `Journal`; derive both from journal chronology.

### Identity / provenance rule

- Never invent or duplicate repository-ID logic. Use `core.identity.repository_id()` / `RepositoryIdentity.repository_id`.
- Never use a generic `run_id` in canonical models. `operation_id` means one repository operation; `fleet_run_id` means one fleet orchestration.
- `Journal` must query repository history through canonical repository identity, not an independent path-normalization algorithm.
- Canonical timestamps are timezone-aware. Do not use naive datetimes, filesystem mtimes, or formatted log timestamps as operation provenance.
- Do not modify provenance after an `OperationReport` is validated. Before/after fingerprints must remain bound to that operation.
- A snapshot that exposes operation-derived state must list the exact source operation IDs and fleet-run lineage in `FleetSnapshot.provenance`; freshness is a current projection and must not be copied into source provenance.
- Tool versions belong to the operation report that was produced by those tools; do not replace them with a later global doctor result.
- Exclusion must remain ahead of repository fingerprint capture. An excluded repository has null before/after fingerprints and must not be inspected.
- Standalone reports may be selected by explicit `--fleet-run-id` or `--operation-id`; do not restore ambiguous `--run-id` behavior.

### Configuration / policy provenance rule

- `core.policy.DEFAULT_ENGINE_ENV` owns fleet defaults; do not create another defaults table in Pydantic, React, routes, services, or tests.
- `PolicySnapshot` is the canonical record of the **effective** policy used by an operation. It contains resolved values, typed sources, and deterministic `policy_id`.
- `OperationProvenance.policy_id` must match `OperationReport.policy.policy_id`; do not reconstruct a policy later from the current process environment.
- When a setting can affect Git preparation, dependency resolution, workspace selection, audit behavior, test execution, or tool compatibility, add it to both `PolicyValues` and `PolicySources`.
- Do not duplicate policy-owned settings elsewhere in `OperationReport`. In particular, workspace scope, minimum uv version, and Python-pin requirement belong to the policy snapshot.
- Preserve precedence provenance for resolution, prerelease, and cooldown: fleet policy → uv environment → project → builtin/absent.
- Excluded repositories remain zero-inspection and therefore have no effective repository policy snapshot. Do not inspect `pyproject.toml` merely to populate policy provenance for excluded repos.
- Fleet run state/events must not copy policy IDs. Snapshot policy provenance is derived from the exact source `OperationReport.policy_id` values.

### Outcome / run-lineage SSOT rule

- `OperationReport.reason_code` is the canonical historical machine reason for one operation result. Never replace it by re-deriving a different reason later from stdout or UI state.
- `ReasonCode` semantics own phase, risk, and auto-fix meaning through `core.models.explanation.reason_semantics()`. Do not create a second reason→phase/risk/action table in services, runtime, React, tests, or reporters.
- `RepositoryExplanation` may add evidence and system-actions as a deterministic projection of canonical report fields, but it must consume the canonical reason semantics.
- `FleetRunEvent` repository completions carry only the canonical `operation_id`; verdict, reason, phase, risk, and policy are resolved from the immutable journal report instead of copied into lifecycle events.
- Fleet repository completion is not a separate runtime write. `Journal.commit_operation()` validates the candidate report and `REPOSITORY_COMPLETED` event together through the canonical projector, then appends one `_FleetOperationCommitted` fact or nothing.
- React translations may map a machine `reason_code` to localized prose, but presentation copy is not allowed to define business phase, risk, or auto-fix behavior.
- The generated portable `state-vocabulary.json` must include reason semantics so standalone adapters consume the same meaning.
- `TARGETS_CAPTURED.targets` owns the fleet target set; projected `FleetRunState.targets` and `progress.total` must both derive from that event and never from separate counters/arguments.
- Fleet targets become immutable when captured. A run must not start before target capture and must not complete before every target has exactly one completed operation result.
- A repository-completed result must prove lineage: `report.provenance.fleet_run_id == FleetRunState.fleet_run_id`, `report.action == FleetRunState.action`, and the repository must be one of the captured targets.
- Repository start/completion events must not be duplicated. One operation ID may be recorded only once in a fleet run.
- Do not mutate fleet run/progress read models. Append a legal lifecycle event and replay `project_fleet_run()` instead.

### Unified session journal / atomic fleet commit SSOT rule

- A successful fleet repository operation must become visible as one atomic `_FleetOperationCommitted` fact containing both its `OperationReport` and accepting `REPOSITORY_COMPLETED` event. If validation fails, neither may be appended.
- `OperationService` is the single commit caller for operation results; it must not persist a fleet report first and ask orchestration to acknowledge it later.
- `Journal` is the only durable writer/owner of operation and run history. Appends are immutable and duplicate `operation_id` values are contract failures.
- Paged run history is a `JournalReadView` projection keyed by immutable `RUN_QUEUED` revision. Never add a second history table/cache or embed full `OperationReport` lists into history pages; load full details by canonical run ID on demand.
- A new operation may change which report is *current*, but it never mutates or removes older reports. Freshness is derived from later journal actions, not written onto historical reports.
- Fleet lifecycle events live in the same `Journal`; do not keep a separate event store, mutable `FleetRunState`, progress counter, target flag, active-run pointer, or latest-by-action map.
- `FleetRunState`/`FleetRunProgress` are derived only by `core.run_projection.project_fleet_run()` replaying the event stream.
- `RUN_QUEUED` owns action; `TARGETS_CAPTURED` owns target identities; `REPOSITORY_STARTED` references `repository_id`; `REPOSITORY_COMPLETED` references `operation_id`; `RUN_CANCEL_REQUESTED` owns cancellation intent; `RUN_CANCELLED` owns cancelled termination; `RUN_FAILED` owns its error.
- `FleetRunDetail.operations` must be reconstructed from the exact `REPOSITORY_COMPLETED.operation_id` references accepted by journal replay, not by scanning every report that happens to carry the same `fleet_run_id`.
- A newer direct operation (`fleet_run_id=None`) may become the current repository result but must never alter a historical fleet-run detail or its summary.
- Location/scope edits must not clear journal history. Runtime history is durable across restarts; scope/location edits never clear it.
- Do not restore `runtime/results.py`, `runtime/operation_ledger.py`, `runtime/run_log.py`, separate fleet-completion writes, mutable run-state/index fields, copied outcome fields on run events, copied `policy_ids` on `FleetRunState`, or the synchronous `/api/fleet/run` endpoint.

### Fleet snapshot / read-model derivation SSOT rule

- `OperationState.explanation` must equal the canonical projection of `OperationState.report`; callers may not supply an independent interpretation.
- `FleetRepository` operation slots must match both repository identity and action (`init`→Init, `plan`→Plan, `update`→Update, `verify`→Verify).
- Current readiness is derived only from the Init report plus its `ResultFreshness`; do not recreate verdict→readiness logic in runtime, services, API, or React.
- Current guidance is derived from scope + Init readiness plus current Plan/Update/Verify attention results. Historical or stale failures must not override the current gate.
- `FleetSummary`, `FleetSnapshot.provenance.source_operations`, provenance run IDs/policy IDs, and `snapshot_id` are derived projections of the snapshot's repository/run facts. They must never be independently assembled or patched.
- `needs_attention` counts repositories, not independent category totals. A repository is counted once when current Init readiness or any current Plan/Update/Verify operation requires attention.
- `RepositoryIdentity.repository_id` must always equal the deterministic ID of its canonical path, including when an explicit ID is supplied by a caller.

## 3. Fully local app / storage contract

UV Fleet is installed and executed locally. Browser storage is not a security boundary by itself; **SSOT ownership** is the important rule.

Allowed:

- `localStorage` only through `ux/src/preferences/` for harmless presentation preferences such as language/theme/table choices.

Forbidden in React:

- repository locations, exclusions, readiness, operation reports, fleet runs, progress, Git/uv state, or source content in browser storage
- direct localStorage access outside `ux/src/preferences/`
- sessionStorage / IndexedDB / cookies for app state
- analytics SDKs or telemetry / `navigator.sendBeacon`
- external browser HTTP/HTTPS endpoints or source-code upload paths

Repository locations, exclusions, immutable operation/run history, and their projections remain backend-owned in one local SQLite database. Browser storage is never a business-state mirror.

Never weaken loopback-only hosting, TrustedHost, CSP, or same-origin controls as a convenience fix. Git/uv may contact user-configured remotes/indexes/audit services.

## 4. All user-facing React strings use i18n

Every user-visible label, button, help text, error message, aria-label, reason, and next-action copy must come from `react-i18next` translation resources.

- English: `ux/src/i18n/locales/en/translation.json`
- Swedish: `ux/src/i18n/locales/sv/translation.json`
- Do not introduce a remote translation loader.
- Persist the selected language only through `ux/src/preferences/storage.ts`; do not access localStorage directly from components.
- Run `npm run i18n:check` / `make check-ux` after UX copy changes.
- Machine codes such as `READY`, `DIRTY_WORKTREE`, package names, paths, SHAs, and version numbers are data, not translated prose.

## 5. Keep code small

600 lines is a hard ceiling, not a design target. Do not disable or raise size/complexity rules to land a feature.

- Python file/test: <= 600 lines
- Python function: <= 70 lines
- Python class: <= 220 lines
- TS/TSX file/test: <= 600 lines
- TS/TSX function: <= 80 lines
- frontend cyclomatic complexity: <= 12
- frontend statements/function: <= 40

Prefer extracting a service, port, integration, feature component, hook, or presentational component well before the ceiling.

## 6. Preserve the result explanation contract

Every user-facing repository result should support:

- **WHAT** happened
- **WHY / REASON** it happened
- **IMPACT** on the repository/update
- **NEXT ACTION** for the developer
- machine `reason_code`
- phase
- risk
- `can_auto_fix`
- evidence
- system actions already taken

React should translate machine codes; it should not infer business meaning from raw terminal text.

## 7. Safe Git/uv behavior

Never autonomously run or add behavior that performs:

- `git reset --hard`
- `git clean -fdx`
- automatic stash/stash-pop
- rebase/merge to resolve divergence
- push/force-push
- automatic commits outside the explicit Prepare Review or safe Adopt-UV review-commit operations

Normal dependency update invariants:

- start from a clean allowed branch state
- do not move `HEAD`
- normal update may change `uv.lock`, not unrelated tracked files
- use explicit `uv lock --upgrade` for resolution
- use `--locked` for sync/test verification
- preserve failed updates for diagnosis unless rollback was explicitly requested


## 7.1 Respect repository exclusions before every check

An excluded repository is intentionally outside the fleet execution scope. Agents must not try to make it READY. Before Git/uv/test work, honor the shared exclusion policy. Excluded repositories may be listed/reported for visibility, but must not be inspected or mutated.

Allowed agent actions:

- explain why a repository is excluded
- use the public include/exclude UI or CLI when the user explicitly changes scope
- report `EXCLUDED / NOT_CHECKED`

Forbidden:

- silently including an excluded repository
- running Git, uv, audit, pytest, cleanup, or update commands against an excluded repository
- storing exclusions in browser localStorage/sessionStorage/IndexedDB

## 7a. Keep `init` fast

`init` is a readiness/compliance loop, not a lightweight alias for `update`. Agents must preserve this boundary.

Allowed during `init`:

- check Git/uv/Python availability and minimum uv version
- inspect `pyproject.toml`, `.python-version`, and whether `uv.lock` exists
- check a clean worktree/default branch/upstream/remote state
- safely switch a clean repo to its default branch
- safely configure the obvious upstream
- safely fast-forward a behind-only default branch

Forbidden during `init`:

- `uv lock` / dependency resolution or lock validation
- `uv sync` / environment creation or validation
- `uv export` / dependency snapshots or comparisons
- `uv audit`
- `uv run pytest` or any test command
- dependency diffs

Those expensive/deterministic gates belong to `plan`, `verify`, or `update`. If an agent needs more assurance than `init`, it must choose the appropriate explicit operation rather than silently expanding `init`.

## 8. UX safety

- Show reason and next action before technical logs.
- Make destructive actions visually distinct and require explicit intent.
- Missing `mani` is optional; missing `git`/`uv` is a setup state, not a crash.
- Keep the supported FastAPI server on loopback only.
- Do not make privacy claims stronger than reality: Git/uv can use the network, but UV Fleet itself has no telemetry/source-upload channel.

## 9. Quality gate

Before completing a change, run the narrowest relevant checks and then, when dependencies are available:

```bash
make check
```

Backend:

```bash
make architecture
make check-python
```

Frontend:

```bash
make architecture
make check-ux
```

Do not claim a check passed when dependencies/registries prevented it from running.

## 10. Decide where new files belong first

1. Domain data/policy? → `core/`
2. Application use case? → `services/`
3. Calls Git/uv/processes? → `integrations/`
4. Local persistence/read views/runtime coordination? → `runtime/`
5. HTTP transport? → `api/`
6. Page composition? → `ux/src/pages/`
7. Feature-specific UX? → `ux/src/features/<feature>/`
8. Reusable visual UI? → `ux/src/components/`
9. User-facing copy? → `ux/src/i18n/locales/`

If ownership is unclear, the responsibility is probably still too broad.

## 11. Production maintainability rules

- Services depend on `core/ports` protocols when operations reach infrastructure.
- FastAPI dependencies are wired in `api/dependencies.py`.
- Feature-owned React components/hooks live under `features/<feature>/components` and `features/<feature>/hooks`.
- Do not call `fetch()` outside `ux/src/api/`.
- Do not persist backend business state in the frontend; repository locations belong in the local SQLite state database.
- Do not bypass max-lines, complexity, import-boundary, type-safety, hook, i18n, or privacy rules.
- Generated API artifacts belong under `ux/src/api/generated/`.
## Capability registry execution boundary

`core/capabilities.py` is the single semantic owner for supported execution capabilities. `OperationAction` remains vocabulary only. Fleet admission resolves the exact `(action, target)` capability before selecting repositories; target selection, readiness/Plan prerequisites, parallelism, runner kind, and invalidation come from that policy. `ProductOperationRunner` dispatches by capability runner kind, and `UvRecipeRunner` consumes registry-configured argv/parse/failure policy rather than switching on recipe IDs. `GET /api/capabilities` is the discoverable public projection. Do not add action-specific execution branches to `FleetService`, `fleet_execution`, or React when a capability definition can express the behavior. Dynamic third-party plugin loading is intentionally out of scope.

