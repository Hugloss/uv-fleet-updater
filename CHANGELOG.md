# Changelog

## 41.0.0 - 2026-08-10

### Phase 37 — Modular deterministic engine boundary

- Replaced the 1,789-line engine entrypoint with a tiny launcher and focused standalone shell modules for bootstrap, Git, project inspection, reporting, readiness, update operations, commands, and dispatch; the installer now carries the same modular layout into `.mani`.
- Added typed `EngineInvocation` construction at the application boundary and structured command duration reporting, while preserving stdlib/shell portability for deterministic standalone/mani execution.

### Phase 38 — Projection and vocabulary decomposition

- Split the 533-line projection hub into focused pure explanation, repository, attention, review, provenance, and fleet projection modules.
- Split the 434-line all-purpose enum module into domain vocabulary modules under `core/vocabulary/`; removed the old compatibility enum file.
- Added golden repository-identity and contributor architecture contracts so decomposition reduces navigation cost without weakening SSOT semantics.

### Phase 39 — Execution coordinator and failure hardening

- Added `ExecutionCoordinator` / `ExecutionSession` as the only service-level admission, heartbeat, cancellation, ownership, and cleanup API; low-level SQLite lease mechanics remain isolated in runtime.
- Removed low-level lease-manager injection from operation/run services and added fault-oriented tests for exception cleanup and lost-lease cancellation behavior.

### Phase 40 — Boring generated contracts and resilient API client

- Added one typed API error envelope (`code`, `message`, `retryable`, `details`) with FastAPI validation/HTTP exception normalization.
- Added bounded browser request timeouts, GET-only retry for temporary local-server unavailability, non-retrying mutation requests, and active-run polling backoff/reconnect behavior.
- Moved the engine state vocabulary under an explicit generated directory and added `make generate` / `make check-generated` deterministic contract workflows.

### Phase 41 — Junior contributor code tour and debugging

- Replaced the large top-level `AGENTS.md` rule wall with a short contribution contract and focused development docs for code tour, write/read paths, SSOT, engine, capabilities, API, generated files, debugging, and glossary.
- Added `uv-fleet dev explain-run <fleet-run-id>` for capability/target, lifecycle-event, accepted-operation, verdict, and reason tracing.
- Added contributor architecture guards preventing the engine/projection/vocabulary monoliths from returning.
- Bumped application/API/frontend version to 41.0.0; SQLite schema remains v3 and immutable operation schema remains v13 because this sweep changes implementation structure and API error representation, not `OperationReport`.

## 36.0.0 - 2026-08-10

### Phase 32 — Onboarding & documentation reset

- Replaced the CLI/mani-first junior quickstart with a GUI-first setup path: `make setup`, `make dev`, open `http://127.0.0.1:5173`, choose a repository folder, and follow the guided maintenance flow.
- Added first-run onboarding inside the UI and a dedicated getting-started document. Corrected stale review documentation: Prepare Review may create a local branch/commit, but never pushes or opens a remote PR.

### Phase 33 — Navigation & progressive disclosure

- Removed the monolithic `OverviewPage` and introduced separate Fleet, History, Tools, Settings, and Help pages.
- Added Standard/Advanced experience preference. Standard is the default; specialist Python/group/command/migration tooling and technical repository columns require Advanced mode.
- Tools now opens one selected tool at a time instead of rendering the entire product surface as a single scrolling dashboard.

### Phase 34 — Guided fleet maintenance

- Added explicit repository selection for the next fleet run, with All / Ready / Needs attention shortcuts and search/filter controls.
- Added a guided Check → Preview → Update → Prepare review stepper driven from canonical repository/run projections rather than a second wizard lifecycle.
- Removed manual Verify and the old four-action button wall from the primary Fleet path; the UI presents one recommended next action.

### Phase 35 — Actionable results & current-run UX

- Added current-run progress with repository-level completion outcomes and safe cancellation.
- Standardized issue/result presentation around What happened / What this means / What to do, keeping reason codes, policy/provenance, and other internals inside technical details.
- Current Plan/Update/Verify failures are treated as issue-resolution states in the guided flow rather than simply sending the user back to preview.

### Phase 36 — Settings, Help & junior UX contract

- Added a real Settings page for language, repository locations, browser notifications, and experience level, with system health/privacy/provenance collapsed under Advanced diagnostics.
- Added task-oriented Help covering first use, first update, resolving issues, results, review preparation, advanced tools, and troubleshooting.
- Added maintenance-state frontend tests and an architecture contract that prevents monolithic-home regression, advanced-panel creep, primary manual Verify, stale GUI quickstarts, and technical diagnostics escaping progressive disclosure.
- Bumped application/API/frontend version to 36.0.0; SQLite schema and immutable operation schema remain unchanged because this sweep changes UX/docs only.

## 31.0.0 - 2026-08-10

### Phase 29 — Saved Fleet Workflows / Watch Mode

- Added durable saved workflows as ordered sequences of canonical capability intents; workflow steps execute only through `FleetRunManager` and therefore reuse SQLite admission, cancellation, journal history, and target lineage.
- Added interval and app-start watch scheduling, cross-process single-active-workflow enforcement, current health-change projection (`NEW_ISSUES`, `RESOLVED`, `IMPROVED`, `REGRESSED`), and opt-in browser notifications for new/resolved health.
- Scheduled watch mode is intentionally restricted to registry capabilities classified `READ_ONLY`; manual workflow definitions may still contain other fleet-supported capabilities.
- Added a read-only Daily Health template and workflow CRUD/run APIs. Workflow definitions/executions are durable facts in the same local SQLite database; issue/health history remains derived rather than separately persisted.

### Phase 30 — Python Runtime Upgrade Campaigns

- Added typed `PythonTarget` intent with separate `DEVELOPMENT` and `MINIMUM_SUPPORTED` modes. Development campaigns plan with the requested interpreter, pin it through UV, re-lock, validate, and can prepare a local review branch/commit.
- Minimum-supported campaigns distinguish simple automatically editable `requires-python` lower bounds from complex constraints that require manual review instead of silently rewriting them.
- Python Plan/Update/Prepare Review are registered capabilities using the Phase 28 campaign runner seam and require an exact current successful Plan before Update.

### Phase 31 — Dependency Group Campaigns

- Added typed `DependencyGroupTarget` intent and fleet previews for PEP 735 `[dependency-groups]`.
- Added UV-native group Plan/Update using `--upgrade-group`, current targeted-Plan gating, validation, and local Prepare Review flow.
- Bumped application/API/frontend version to 31.0.0, SQLite schema to v3, and immutable operation contract to schema v13 because Python/group campaign targets are now canonical `OperationReport.target` variants.


## 28.0.0 - 2026-08-10

### Phase 28 — Capability Registry / Modular Execution Kernel

- Moved fleet execution semantics out of `OperationAction` into one canonical `CapabilityRegistry`. Actions are vocabulary only; capability policy owns target shape, fleet support, parallelism, readiness prerequisites, target selection, runner kind, and result invalidation.
- Replaced action-specific FleetService admission branches with registry-driven target selectors and prerequisites. Dependency usage, migration-safe selection, review-ready selection, ready-Init gating, and targeted-Plan gating are capability policy.
- Replaced ProductOperationRunner action dispatch with capability runner-kind dispatch. Engine, UV recipe, and migration adapters remain explicit boundaries, but adding an ordinary recipe no longer changes the product runner.
- Made UV recipe argv, preview feature gates, structured-output parsing mode, failure semantics, safety, parallelism, and public metadata registry-configured. `UvRecipeRunner` no longer switches on recipe IDs.
- Added `GET /api/capabilities` so clients can discover the backend-owned supported capability catalog. Fleet Command Center recipe metadata is derived from the same registry.
- Removed eager `core.models` compatibility re-exports to keep the domain graph acyclic and require imports from owning modules.
- Added capability architecture guards and registry/API tests that prevent action/service switch logic from becoming a second semantic owner.
- Bumped application/API/frontend version to 28.0.0; the immutable operation wire contract remains schema v12 because no `OperationReport` field changed.

## 27.0.0 - 2026-08-10

### Phase 25 — Fleet Command Center / typed UV recipes

- Generalized canonical fleet/operation intent from dependency-only targets to a discriminated `OperationTarget`: dependency campaign, typed UV recipe, or Adopt-UV migration.
- Added built-in fleet recipes for lock checks, outdated dependency inspection, format checks, type checks, security audit, locked sync, package builds, CycloneDX SBOM export, and argv-safe `uv run` tasks.
- Added one `ProductOperationRunner` so recipes reuse the existing SQLite execution lease, cancellation, immutable run journal, history, and result projections instead of introducing a second command runner lifecycle.
- Made current operation and latest-run lookup target-aware, so results for one package/recipe cannot hide valid current results for another target.
- Hardened targeted dependency Update admission: the backend now requires a CURRENT successful Plan for the exact same package in every selected repository.
- Improved OpenAPI→TypeScript generation to preserve `oneOf`/discriminated unions and literal discriminator values rather than emitting `unknown` target fields.
- Hardened fleet cancellation as an idempotent command across the lease/terminalization race: repeated cancel requests observing `CANCELLING` or `CANCELLED` succeed without appending duplicate lifecycle facts, while `COMPLETED`/`FAILED` remain non-cancellable.

### Phase 26 — Fleet Security / remediation / SBOM

- Added a fleet security projection over current `uv audit` recipe results, grouped by advisory/package with affected repositories, aliases, fixed versions, and stale-audit accounting.
- Security findings can enter the existing targeted dependency Plan workflow for only the affected repositories; no vulnerability/remediation shadow table is persisted.
- Added fleet CycloneDX SBOM export through the typed SBOM recipe and an exact-run SBOM bundle endpoint that resolves the immutable structured reports from the canonical journal.
- Security and command-center dashboards read from one pinned local-state view and keep outcome semantics in backend projections rather than React.

### Phase 27 — Adopt UV / migration standardization

- Added migration discovery that intentionally sees a wider set of Git/Python repositories than the normal UV-project fleet, including `requirements.in` repositories without `pyproject.toml`.
- Added canonical migration classification: already UV, safe automatic, review required, or unsupported, with source-manager detection for PEP 621, pip-tools/requirements, Poetry, PDM, Rye, and unknown layouts.
- Automatic migration is deliberately conservative: only deterministic PEP 621 and pip-tools shapes are applied automatically; ambiguous Poetry/PDM/Rye/requirements-only projects remain review-required.
- Safe migrations generate/validate the UV project state, verify only expected files changed, create a local `chore/uv-fleet/adopt-uv-*` review branch and `chore: adopt uv` commit, remove transient `.venv` creation, and never push.
- Bumped the application to 27.0.0, minimum supported UV to 0.12.3, and operation contract to schema v12.


## 24.0.0 - 2026-08-10

### Phase 22 — Fleet Attention & Resolution Center

- Added `FleetAttention` as a pure current-state projection grouped by canonical reason, phase, and risk; no issue table or browser-owned issue state was introduced.
- Added targeted safe recheck actions for auto-fixable attention groups so users can re-initialize only affected repositories.
- Resolved issues disappear automatically when current canonical repository guidance becomes healthy.

### Phase 23 — Targeted Dependency Campaigns

- Added canonical `DependencyTarget` to fleet-run intent and `OperationReport`; targeted lineage is validated end-to-end and operation schema is now v11.
- Added package-impact discovery across direct declarations, uv workspaces, and transitive `uv.lock` entries.
- Added campaign preview showing affected/ready/blocked/safe repositories and current locked versions.
- Targeted Plan uses `uv lock --upgrade-package <package> --dry-run`; targeted Update uses the same package selector for deterministic resolution.
- Campaign Update requires READY Init plus a CURRENT successful Plan for the same package, and selected repository IDs reuse normal fleet admission/leases/cancellation.

### Phase 24 — Reviewable Change Preparation

- Added `PREPARE_REVIEW` as a canonical fleet action gated by current successful matching Update results.
- Added `ReviewPreparation` as a snapshot projection so React never re-derives which repositories are review-ready.
- Prepare Review requires `uv.lock` to be the only Git-visible change, runs `git diff --check`, creates a local `chore/uv-fleet/...` branch, and commits the verified lockfile change.
- No push or pull-request creation is performed; the user retains explicit control of remote publication.
- Added `REVIEW_PREPARED` canonical reason semantics and hid already-prepared repositories from the review-ready projection.
- Added architecture guards preventing issue/campaign/review shadow tables and browser-side review-readiness semantics.
- Bumped backend/UX release to 24.0.0 and operation contract to schema v11.

## 21.0.0 - 2026-08-10

### Durable Run History & Operation Detail UX

- Added `GET /api/fleet/runs` as a compact newest-first durable run-history projection over the existing append-only journal; no second history table or mutable cache was introduced.
- Added revision cursor pagination using the immutable `RUN_QUEUED` journal revision, keeping older-page traversal stable while active/newer runs continue to append facts.
- Added `FleetRunHistoryItem` / `FleetRunHistoryPage`; compact history items carry projected run state and compute outcome through the same canonical `fleet_run_outcome()` function as `FleetRunDetail`, while full `OperationReport` payloads remain behind `GET /api/fleet/runs/{id}`.
- Added a browser Run History workspace with durable past runs, action/outcome/progress/timestamps, paged loading, exact run detail selection, and safe rerun through the existing asynchronous fleet admission path.
- Added per-target operation detail cards exposing canonical verdict/reason guidance, engine diagnostics, dependency change counts and before/after changes, validation/Git evidence, policy/operation IDs, and incomplete targets for failed/cancelled runs.
- Centralized browser action/outcome/status/verdict presentation helpers so history and current fleet views do not maintain independent semantic mappings.
- Added English/Swedish history copy and responsive history/detail styling.
- Added architecture guards forbidding a second run-history persistence table and requiring history to project from `JournalReadView`; added unit/integration regressions for compact paging and pinned history cuts.
- Bumped backend and UX package versions to 21.0.0. The deterministic engine `OperationReport` schema remains v10.

## 20.0.0 - 2026-08-10

### SQLite Execution Lease & Cancellation

- Added one renewable SQLite `execution_lease` as the cross-process admission boundary for both direct CLI work and fleet runs; removed the process-local `RepositoryOperationLocks` subsystem completely.
- Acquire the fleet lease before target/readiness validation, then create `RUN_QUEUED` only after admission succeeds, so rejected Plan/Update requests leave no orphan run history.
- Added lease tokens, owner session/PID, heartbeat expiry, immediate dead-PID recovery, ownership assertions before operation commit, and non-revisioned heartbeat/release writes so coordination traffic never churns `state_revision` or snapshot IDs.
- Block user-driven location/exclusion mutations through `LocalState` while either direct or fleet execution owns the lease, closing the remaining check-then-run cross-process race without preventing the deterministic engine from recording its own exclusion side effects.
- Added first-class lifecycle states/events `CANCELLING`, `CANCELLED`, `RUN_CANCEL_REQUESTED`, and `RUN_CANCELLED`, plus computed `FleetRunOutcome.CANCELLED`.
- Added `POST /api/fleet/runs/{fleet_run_id}/cancel` and a browser Cancel Run control; polling now treats `CANCELLED` as terminal and continues through `CANCELLING`.
- Reworked subprocess execution from blocking `subprocess.run()` to cancellable `Popen` process groups. Cancellation terminates the active engine process tree promptly and does not commit a half-finished repository operation; exceptional parent exits such as direct-CLI `Ctrl+C` also terminate and reap the process group before propagating.
- Preserved Phase 19 transactional read cuts: snapshots still derive locations, exclusions, operations, freshness, and run projections from one SQLite read transaction while lease heartbeats remain outside application-state revision semantics.
- Restart recovery now respects a still-live execution lease, finalizes a persisted cancellation request as `CANCELLED`, and fails only truly abandoned non-terminal runs.
- Added architecture guards and regressions for cross-process admission, scope mutation blocking, dead-owner lease recovery, process-group cancellation, run cancellation replay, and cancellation API behavior.
- Bumped backend and UX package versions to 20.0.0. The deterministic engine `OperationReport` schema remains v10.

## 19.0.0 - 2026-08-10

### Durable Local SQLite State & Transactional Read-Cut SSOT

- Replaced process-memory locations and journal facts plus the separate exclusion file with one backend-owned SQLite database.
- Added `LocalDatabase` with WAL mode, schema versioning, serialized `BEGIN IMMEDIATE` writes, local file permissions, and `UV_FLEET_DB` path override.
- Added `LocalState` / immutable `LocalStateReadView`; one SQLite read transaction captures locations, exclusions, and journal entries together.
- Added a global durable `state_revision` advanced by every successful backend/standalone state write; snapshots record both this complete-state revision and the narrower journal revision.
- Changed `FleetService` target selection and snapshot construction to consume that one pinned state view, closing the mixed journal/scope read race during concurrent commits.
- Persisted the append-only operation/fleet journal without restoring mutable latest-result, freshness, run-state, or progress tables. All remain projections.
- Preserved Phase 17 atomic fleet-operation commits as one durable `FLEET_OPERATION` row containing the report plus accepting completion event.
- Made prior-session operation results project as `STALE` after restart so persisted READY state is never blindly trusted after repositories may have changed offline.
- Added restart recovery that records a persisted non-terminal fleet run as failed when a new backend state session initializes.
- Moved repository locations and exclusions into the same database; the standalone shell/mani exclusion helper now uses the same SQLite table and path contract.
- Removed `SessionLocationStore`, `FileExclusionStore`, the JSON exclusion-file environment contract, the unused browser `/api/operations/run` path, and the unused pre-live `run_engine()` compatibility helper.
- Direct CLI operations now refuse to start when the durable journal already contains an active fleet run; a full cross-process execution lease remains a separate execution-control concern.
- Updated the privacy API/UI/docs to describe durable local SQLite metadata accurately.
- Added regression coverage for durable locations/history, cross-session staleness, interrupted-run recovery, and transactionally pinned scope/location/journal reads.
- Bumped backend and UX package versions to 19.0.0. The deterministic engine `OperationReport` schema remains v10.

## 18.0.0 - 2026-08-09

### Canonical Fleet Read View & Action Outcome SSOT

- Added immutable `JournalReadView` snapshots with a monotonically increasing journal revision, so multi-projection reads consume one exact append-only journal cut instead of reacquiring the journal lock for every repository/action/run lookup.
- Changed `FleetService.snapshot()` to capture exactly one journal read view and derive all current operation freshness, active run, and latest fleet-run references from that revision.
- Added `FleetSnapshotProvenance.journal_revision`; `snapshot_id` now includes the journal revision so every published snapshot names the exact journal state it represents.
- Replaced special `latest_init_fleet_run` / `latest_update_fleet_run` snapshot fields and provenance IDs with generic `latest_fleet_runs` / `latest_fleet_run_ids` covering Init, Plan, Update, and Verify. No compatibility fields remain.
- Added computed `FleetRunOutcome` (`IN_PROGRESS`, `SUCCESS`, `ATTENTION_REQUIRED`, `FAILED`) to `FleetRunDetail`, derived from lifecycle status plus the exact accepted operation reports rather than stored independently.
- Changed fleet attention aggregation to include current Plan, Update, and Verify results as well as Init readiness. A failed Plan can no longer disappear behind a still-READY Init result.
- Changed repository guidance to surface the latest current attention-requiring Plan/Update/Verify explanation before falling back to Init readiness guidance.
- Added Verify to the primary browser workflow, latest outcome cards for all four fleet actions, Plan/Update/Verify verdict columns, and journal revision/latest-run provenance in the UI.
- Split pure read projections into `runtime/journal_view.py`; `SessionJournal` remains the only writer and stays below the architecture ownership-size limit.
- Added regressions proving a pinned read view remains stable after later commits and a failed Plan publishes `ATTENTION_REQUIRED`, increments fleet attention, and drives repository guidance.
- Bumped both backend and UX package versions to 18.0.0. The deterministic engine `OperationReport` schema remains v10 because this phase changes application read models, not the engine report contract.

## 17.0.0 - 2026-08-09

### Unified Session Journal / Atomic Fleet Commit SSOT

- Replaced the separate `SessionOperationLedger` and `SessionRunEventLog` runtime stores with one append-only `SessionJournal` and one process-memory lock.
- Removed `runtime/operation_ledger.py` and `runtime/run_log.py` completely; no compatibility modules, aliases, or duplicate API dependencies remain.
- Added one journal `_entries` stream as the only runtime owner of immutable operation and fleet lifecycle facts.
- Added `_FleetOperationCommitted`, an atomic composite fact containing both the canonical `OperationReport` and its accepting `REPOSITORY_COMPLETED` event.
- Changed `SessionJournal.commit_operation()` so direct operations append one report fact, while fleet operations validate report + completion lineage together and append both or neither.
- Removed the separate `repository_completed()` write path. `OperationService` is now the single operation-result commit caller; fleet orchestration only records start/terminal lifecycle events.
- Preserved `core.run_projection.project_fleet_run()` as the single owner of run-transition and report-lineage legality; the journal validates candidate fleet commits through that projector before append.
- Removed independent runtime indexes/timelines/event-stream dictionaries. Operation history, current/freshness, run event streams, active/latest runs, and details are all projections over the one journal stream.
- Added regression coverage proving a rejected fleet commit leaves both operation history and run progress/events unchanged, preventing orphan reports and half-committed completions.
- Simplified dependency injection to one cached `session_journal()` shared by operation, repository, location, fleet, and run-manager services.
- Updated architecture contracts to forbid restoration of split operation/run stores or a second fleet-completion write.
- Bumped the application release to 17.0.0. The deterministic engine `OperationReport` contract remains schema v10 because Phase 17 changes runtime commit ownership, not the report wire shape.

## 16.0.0 - 2026-08-09

### Fleet Run Event-Log SSOT

- Replaced mutable `FleetRunState` storage with append-only per-run `FleetRunEvent` streams; `FleetRunState` and `FleetRunProgress` are now read models replayed from lifecycle events.
- Added explicit `TARGETS_CAPTURED` lifecycle events so the immutable fleet target set is part of the canonical event history instead of hidden `_targets_set` runtime state.
- Removed `_runs`, `_latest_by_action`, `_targets_set`, and `_active_fleet_run_id`; active/latest run queries are projections over event streams rather than separately maintained indexes.
- Added `core.run_projection.project_fleet_run()` as the single lifecycle fold, validating contiguous sequences, monotonic timestamps, legal transitions, target capture, repository start/completion ordering, terminal-state finality, and operation run/action/target lineage.
- Changed `RUN_QUEUED` to own the run action and `RUN_FAILED` to own the failure error; state timestamps/status/error are derived from those canonical lifecycle events.
- Changed `REPOSITORY_STARTED` to reference only canonical `repository_id` instead of copying `RepositoryIdentity`; captured targets remain the sole owner of repository identity inside a run.
- Kept `REPOSITORY_COMPLETED` as an `operation_id` reference only; verdict/reason/policy/repository outcome facts continue to resolve through the operation ledger.
- Changed `FleetRunDetail.operations` to resolve exactly the operation IDs acknowledged by `REPOSITORY_COMPLETED` events. A ledger report carrying the same `fleet_run_id` is not part of run history until the lifecycle stream accepts it.
- Removed the now-unused `SessionOperationLedger.for_fleet_run()` scan so fleet-run membership has one owner: completion events.
- Added `FleetRunState` status-coherence validation for queued/running/completed/failed timestamps, errors, and completion counts.
- Added strict event-payload validation: each event type accepts exactly its canonical fields and rejects unrelated lifecycle/result data.
- Renamed the runtime owner from `SessionRunStore`/`runtime.runs` to `SessionRunEventLog`/`runtime.run_log`; no compatibility class or module remains.
- Renamed target mutation to `capture_targets()` with no `set_targets()` compatibility alias.
- Replaced Phase 13/15 architecture guards that required mutable run-state implementation details with event-log SSOT guards that forbid their return.
- Bumped the application release to 16.0.0. The deterministic operation JSON contract remains schema v10 because Phase 16 changes fleet lifecycle/read-model ownership, not `OperationReport`.

## 15.0.0 - 2026-08-09

### Operation Ledger / Run Result Retention SSOT

- Replaced the mutable `SessionResultStore` with append-only `SessionOperationLedger`; immutable `OperationReport` history is now the only in-process operation-result truth.
- Removed mutable per-action result slots and freshness maps. Current action results and `ResultFreshness` are derived from ledger chronology plus canonical `OperationAction.invalidates_result()` semantics.
- Added canonical result-lifecycle semantics in `core.result_lifecycle` and action invalidation ownership on `OperationAction`.
- Changed `OperationService` to append each validated report to the ledger exactly once and reject duplicate `operation_id` values.
- Changed fleet-run completion to accept only `operation_id`; `SessionRunStore` resolves the canonical ledger report and validates fleet-run/action/target lineage before updating progress.
- Simplified `FleetRunEvent` so lifecycle events no longer duplicate verdict, reason, phase, risk, or policy facts from `OperationReport`.
- Removed copied `policy_ids` from `FleetRunState`; snapshot policy manifests are derived from the exact source operation reports.
- Added validated `FleetRunDetail`, binding one lifecycle state to the immutable ledger operations for its `fleet_run_id`.
- Changed `FleetSnapshot` active/latest run references to `FleetRunDetail` so historical run result sets are embedded from immutable operation facts.
- Changed fleet Update summary derivation to consume `latest_update_fleet_run.operations`, so a newer direct Update can become current without rewriting or corrupting the previous fleet-run summary.
- Changed parallel fleet execution to drain every submitted future and register every successful ledger result before failing the run, so partial parallel failure cannot leave an operation in the ledger but missing from run progress/detail.
- Removed destructive operation/run-history clearing from repository location and include/exclude edits; current scope changes no longer rewrite history.
- Removed `runtime/results.py`, the synchronous `/api/fleet/run` endpoint, the obsolete `FleetRun` compatibility model/service path, and service-level explanation/snapshot compatibility facades.
- Removed projection freshness from `SnapshotOperationSource`; freshness belongs to the current read-model projection, while source provenance records immutable operation identity/lineage.
- Added architecture guards preventing mutable latest-result stores, ledger clear APIs, copied run-event outcome fields, copied run-state policy IDs, compatibility endpoint restoration, and service compatibility facades.
- Bumped the application release to 15.0.0. The deterministic operation JSON contract remains schema v10 because Phase 15 changes application ownership and run/read-model contracts rather than the engine `OperationReport` shape.

## 14.0.0 - 2026-08-09

### Fleet Snapshot / Read-Model Derivation SSOT

- Added `core.projections` as the single deterministic owner of readiness, operation explanations, repository guidance, operation-state projections, fleet summary aggregation, snapshot source manifests, and snapshot construction.
- Changed `SessionResultStore.readiness()` to consume the canonical `readiness_from_init()` projection instead of maintaining a second verdict/freshness mapping.
- Changed `FleetService` to publish `FleetSnapshot` only through `build_fleet_snapshot()` and to construct repository/operation views through canonical projection builders.
- Reduced `services.explanations` and `services.snapshot_provenance` to compatibility facades with no independent business-state derivation.
- Added `OperationState` validation that rejects explanations which do not exactly match their immutable `OperationReport`.
- Added `FleetRepository` validation for action-slot lineage, repository identity, included/excluded state rules, canonical readiness, and canonical current guidance.
- Added `FleetSnapshot` validation for unique repository/operation membership, typed latest-run references, source-operation manifest equality, policy manifest equality, derived summary equality, source timestamp ordering, and deterministic snapshot ID.
- Fixed fleet `needs_attention` aggregation to count the union of repositories needing attention from current readiness or the latest Update run instead of taking the maximum of two independent counts.
- Scoped aggregate Update verdict counts to an actual latest fleet-run ID so direct per-repository updates (`fleet_run_id=None`) cannot be misclassified as results of a nonexistent fleet update run.
- Hardened `RepositoryIdentity` so an explicitly supplied `repository_id` is rejected unless it matches the canonical path-derived identity.
- Added architecture enforcement preventing runtime/service snapshot projection tables from becoming second writers.
- Added regression coverage for explanation drift, wrong action slots, readiness drift, summary/source-manifest drift, canonical repository IDs, and disjoint attention aggregation.
- Bumped the application release to 14.0.0. The operation JSON shape remains schema v10 because this phase strengthens read-model derivation without changing the operation wire contract.

## 13.0.0 - 2026-08-09

### Operation Outcome / Run Lineage SSOT

- Made `OperationReport.reason_code` the explicit historical outcome reason consumed by every later explanation/progress projection.
- Centralized reason semantics in `core.models.explanation.reason_semantics()`: phase, risk, and auto-fix meaning now have one canonical domain owner.
- Added `ReasonCode.phase`, `.risk`, `.auto_fix_action`, and `.can_auto_fix` properties backed by that canonical semantic table.
- Removed the service-layer `_REASON_METADATA` table so `RepositoryExplanation` now enriches canonical reasons only with evidence and system actions.
- Removed the independent `RepositoryExplanation` input from `SessionRunStore.repository_completed`; repository-completed events now derive reason, phase, and risk directly from the immutable `OperationReport`.
- Added `FleetRunEvent` validation that rejects phase/risk values without a reason code and rejects reason/phase/risk combinations that drift from canonical semantics.
- Added repository-event payload validation so repository lifecycle events cannot silently omit the canonical operation outcome identity.
- Exported canonical reason semantics into the generated portable `state-vocabulary.json` alongside verdict/readiness/action semantics.
- Added architecture enforcement preventing service-level reason maps, caller-supplied run-event explanations, and portable vocabulary drift.
- Added regression coverage for reason semantics, run-event drift rejection, run-store derivation from operation reports, and exported reason metadata.
- Removed the independent `total` input from `SessionRunStore.create`; `FleetRunState.targets` now exclusively owns `progress.total`.
- Made captured fleet targets immutable and require target capture before a run can transition to RUNNING.
- Bound every repository completion back to its owning fleet run by validating `fleet_run_id`, action, and captured repository identity.
- Rejected completion without a matching start event, duplicate repository starts/completions, and duplicate operation IDs.
- Prevented a fleet run from becoming COMPLETED until every captured target has exactly one completed result.
- Added canonical progress validation for non-negative counts, completed≤total, succeeded+needs_attention=completed, and failed≤needs_attention.
- Replaced unchecked run/progress `model_copy(update=...)` mutations with full Pydantic revalidation so lifecycle invariants stay active after creation.
- Added architecture guards and regression tests for immutable targets, target-owned totals, operation/run lineage, duplicate completion protection, and early-completion rejection.
- Documented the outcome, explanation, and run-lineage ownership boundaries in `AGENTS.md` and `docs/DATAFLOW.md`.
- Bumped the application release to 13.0.0. The operation JSON shape remains schema v10 because this phase centralizes semantic/lifecycle ownership without changing the report wire structure.

## 12.0.0 - 2026-08-09

### Configuration / Policy Provenance SSOT

- Added canonical `PolicySnapshot` with deterministic `policy_id`, timezone-aware capture time, fully explicit effective values, and typed per-setting provenance sources.
- Bound each included operation's effective policy directly into `OperationProvenance.policy_id`; operation validation rejects mismatched policy IDs or policy timestamps outside the operation interval.
- Added typed `PolicySource` provenance for fleet policy, uv environment overrides, project configuration, builtin defaults, derived values, ambient/default index behavior, and absent optional settings.
- Captured Git/default-branch policy, remote requirement, test command, audit policy/timeouts, Git timeout, cooldown, malware policy, workspace mode/scope, resolution/prerelease strategy, index policy, project uv requirement, fleet minimum uv version, and Python-pin requirement.
- Added explicit precedence provenance for resolution, prerelease, and cooldown: fleet override → uv environment → project config → builtin/absent.
- Added source-map validation so absent/project/derived policy values cannot claim inconsistent provenance.
- Removed duplicate policy-owned fields from `OperationReport`: top-level workspace scope, toolchain minimum uv, and Python pin-required flags.
- Added policy IDs to repository-completed fleet events, aggregate `FleetRunState.policy_ids`, snapshot operation sources, and `FleetSnapshot.provenance.policy_ids`.
- Updated the browser provenance strip to show how many effective policies are represented by the current canonical snapshot.
- Updated `mani run policy` to print the effective policy ID plus source information for resolution, prerelease, cooldown, and index policy.
- Bumped the deterministic operation contract to schema v10 and regenerated OpenAPI, generated TypeScript API contracts/runtime enums, and the portable mani state vocabulary.
- Added architecture guards and regression coverage for policy ID determinism, operation-policy binding, source semantics, generated contract freshness, and shell→Pydantic policy provenance.
- Added a structural guard requiring `PolicyValues` and `PolicySources` to expose identical setting keys, preventing a new effective setting from being added without provenance.
- Added fleet-run regression coverage proving aggregate `policy_ids` and repository-completed event policy IDs are derived from canonical operation reports.
- Added release-version consistency enforcement across the Python package, `pyproject.toml`, and `VERSION`, preventing OpenAPI/tool provenance from being stamped with a stale application version.
- Added `docs/POLICY.md` and corrected stale architecture documentation for runtime ownership, local language persistence, and the 600-line source ceilings.

## 11.0.0 - 2026-08-09

### Identity / Provenance SSOT

- Added deterministic local `repository_id` derived from each canonical repository path and made catalog, operation, run-event, snapshot, and React row identity consume it.
- Split the former generic run identity into per-repository `operation_id` and parent `fleet_run_id`; fleet lifecycle/public API models no longer expose ambiguous `run_id` fields.
- Added timezone-aware provenance timestamps and strict ordering validation for operation start, repository fingerprints, and operation finish.
- Added before/after repository fingerprints covering HEAD SHA, branch state/name, worktree state, `pyproject.toml` SHA-256, and `uv.lock` SHA-256.
- Added deterministic `FleetSnapshot.provenance` with `snapshot_id`, source-operation references/freshness, and explicit active/latest Init/Update fleet-run IDs.
- Bound exact toolchain versions to each `OperationReport` through its operation provenance.
- Changed `SessionResultStore` to key operation state through the canonical repository identity function instead of maintaining an independent path-normalization key.
- Removed the legacy `UV_FLEET_RUN_ID` shell identity and split standalone reporter selectors into `--fleet-run-id` and `--operation-id`.
- Bumped the deterministic operation contract to schema v9 and regenerated OpenAPI, TypeScript contracts/runtime enums, and the portable mani state vocabulary.
- Added architecture guards for explicit fleet/operation IDs, repository-ID result keys, timezone-aware provenance, and shell provenance fields.
- Added regression coverage for stable repository identity, provenance time ordering, source-operation snapshot manifests, explicit fleet lifecycle IDs, and strict repository/provenance identity matching.
- Aligned the fully-local app storage contract: harmless presentation preferences such as language may persist through the dedicated browser preferences boundary, while repository locations, scope, readiness, operation results, runs, Git/uv state, and source data remain backend-owned.

## 10.0.0 - 2026-08-09

### Presence / Nullability SSOT

- Replaced machine-value sentinels such as `UNKNOWN`, `NONE`, `NOT_DECLARED`, `UNPINNED`, `NOT_CONFIGURED`, and dependency `-` placeholders with JSON `null` where the value is genuinely absent.
- Added canonical `GitBranchState` so a nullable branch value is explained as `NAMED`, `DETACHED`, `NOT_CHECKED`, or `UNAVAILABLE` instead of encoding state inside the branch string.
- Made readiness branch/default-branch/remote values, tool versions, Python requirement/pin/selection values, uv policy metadata, Git branch/remote/default-branch/HEAD values, and dependency before/after values nullable in the strict operation contract.
- Bumped the deterministic engine contract to schema v8 and made Bash emit JSON nulls at the machine boundary while keeping friendly terminal presentation labels.
- Changed the standardized dependency inspector to emit canonical `DependencyChange` objects directly, including null before/after values for added/removed packages.
- Updated React to render nullable branch values from typed `GitBranchState` instead of treating every missing branch as `Not checked`.
- Added architecture rules enforcing nullable value fields and rejecting reintroduction of legacy value sentinel defaults.
- Removed the unused `SessionResultStore._latest` shadow map/method so action result + freshness remains the only operation-result lifecycle truth.
- Added regression coverage for absent project metadata, detached/not-checked branch representation, and nullable added/removed dependency diffs.

## 9.0.0 - 2026-08-09

### Typed State Vocabulary SSOT

- Replaced repeated string machine states with canonical Python `StrEnum` vocabularies across operation reports, readiness, Git, dependency, validation, audit, lifecycle, health, and fleet verdict models.
- Centralized state semantics such as `needs_attention`, `successful`, `can_update`, `fleet_supported`, `parallel_safe`, `requires_ready_init`, and run terminality on canonical domain enums.
- Bumped the deterministic engine operation contract to schema v7 and made unknown/misspelled state values fail strict Pydantic validation.
- Changed dependency-change kinds from comma-delimited pseudo-state to typed JSON arrays.
- Added deterministic OpenAPI-generated TypeScript runtime enum constants and architecture rules that reject handwritten React machine-state literals.
- Added a generated standalone `state-vocabulary.json` so the portable `mani` reporter consumes the same enum values and semantics without importing the installed Python package.
- Added architecture checks for typed operation-state fields and local duplicate semantic sets.
- Split state-contract architecture checks into a dedicated module so the checker itself remains under production file/function budgets.
- Added state-vocabulary and standalone reporter regression coverage.

## 8.0.0 - 2026-08-09

### Canonical Operation Lifecycle / SSOT phase

- Added explicit result freshness: operation results are now `CURRENT` or `STALE` instead of being treated as permanently valid facts.
- Added canonical `ReadinessState`; Plan/Update gating uses current readiness rather than the existence of an old Init report.
- Made every Update invalidate the previous Init readiness so another update cycle requires a new fast Init.
- Made a new Init mark older Plan/Update/Verify results stale while keeping them available as historical session context.
- Added `SessionRunStore` as the single in-process owner of fleet run ID, lifecycle status, immutable targets, progress, ordered events, and latest run per action.
- Added `FleetRunManager` and asynchronous typed `/api/fleet/runs` endpoints; React no longer uses the synchronous fleet endpoint for primary workflow actions.
- Added bounded local progress polling from typed run events; progress is never parsed from terminal output.
- Added a one-active-fleet-run invariant plus per-repository operation locks to prevent overlapping writers.
- Blocked repository location and include/exclude mutations while a fleet run is active.
- Captured each run's repository target set once and execute exactly that immutable list.
- Scoped `updated`, `unchanged`, and `failed` fleet counts to `latest_update_run_id`, preventing mixed summaries from unrelated historical runs.
- Added `STALE` readiness UX, progress text, and workflow gating that tells users to rerun Initialize after Update.
- Replaced the partial npm-generated/stamped API declaration flow with a deterministic Python OpenAPI-to-TypeScript generator and exact architecture drift comparison.
- Added architecture checks for readiness freshness, immutable run targets, latest-run aggregation, typed async run API usage, and backend-owned readiness.
- Added lifecycle, run-store, async API, mixed-run aggregation, and concurrency regression coverage.

## 7.0.0 - 2026-08-09

### Canonical Fleet State / SSOT phase

- Made `FleetSnapshot` the single backend read model for browser repository state and fleet counts.
- Split repository discovery into identity + scope only; discovery no longer runs or infers Git readiness.
- Added canonical schema-v5 `OperationReport` models consumed by FastAPI, direct CLI workflows, and the React UI.
- Updated the engine adapter to capture the deterministic engine's JSON report in a temporary local report directory instead of parsing human stdout.
- Added `SessionResultStore` for memory-only latest init/plan/update/verify results and explicit invalidation on location/include/exclude changes.
- Added `FleetService` and `/api/fleet` + `/api/fleet/run`; browser Initialize/Plan/Update now use the same application service and structured results.
- Added workflow gating so browser Plan/Update require every included repository's latest init result to be `READY`.
- Added `uv-fleet run <init|plan|update|verify> [repo] [--json]` using the same Python operation service.
- Unified engine JSON reports on schema version 5 with explicit scope/summary-kind fields.
- Made fleet summary counts server-owned; React no longer recomputes readiness/attention counts from repository rows.
- Switched React API model aliases to generated OpenAPI contracts and added OpenAPI SHA stamping/drift checks.
- Added `core.policy` defaults plus architecture checks that prevent drift between Python, mani YAML, shell fallback, and `pyproject.toml` minimum uv policy.
- Added `docs/DATAFLOW.md` with the canonical source-of-truth matrix and invalidation rules.
- Added architecture checks preventing Git/readiness logic in discovery, handwritten frontend API contracts, and client-side fleet-summary recomputation.
- Centralized the operation schema version, engine defaults, exclusion default, and fleet parallelism in core policy; architecture checks now reject drift in standalone mani/shell compatibility copies.
- Documented the explicit process-local browser-state boundary and readiness freshness semantics so terminal runs cannot become a hidden second current-state source.

## 6.2.0 - 2026-08-09

### Persistent fleet exclusions

- Added a shared local repository exclusion policy used by the React browser, `uv-fleet` CLI, and mani adapter.
- Added `uv-fleet exclude`, `uv-fleet include`, and `uv-fleet excluded`.
- Added safe mani helpers `exclude-current`, `include-current`, and `excluded`.
- Excluded repositories are gated before project/Git/uv/Python/remote/audit/pytest inspection and are reported as `EXCLUDED / NOT_CHECKED`.
- `mani run init` and aggregate init reports now count exclusions separately and can return `READY_WITH_EXCLUSIONS`.
- Browser fleet table now exposes Included/Excluded scope with Exclude/Include actions, muted excluded rows, an Excluded summary card, and an explicit scope notice.
- Exclusions persist only canonical repository path, optional reason, and timestamp in the local XDG config; browser locations and UI state remain memory-only.
- Added regression coverage proving excluded init does not invoke Git or uv.

## 6.1.0 - 2026-08-09

### Fast init readiness contract

- Split `init` from the full dependency/test baseline. `mani run init` now answers only: **is this repository ready to start an update?**
- `init` checks required tools/minimum uv, `uv.lock` presence, optional Python-pin policy, clean Git state, default branch, upstream, and remote synchronization.
- `init` may still apply only the existing safe Git repairs: switch a clean repo to the default branch, establish an obvious upstream, and fast-forward a behind-only branch.
- `init` no longer runs `uv lock`, `uv sync`, dependency snapshots/diffs, audit, Python selection, or pytest.
- Added a compact action-specific `Update Readiness` summary and schema-v3 init JSON report.
- Added an action-specific aggregate readiness table for `uv-fleet-report --action init`.
- Added bounded parallel execution (`forks: 4`) for the fast init fleet pass.
- Kept all expensive deterministic baseline/update gates inside `plan`/`update`/`verify`.
- Added regression coverage that records fake uv invocations and fails if `init` starts doing dependency/test work again.
- Updated README, Quickstart, Architecture, AGENTS, and translated UI wording to explain the fast repair loop.

## 6.0.0 - 2026-08-09

- Replaced persistent UI location storage with process-memory-only `runtime/` state.
- Added a local-only privacy API and browser-visible privacy contract.
- Disabled persistent engine reports/history for UI-triggered operations.
- Restricted the supported server command to loopback hosts and added CSP/privacy security headers.
- Added English/Swedish `react-i18next` resources with in-memory language selection.
- Added `i18next-cli` lint/status checks to reject hardcoded/missing React translations.
- Added ESLint and architecture rules forbidding browser persistence, telemetry, external browser URLs, and ad-hoc network calls.
- Raised the hard source-file ceiling to 600 lines for Python/React/tests/CSS/non-engine shell while retaining strict function/complexity limits.
- Moved UI-state ownership from `storage/` to the explicit ephemeral `runtime/` layer.
- Added privacy integration tests and non-persistence tests.

## 5.0.0 - 2026-08-08

- Reorganized into production `src/` Python layout plus separate `ux/` React application.
- Added FastAPI filesystem/location/repository/system-health endpoints.
- Made mani an optional adapter for the UI architecture.
- Added ESLint 10 flat config with strict typed rules and explicit file/function/complexity budgets.
- Added Ruff + mypy + pytest production quality gate for Python.
- Added architecture checker for layer boundaries and source-size budgets.
- Added React feature/page/component boundaries and a junior-friendly Reason column.
- Added CI split into backend and UX quality jobs.
- Isolated the tested v4 deterministic shell engine behind a Python integration adapter.
- Added a core operation port so services are testable without constructing shell/subprocess adapters.
- Added explicit long-running operation timeouts while keeping Git/audit network timeouts bounded inside the deterministic engine.
- Split React features into feature-owned components/hooks and enforced import/network boundaries in ESLint.
- Added deterministic OpenAPI export plus a generated-client boundary for frontend contracts.
- Added Vitest jsdom configuration and hardened localhost Vite/CORS defaults.
- Expanded AGENTS.md with architecture, safety, size, and result-contract rules.

## 4.0.0 - 2026-08-07

### Determinism, junior UX, and agent safety

- Added strict normal-update invariants: the default branch/`HEAD` position must not move and `uv.lock` must be the only Git-visible file allowed to change.
- Added lock-drift detection by hashing the resolved `uv.lock` immediately after resolution and rechecking it after sync, audit, and pytest.
- Added Python/toolchain baseline reporting: `requires-python`, `.python-version`, selected interpreter, fleet uv minimum, and repository `tool.uv.required-version` visibility.
- Added `python-status` and explicit `python-pin` tasks; optional fleet policy can require committed Python pins.
- Added effective resolution-policy reporting for resolution strategy, prereleases, dependency cooldown, and project index configuration.
- Replaced simple version-only PEP 751 diffs with direct/transitive classification plus source and artifact-change detection.
- Expanded audit states to distinguish `PASSED`, `VULNERABILITIES_FOUND`, `UNAVAILABLE`, and `NOT_SUPPORTED`.
- Added a standard-library audit timeout so vulnerability-service/network failures cannot stall a fleet run indefinitely.
- Added a standard-library Git network timeout for fetch/default-branch discovery so unreachable remotes become explicit readiness failures.
- Added optional `verify-lowest`, which tests `lowest-direct` resolution in an isolated Git worktree.
- Added read-only parallel mani specs while keeping mutation/recovery tasks serial.
- Added per-run IDs to JSON reports and fleet-level verdict/count summaries.
- Reports and doctor output now record the `uv-fleet-updater` version alongside uv/Git/Python tool versions.
- Aggregate reports now select the newest run ID by default to prevent stale/current fleet results from being mixed; `--run-id` and `--all-runs` are available for diagnostics.
- Added retry reporting (`mani run retry` and aggregate `--retry-file`).
- Added `status` and workspace-level `help` tasks for beginner discovery.
- Added junior-focused `docs/QUICKSTART.md`, `docs/SAFETY.md`, and `docs/TROUBLESHOOTING.md`.
- Added comprehensive `AGENTS.md` with safe/forbidden agent operations and deterministic acceptance criteria.
- Reworked README around the three-command mental model and command safety map.
- Added standard-library `uv-fleet-inspect.py` so structured TOML/PEP 751 analysis is not embedded in Bash.
- Internal Python helpers now run with `python3 -S` so ambient site/custom startup hooks cannot affect deterministic metadata/report operations.

## 3.0.0 - 2026-08-07

### Deterministic public workflow

- Added first-class `plan` using `uv lock --upgrade --dry-run`.
- Generalized Git handling from hard-coded `main/master` to automatic remote default-branch discovery with explicit overrides.
- Generalized remote selection and added optional local-only operation.
- Made `git-ready` non-mutating with respect to branch/upstream/worktree state.
- Added Git repository-root validation to prevent accidentally treating a workspace member/subdirectory as a fleet repository.
- Added workspace/monorepo awareness with `auto`, `root`, and `all` scopes.
- Replaced private `uv.lock` package parsing with before/after PEP 751 `pylock.toml` exports for dependency summaries.
- Added external JSON reports with tool versions, policy, Git state, dependency state, validation gates, reasons, and next actions.
- Added aggregate table/Markdown/JSON report helper.
- Moved report/SBOM state outside managed repositories by default so reporting cannot dirty Git.
- Added configurable dependency cooldown via `UV_FLEET_EXCLUDE_NEWER`.
- Added optional uv malware-check policy passthrough.
- Added audit capability/failure policy.
- Added external CycloneDX SBOM export.
- Added safe `uv-rollback`, allowed only when `uv.lock` is the sole Git-visible change.
- Added `cleanup-interactive`; retained `cleanup-preview` and explicit destructive ignored-only `cleanup`.
- Added `policy` and expanded `uv-doctor` capability reporting.
- Added capability gates for dry-run resolution and standardized pylock export.
- Expanded tests to 17 integration/smoke scenarios.

## 2.0.0 - 2026-08-07

- Introduced deterministic `init -> update` baseline workflow.
- Added clean default-branch preparation and remote synchronization checks.
- Added explicit execution status/repository verdict reporting.
- Added `uv.lock`, test, audit, and environment states.
- Replaced custom recursive cleanup with `git clean -X` workflows.

## 1.0.0 - 2026-08-07

- Initial mani-based uv fleet dependency updater.
