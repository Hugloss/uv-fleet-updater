# Changelog

## 158.0.0 — Phases 153–158: Local Reproducibility & Admission Ownership

- **Phase 153 — Strict Local Frontend Install:** keep the requested scoped `eslint-plugin-jsx-a11y -> eslint: "$eslint"` override, but make the graph genuinely peer-compatible under npm 10 by pinning `eslint` + `@eslint/js` to matching v9.39.5 while jsx-a11y 6.10.2 excludes ESLint v10. Keep `make setup`/`make locks` on ordinary strict npm behavior and reject global peer relaxation.
- **Phase 154 — Single-Observation Fleet Admission:** add `FleetAdmissionPlanner`, read Runtime Safety Cut + durable Fleet state in one SQLite transaction, select targets from that captured state, and remove the `FleetRunManager` three-attempt proof/selection convergence loop. Preserve one CAS admission and atomic `lease + RUN_ADMITTED`.
- **Phase 155 — Durable Scope Mutation Guard:** move the combined “no active execution lease + no active FleetRun” rule into `DurableScopeMutationGuard`; `LocalState` delegates mutation admission and no longer constructs execution coordination or interprets run lifecycle.
- **Phase 156 — Evidence-Driven Update Outcome:** split update effects/evidence collection from one pure `UpdateEvidence -> UpdateOutcome` precedence policy, with focused branch tests and named policy test factory ownership.
- **Phase 157 — Focused Fleet API Resources:** delete the broad `api/routes/fleet.py` module and split snapshot/runs/campaigns/command-center/security/migration routes while preserving all public `/api/fleet/...` URLs and generated contracts.
- **Phase 158 — Governance Consolidation:** strengthen executable architecture contracts and README/AGENTS/ARCHITECTURE/SAFETY/DATAFLOW/CODE_TOUR/decision records around the new owners and explicitly reject the shortcuts that would recreate the removed coupling.

Rejected: global npm peer relaxation or forcing unsupported peer majors, proof/selection convergence loops, long-lived admission transactions over filesystem discovery, execution/run knowledge inside `LocalState`, inline late update-result rewriting, a generic outcome/routing framework, restoration of the broad Fleet router, DI/service registries, and compatibility shims.

## 152.0.0 — Phases 147–152: Canonical Ownership & Safety Simplification

- **Phase 147 — Canonical Runtime Safety Cut:** replace the bounded multi-transaction stable-cut reconstruction with one ephemeral `RuntimeSafetyCut` read from a single SQLite transaction. `RuntimeSafetyAssessment` now carries proof/audit/repair provenance from that one observation. Rename the global safety epoch to `durable_revision` and per-row optimistic CAS fields to `record_version`; remove the old names without compatibility aliases. Admission CAS and atomic Fleet `lease + RUN_ADMITTED` remain mandatory.
- **Phase 148 — Shared EffectAttempt Lifecycle:** introduce one domain transition policy for direct and Fleet repository effect attempts, including claim/effect-start/completion/uncertainty/reconciliation/quarantine/retry semantics. Preserve direct and Fleet as distinct outer orchestration models and keep canonical completed `OperationReport` truth in the Journal.
- **Phase 149 — Reducer/Projection Authority:** Fleet repository-attempt projection delegates to the shared EffectAttempt lifecycle, while named projection builders become the sole semantic owners of derived Fleet read state. Pydantic models retain structural/local validation but no longer rebuild projections to validate builder output.
- **Phase 150 — Resolved Capability Intent:** resolve `(action, target)` once into `ResolvedCapabilityIntent` at the execution boundary and carry that immutable meaning through target selection, Fleet admission, repository execution, and typed adapter resolution. Workflow capability safety validation moves out of global-composition-dependent Pydantic models into the workflow service boundary.
- **Phase 151 — Workflow Transition & Explicit Composition:** add one pure workflow outcome transition owner driven by one `FleetRunDetail` observation. Split `ApplicationRuntime` construction into named, statically visible composition bundles without adding DI/service-locator indirection.
- **Phase 152 — Resource Causality & Guardrails:** frontend mutations now invalidate typed `ReadResource`s and derive affected read scopes centrally while `ReadController` and `MutationController` remain separate. Historical phase-numbered regression files are renamed around current architecture concepts. Architecture checks and README/AGENTS/ARCHITECTURE/SAFETY/DATAFLOW/decision records now encode the new owners and rejected directions.

Rejected: turning all direct work into FleetRuns, generic Saga/projection frameworks, DI/service registries, merging frontend read/write controllers, removing `ExecutionCommitBoundary` after atomic admission, treating attempt coordination as completed-result SSOT, persistent Journal projections without profiling evidence, another safety manager/durable safety snapshot, long-lived safety transactions over external work, or compatibility wrappers for the removed Phase 146 vocabulary.

## 146.0.0 — Phases 140–146: Revision-Bound Safety & Atomic Admission

- **Phase 140 — Durable Safety Revision:** centralize the SQLite durable-state revision in `runtime/state_revision.py` and bind every `RuntimeSafetyProof` to both the exact state revision and Journal revision it proved.
- **Phase 141 — Stable-Cut Invariant Audit:** `SystemInvariantAuditor` now proves one stable durable cut by checking the state revision before and after its multi-store audit; continuously changing state yields typed `SAFETY_PROOF_UNSTABLE` rather than a torn proof.
- **Phase 142 — Refresh-on-Stale Safety Service:** effect entrypoints depend on `RuntimeSafetyService`, which compares the recorded proof with the current durable revision and re-audits stale evidence before admission. The raw process-local gate remains private storage behind that service.
- **Phase 143 — Direct Admission CAS:** direct execution acquires its SQLite execution lease only when the durable revision still matches the proved revision; bounded pre-admission retries are allowed only before any durable attempt/effect claim exists.
- **Phase 144 — Atomic Fleet Admission:** Fleet target selection captures one state revision, then execution-lease creation and `RUN_ADMITTED` commit atomically in one SQLite transaction guarded by that revision. There is no transient lease-without-run admission state.
- **Phase 145 — Workflow Admission CAS:** workflow execution creation compare-and-sets the proved durable revision in the same transaction that creates the execution; stale proofs are re-proved before any workflow admission fact exists.
- **Phase 146 — RUN-007 Governance & Documentation:** executable architecture checks, adversarial cross-process/CAS tests, README/AGENTS/SAFETY/WRITE_PATH guidance, and AD-072..AD-078 permanently encode revision-bound safety admission.

Rejected: timeless/TTL-based safety booleans, check-then-acquire admission without a SQLite CAS, splitting Fleet lease creation and `RUN_ADMITTED` across transactions, advancing the safety revision on heartbeat-only timestamps, per-entrypoint stale-proof logic, and compatibility methods preserving the old unversioned admission APIs.

## 139.0.0 — Phases 133–139: Prove-Before-Mutate Runtime Safety

- **Phase 133 — Startup Invariant Proof:** restart reconciliation now completes before `RuntimeSafetyService` records the process-local safety proof used for effect admission.
- **Phase 134 — Degraded Safe Mode:** failed invariant proof keeps read/Recovery surfaces available while direct effects, FleetRun admission, workflow starts and periodic workflow scheduling fail closed.
- **Phase 135 — Unified Mutation Safety Gate:** `RuntimeSafetyGate` is mandatory in `CapabilityExecutor`, `FleetRunManager` and `WorkflowService`; effect admission is blocked before leases, attempts, target selection or adapters.
- **Phase 136 — Structured Background Failures:** replace scheduler `last_error` strings with typed `BackgroundFailure` records carrying code, kind, retryability, stage, message and timestamp.
- **Phase 137 — Health/Recovery Convergence:** `SystemHealth` and `RecoveryStatus` expose the same `RuntimeSafetyProof`; Health and Recovery refresh the proof from current durable facts.
- **Phase 138 — Adversarial Admission Tests:** prove unproven/degraded gates block direct/Fleet/workflow work before side effects or durable admission and preserve typed scheduler failure semantics.
- **Phase 139 — RUN-006 Governance & Documentation:** executable architecture checks plus README/AGENTS/SAFETY and AD-065..AD-071 permanently encode `prove before mutate`.

Rejected: fail-open startup, automatic corruption repair, per-feature/route safety bypasses, durable `safe=true` shadow state, and silently restarting periodic background mutations after a degraded startup.

## 132.0.0 — Phases 126–132: Two-Stage Repository Effect Admission

- **Phase 126 — Explicit Attempt Stages:** split durable repository intent from external-effect admission. Fleet uses `REPOSITORY_CLAIMED` → `REPOSITORY_EFFECT_STARTED`; direct attempts use `CLAIMED` → `EFFECT_STARTED`. Delete the ambiguous `REPOSITORY_STARTED`, direct `STARTED`, and `Journal.start_repository()` surfaces outright.
- **Phase 127 — Repository State Fence:** add `RepositoryEffectFence` to re-check cancellation and the canonical repository fingerprint immediately before effects are admitted. Repository drift raises typed `REPOSITORY_STATE_CHANGED` and the adapter is never invoked.
- **Phase 128 — Pre-Effect Failure Semantics:** direct failures while still `CLAIMED` become `CONFIRMED_NOT_APPLIED` rather than `OUTCOME_UNKNOWN`; no unnecessary quarantine is created for work that provably never crossed the effect boundary.
- **Phase 129 — Restart Boundary Precision:** Fleet restart recovery treats claim-only interruption as retry-safe and reserves evidence reconciliation for effect-started attempts without canonical reports.
- **Phase 130 — Effect-Boundary Fault Injection:** add deterministic fault points after direct effect start, Fleet repository claim, and Fleet effect start so both sides of the external-effect boundary are testable.
- **Phase 131 — Completion Lineage:** Fleet projection requires the exact repository/operation identity to be claimed, then effect-started, before a completion report can attach to the run.
- **Phase 132 — RUN-005 Governance:** executable architecture rules, focused adversarial tests, README/AGENTS/WRITE_PATH guidance, and AD-058..AD-064 permanently encode `claim -> fence -> effect-start -> adapter -> commit`.

Rejected: a single generic `STARTED` state/event, compatibility aliases for removed attempt APIs, treating every post-claim exception as outcome-unknown, or pretending UV Fleet can lock repositories against arbitrary external tools. The durable fence detects drift; it does not claim an impossible filesystem-wide transaction.

## 125.0.0 — Phases 119–125: Pre-Live Convergence & Clean Repository

- **Phase 119 — Pre-Live Schema Genesis:** collapse the unreleased SQLite history to one current schema (`DATABASE_SCHEMA_VERSION = 1`) and remove the unused `OperationReport.schema_version` compatibility contract. Stale development databases are recreated, not migrated.
- **Phase 120 — Zero Compatibility Surface:** delete `scripts/stamp_api_types.py`, remove removed-path museums/compatibility sentinels, and make current ownership—not historical aliases—the contributor contract.
- **Phase 121 — Focused CLI Runtime Ownership:** reduce `cli_runtime.py` to a thin dispatcher and split direct operations, state management, recovery, and observability into narrow command owners with no forwarding aliases.
- **Phase 122 — Focused Frontend Governance:** replace the frontend-governance umbrella with independent FE-003..FE-010 contracts for utilities, tooling, mutations, diagnostics, UX, reliability, reads, and transport.
- **Phase 123 — Owner-Specific Hardening:** remove `HARD-001`/`hardening_contract.py`; domain errors, diagnostics, composition, execution, Journal, projections, and frontend transport are enforced only by their actual owners.
- **Phase 124 — Focused Test Fixtures:** delete generic `tests/helpers.py` and `tests/support.py`; use named factories/fakes for reports, repository fingerprints, runtime stacks, and adapter seams.
- **Phase 125 — Clean-Repo Governance:** add `PRELIVE-001`, `TEST-001`, AD-051..AD-057, and README/AGENTS policy that pre-release internals are deleted rather than wrapped or migrated.

Rejected: compatibility wrappers, deprecated internal routes, database migration chains for unreleased schemas, forwarding aliases, aggregate test helpers, and architecture checks that exist only to remember long-deleted filenames.

## 111.0.0

- Phase 105: add explicit runtime lifecycle state with one-way build/run/quiesce/close semantics.
- Phase 106: make the FleetRun supervisor quiesce without cancelling already-admitted queued tasks and forbid supervisor resurrection after shutdown.
- Phase 107: make graceful shutdown stop scheduling, quiesce admission, durably cancel active work when requested, drain workers, release leases, then close.
- Phase 108: add a SQLite direct-operation pre-effect attempt ledger and pass its operation identity through the canonical capability execution path.
- Phase 109: reconcile interrupted direct attempts at startup; unknown mutating effects quarantine replacement writes until explicit acknowledgement while read-only inspection remains available.
- Phase 110: require every capability to declare `CommandSafety` explicitly and expose direct-attempt inspection/acknowledgement developer commands.
- Phase 111: add RUN-003 executable governance, require the direct-attempt ledger in `CapabilityExecutor`, reject background restart after quiesce, surface quarantine as a clean CLI domain failure, and document the rejected shutdown/direct-write shortcuts.

## 104.0.0 — Phases 98–104: Crash-Safe Attempts & Recovery

- Phase 98: claim a deterministic repository operation ID and repository baseline before external effects, then propagate that identity through every capability adapter/runner.
- Phase 99: validate completion against the pre-effect attempt identity; make identical operation-report delivery idempotent while rejecting identity rebinding.
- Phase 100: move interrupted-run reconciliation into explicit `FleetRunRecovery` ownership after execution composition.
- Phase 101: classify restart states: safe pre-effect interruption, unknown effect outcome, partial durable completion, and fully durable completion missing only terminalization.
- Phase 102: expose uncertain repository/operation attempts through durable failure facts and `dev explain-run`.
- Phase 103: add adversarial crash-consistency tests and executable `RUN-002` governance.
- Phase 104: harden README/AGENTS/architecture decisions around at-most-once automatic replay and rejected blind-retry semantics.

Rejected: claiming false exactly-once semantics for Git/uv/filesystem effects, automatic replay of uncertain or partially committed work, and moving execution recovery back into persistence ownership.

## 97.0.0 — Phases 91–97: Atomic Run Consistency

- Durable workflow step claims and immutable workflow execution plans.
- One-fact FleetRun admission, idempotent fixed run identities, repository side-effect claims, serialized terminalization, and atomic cancellation fact/lease updates.
- Adversarial threaded atomicity tests and executable `RUN-001` governance.

## 90.0.0 — Phases 84–90: Focused Integration, Release Governance & Workflow Consistency

- Phase 84: make `VERSION` the release identity SSOT; add `release-stamp` and extend release drift checks to frontend package metadata and OpenAPI.
- Phase 85: decompose uv recipe execution into command/temporary ownership, advisory parsing, and report semantics behind a thin runner.
- Phase 86: model automatic Adopt UV migration as explicit plan, package execution, Git publication, and report stages with typed migration failures.
- Phase 87: delete the aggregate Python `engine/operations/common.py`; split cancellation-safe command execution, readiness/toolchain inspection, and validation into narrow owners; forbid generic source helper modules.
- Phase 88: replace the duplicated ReasonCode translation switch with a typed key convention and strengthen static locale auditing against generated ReasonCode values.
- Phase 89: decompose the architecture base contract into focused rule owners while retaining automatic rule discovery.
- Phase 90: eliminate the workflow FleetRun double-read TOCTOU race by making each advancement from one immutable run observation, with a deterministic regression test and `WF-001` guard.

Rejected again: weakening Journal/lease safety, adding persistent projection authority, merging frontend read/write controllers, and recombining focused integration owners merely to reduce file count.

## 83.0.0 — Phases 78–83: Contributor Flow and Focused Runtime Ownership

- Phase 78: split CLI parsing, state-free developer commands, and stateful runtime handlers; `cli.py` is a thin process entrypoint.
- Phase 79: split workflow definition/execution persistence and execution semantics; workflow failures are structured durable facts; database schema is v5.
- Phase 80: extracted `JournalFactStore` for hash-chain/SQLite/cache plumbing while `Journal` remains the domain facade.
- Phase 81: decomposed capability target selection into dependency, Python, and projection owners behind one thin registry.
- Phase 82: moved Fleet run polling/read diagnostics out of `FleetRunProvider` into a focused app infrastructure owner.
- Phase 83: architecture checks are discovered from contract modules and matched against the explainable rule registry; the runner no longer maintains a duplicate check list.

Rejected again: persistent projection authority, external queues, weakened SQLite/hash-chain safety, frontend import relaxation, and extra public Journal abstractions.

## 77.0.0 - 2026-08-10

### Phase 77 — Campaign Integration Decomposition

- Keep `CampaignRunner` as a thin typed dispatcher and move Python, dependency-group, review-preparation, validation, and report construction into focused integration owners.
- Replace dispatcher-level generic runtime failures with typed `CapabilityUnavailable` domain outcomes.
- Update executable automation/hardening guards so focused campaign ownership cannot collapse back into one branching implementation.

## 76.0.0 - 2026-08-10

### Phase 76 — Frontend Transport Policy Decomposition

- Reduce `createApiClient.ts` to typed endpoint mapping only.
- Move raw HTTP, read retry/timeout, response decoding, and request-correlation extraction into `app/api/httpTransport.ts`.
- Move canonical mutation admission/result/diagnostic policy into `app/api/mutationTransport.ts`.
- Enforce raw `fetch` ownership and prevent transport/mutation policy from drifting back into endpoint definitions.

## 75.0.0 - 2026-08-10

### Phase 75 — Structured Workflow Scheduler Lifecycle

- Move periodic worker lifecycle out of `WorkflowService` into runtime-owned `WorkflowScheduler`.
- Use a managed non-daemon worker that is started/stopped by `ApplicationRuntime` and FastAPI lifespan.
- Record scheduler tick/failure state instead of silently swallowing background exceptions.

## 74.0.0 - 2026-08-10

### Phase 74 — Journal Internal Ownership Decomposition

- Keep `JournalReadView` as the only public Journal read abstraction while moving disposable indexing to `journal_index.py`.
- Move write-time operation/run projection validation to `journal_projection.py`.
- Reduce `JournalReadView` to read-cut API ownership without introducing another public projection layer or second source of truth.

## 73.0.0 - 2026-08-10

### Phase 73 — Structured Background Failure Facts

- Replace fleet-run `error: str` terminal state with durable `FleetRunFailure`.
- Preserve machine code, semantic ErrorKind, retryability, failure stage, and message across submission, execution, and restart-recovery failures.
- Carry the structured failure through Journal projections, API contracts, History UX, workflow failure reporting, and developer run explanations.

## 72.0.0 - 2026-08-10

### Phase 72 — Composition Root & Entry-Point Parity

- Add `ApplicationRuntime` as the explicit single process composition root for SQLite/state, execution infrastructure, services, and managed background workers.
- Make FastAPI dependencies thin accessors over one cached runtime instead of independent service factories.
- Make stateful CLI commands build and deterministically close the same runtime model while keeping architecture/capability developer introspection state-free.
- Document and enforce that API/CLI entrypoints must not hand-wire parallel application graphs.

## 71.0.0 - 2026-08-10

### Phase 71 — Semantic Error Transport Contract

- Add transport-independent `ErrorKind` ownership to every expected `FleetDomainError`.
- Replace concrete-error HTTP `isinstance()` mapping with one semantic ErrorKind-to-status translation.
- Add invariant tests and architecture guards so new domain errors carry stable code, kind, and retryability semantics.

## 70.0.0 - 2026-08-10

### Phase 70 — Explainable Architecture Governance

- Add stable architecture rule IDs with owner, rationale, and remediation text.
- Add `uv-fleet dev architecture list` and `uv-fleet dev architecture explain <RULE-ID>`.
- Make architecture-check failures teach the violated rule instead of only rejecting the change.
- Harden `README.md`, `AGENTS.md`, and `ARCHITECTURE_DECISIONS.md` as executable drift-prevention documentation.

## 69.0.0 - 2026-08-10

### Phase 69 — Explicit Lease Heartbeat Ownership

- Make `SQLiteExecutionLeaseStore` a synchronous persistence adapter with no worker lifecycle.
- Move heartbeat threading into `ExecutionLeaseHeartbeat`, visibly owned by `ExecutionCoordinator`.
- Keep SQLite as cross-process execution authority while making lifecycle side effects explicit and testable.

## 68.0.0 - 2026-08-10

### Phase 68 — Revision-Aware Projection Performance

- Add a disposable process-local `JournalReadCache` keyed by verified journal head plus database/WAL signature.
- Reuse an immutable `JournalReadView` only while the authoritative persistence signature remains unchanged.
- Add `uv-fleet dev projection-profile` so future checkpoint/snapshot proposals require measured evidence.
- Preserve full hash-chain verification whenever persisted journal state changes.

## 67.0.0 - 2026-08-10

### Phase 67 — Projection Read Model Simplification

- Remove the public `JournalProjectionContext` layer.
- Make `JournalReadView` the single contributor-facing immutable Journal read cut with private indexes/folds.
- Keep projections pure while reducing the conceptual path to facts → immutable read view → domain result.

## 66.0.0 - 2026-08-10

### Phase 66 — Capability Golden Path & Scaffolding

- Add `uv-fleet dev capability show <id>` to trace definition, runner, adapter, selector, API, safety, and read owners.
- Add `uv-fleet dev capability scaffold` to generate a focused definition/test/checklist packet without mutating production architecture.
- Keep domain capability definitions separate from effectful adapters; solve discoverability with tooling rather than colocation.

## 65.0.0 - 2026-08-10

### Phase 65 — Automatic Execution Commit Safety

- Add `ExecutionCommitBoundary` as the only production path from adapter result to Journal operation commit.
- Revalidate execution ownership inside the boundary immediately before durable commit.
- Add executable guards that forbid services from bypassing the guarded commit path.

## 64.0.0 - 2026-08-10

### Phase 64 — Fleet Run Responsibility Decomposition

- Reduce `FleetRunManager` to admission, query, cancellation, task observation, and supervisor submission.
- Move admitted run lease activation and terminal journal state into `FleetRunExecution`.
- Move repository-level serial/parallel scheduling and per-target execution into `FleetTargetExecution`.
- Preserve the same lease/journal/cancellation safety semantics while making each lifecycle owner independently readable and testable.

## 63.0.0 - 2026-08-10

### Phase 63 — Granular Capability Registry Ownership

- Delete the 357-line aggregate `core/capabilities.py` policy/definition file.
- Split the immutable capability contract, registry composition, and engine/campaign/recipe/migration definitions into narrow owner modules.
- Keep `CapabilityDefinition` as the single semantic unit while preventing the registry from becoming a capability-policy junk drawer.
- Update imports, contributor documentation, and architecture guards to require explicit capability-family ownership.

## 62.0.0 - 2026-08-10

### Phase 62 — Capability Executor Port Decoupling

- Remove `CapabilityRunnerKind` knowledge from `CapabilityExecutor`; executor resolves a typed adapter from the canonical `CapabilityDefinition`.
- Add `CapabilityAdapterResolver` as the narrow execution port and move runner-family bindings into `DefaultCapabilityAdapterRegistry`.
- Keep adapter execution → ownership re-check → journal commit as the enforced safety order.
- Move fixed-adapter test seams into test support instead of production dispatch abstractions.

## 61.0.0 - 2026-08-10

### Phase 61 — End-to-End Diagnostic Correlation

- Assign a server-owned correlation ID to every HTTP request and expose it in both response headers and structured API errors.
- Preserve request correlation in frontend `ApiError` and the bounded application diagnostic store.
- Record read/write scope and causal revision alongside handled diagnostics without breaking diagnostic deduplication.
- Make handled failures traceable from UI diagnostic context back to the concrete API request.

## 60.0.0 - 2026-08-10

### Phase 60 — Single-Cut Fleet Projection

- Add one `FleetProjectionContext` per FleetSnapshot build so summary, attention, review preparation, and provenance reuse the same indexed inputs.
- Add `JournalProjectionContext.current_actions()` to resolve INIT/PLAN/UPDATE/VERIFY from one reverse repository-timeline pass.
- Make repository state projection consume that multi-action result instead of scanning the journal independently per action.
- Keep all projection contexts request-local and fully derived from the journal/state SSOT; no durable cache is introduced.

## 59.0.0 - 2026-08-10

### Phase 59 — Lease Port & Deterministic Ownership

- Introduce an SQLite-agnostic `ExecutionLeaseStore` contract and keep `SQLiteExecutionLeaseStore` as the persistence adapter.
- Inject lease clock/process-liveness through `LeaseEnvironment` and lease timing through `LeasePolicy` for deterministic expiry tests.
- Remove legacy execution error aliases in favor of the canonical domain error hierarchy.
- Keep heartbeat ownership local, non-daemon, and joined by its context owner.

## 58.0.0 - 2026-08-10

### Phase 58 — Tamper-Evident Journal Integrity

- Canonically encode every journal fact and chain commits with SHA-256 `previous_hash`/`fact_hash` values.
- Verify the complete hash chain before any journal projection and raise `JournalCorruption` on payload or chain tampering.
- Raise the pre-live SQLite schema to version 4 rather than carrying a legacy compatibility migration.
- Use SQLite `synchronous=FULL` for the journal/state durability boundary.

## 57.0.0 - 2026-08-10

### Phase 57 — Complete Domain Failure Semantics

- Replace remaining expected service/API `ValueError`, `KeyError`, route `HTTPException`, and exception-string branching with stable `FleetDomainError` subclasses.
- Centralize HTTP status/code mapping for repository, location, filesystem, workflow, security, durable-state, and schema failures.
- Validate user-supplied operation targets through a typed target factory that translates validation failures into `InvalidRequest`.
- Keep generic exceptions only where they represent internal programming/model invariants rather than cross-boundary semantics.

## 56.0.0 - 2026-08-10

### Phase 56 — Cross-Boundary Causality Coordination

- Keep read and mutation controllers semantically separate while extracting a shared `ConcurrencyGeneration` primitive for identity/generation authority.
- Add a monotonic frontend `CausalityClock`; accepted writes publish a causal revision and invalidated reads must be accepted at or after that revision.
- Carry causal revision through `WriteCommandResult` and `ReadResource` without conflating it with authoritative backend journal/state revisions.
- Enforce shared causality and controller separation through executable frontend architecture guards.

## 55.0.0 - 2026-08-10

### Phase 55 — Projection Efficiency

- Add request-local `JournalProjectionContext` indexing operation facts, repository timelines, run events, queued revisions, and one folded state per run.
- Make each immutable `JournalReadView` reuse that projection context for run detail, history, latest-run, event, and repository queries.
- Add a deterministic test proving repeated reads from one pinned cut do not refold run event streams.
- Deliberately avoid durable projection checkpoints until measured replay cost justifies a derived cache and replay-parity burden.

## 54.0.0 - 2026-08-10

### Phase 54 — Structured Run Execution

- Replace FleetRunManager's unmanaged daemon launch with an owned `RunExecutionSupervisor` and tracked task lifecycle.
- Preserve local SQLite lease authority and context-owned repository worker pools; no external queue/service dependency is introduced.
- Reject duplicate run submission, expose task snapshots, and make supervisor shutdown/restart deterministic across app lifespans.
- Keep cancellation, ownership, and terminal journal state under the existing execution coordinator and journal contracts.

## 53.0.0 - 2026-08-10

### Phase 53 — Capability Definition & Target Ownership

- Merge capability descriptor/policy duplication into one immutable `CapabilityDefinition` registry entry.
- Move target selection and prerequisite admission out of `FleetService` into `FleetTargetSelector` and `FleetCapabilityAdmission`.
- Publish only generated `CapabilityInfo` API contracts; remove the former descriptor compatibility surface.
- Make capability execution use typed adapter ports keyed by the canonical runner kind.

## 52.0.0 - 2026-08-10

### Phase 52 — Execution Safety & Explicit Failure Semantics

- Add typed domain failures for invalid transitions, missing runs/operations, capability/target failures, journal conflict, execution contention, and lost ownership.
- Move legal run lifecycle transitions into an explicit, independently testable transition table.
- Replace loose callable execution adapters with `CapabilityAdapter` / `CapabilityExecutionRequest` contracts and remove the production `uniform` test seam.
- Preserve and test the critical safety order: adapter execution → ownership re-check → canonical journal commit.

## 51.0.0 - 2026-08-10

### Phase 51 — Deterministic Read State & Data Freshness

- Add canonical `ReadResource<T>` lifecycle states for initial loading, background refresh, fresh data, stale-but-usable data, and unrecoverable read failure.
- Add scoped `ReadController` tokens with identity invalidation and `AbortSignal` transport cancellation so late reads cannot overwrite newer user intent.
- Centralize mutation-to-read invalidation rules so write hooks no longer manually orchestrate dependent refreshes.
- Add an explicit bootstrap state machine for backend availability, configuration readiness, Fleet loading, recovery, and ready state.
- Convert feature reads and fleet-run polling to the shared read runtime, retaining usable data during recoverable refresh failures.
- Extend the service-free app fixture with deterministic late-response and stale-refresh scenarios and enforce read lifecycle ownership through architecture, ESLint, and Dependency Cruiser guards.

## 50.0.0 - 2026-08-10

### Phase 50 — Reliability Quality Systems

- Upgrade mutation admission to scoped generation tokens that synchronously reject overlap, invalidate on UI identity changes, and discard superseded responses before they can update feature state.
- Add an injectable service-free `ApiClient` fixture and full-app navigation/edit/save test path with no network or mock server.
- Add fatal app and feature-local error boundaries so render failures degrade to recovery surfaces instead of taking down unrelated UI.
- Replace the nominal coverage threshold with a tracked one-way `quality-floors.json` ratchet for Python and frontend coverage metrics.
- Add a dependency-free static i18n parity audit; it immediately fixed an existing onboarding key mismatch and now validates all supported locale key sets and source references.

## 49.0.0 - 2026-08-10

- Introduce a semantic theme-token SSOT and split the former global stylesheet into narrow UX ownership modules.
- Modernize Fleet, History, Tools, Settings, and Help around scannability, natural document flow, responsive adaptations, and accessible interaction states.
- Render mutation staleness and refresh-required outcomes through a shared non-blocking recovery surface.
- Add responsive repository records, mobile History context recovery, reduced-motion/focus-visible behavior, and a build-enforced 125 KiB CSS budget.
- Enforce visual-token ownership and removal of aggregate base styles through executable architecture checks.

## 48.0.0 - 2026-08-10

### Phase 48 — Executable Frontend Governance

- Forbid aggregate utility junk drawers and enforce narrow helper-module scope through architecture checks.
- Added a canonical `WriteCommandResult<T>` lifecycle (`saved`, `saved-refresh-required`, `stale`, `write-error`) for every API mutation and removed feature-level mutation try/catch ownership.
- Added session-scoped `appDiagnosticStore` ownership with bounded deduplication and centralized redaction; handled API failures are recorded only at the canonical client boundary.
- Added Dependency Cruiser graph rules for cycles/layer boundaries, Knip dead-surface checks, and stricter ESLint alias/public-feature-root rules; all are part of the frontend build check.

## 47.0.0 - 2026-08-10

### Phase 47 — Decoupled Layered Frontend

- Established strict `app` / `features` / `domain` / `components/common` ownership and named feature-root entrypoints.
- Removed page-level aggregator hooks and the shared run-monitor hook; pages now compose focused feature hooks directly while `FleetRunProvider` owns only app-global run lifecycle.
- Added `ApiClientProvider` and a framework-agnostic `ApiClient` contract so features never call backend/provider integrations directly.
- Added a token-based `MutationController` that acquires write ownership synchronously and rejects overlapping mutations.
- Moved generated API types/enums into `domain` and added generated runtime contracts used to validate every API request body and response.
- Enforced no `index.ts` barrels, no deep relative imports, no cross-feature internal imports, framework-agnostic domain code, and zero handwritten `any`.

## 46.0.0 - 2026-08-10

Pre-live breaking architecture reset. Compatibility with earlier internal layouts is intentionally not preserved.

### Phase 42 — Native Python Engine

- Removed the standalone shell/mani execution architecture, installers, shell reporter, portable state-vocabulary artifact and legacy shell test harness.
- GUI and CLI now use one typed Python Git/uv engine with cancellable process-group command execution.
- Added focused native engine operation modules and Python tests.

### Phase 43 — Frontend State Decomposition

- Removed the `useOverviewData` mega-hook.
- Fleet, History, Tools and Settings now own their own data hooks.
- Shared `useRunMonitor` owns only active-run polling, reconnect and cancellation.

### Phase 44 — CapabilityExecutor

- Removed `OperationService`, `ProductOperationRunner`, the operation-runner port and fleet-execution pass-through layer.
- `FleetService` owns admission/read-side decisions; `FleetRunManager` owns lifecycle; `CapabilityExecutor` owns one-repository execution and canonical result commit.

### Phase 45 — Private Execution Lease

- Exposed only `ExecutionCoordinator`/`ExecutionSession` to application layers.
- Moved the SQLite lease store behind a private runtime implementation boundary.

### Phase 46 — Modern Tests & Self-Inspection

- Removed the legacy shell test architecture and generated shell vocabulary pipeline.
- Added `uv-fleet dev architecture` to print current write/read paths, generated files, removed legacy paths and largest sources.
- Updated architecture guards and contributor docs to enforce the current Python-only architecture.

## 118.0.0 — Evidence-Based Recovery & Invariant Proof

### Phase 112 — Repository Reconciliation
- Added `RepositoryReconciler` and typed applied/not-applied/partial/indeterminate evidence classification.
- Uncertain attempts compare the durable pre-effect baseline with current repository evidence instead of requiring immediate manual guessing.

### Phase 113 — Typed Recovery State Machine
- Persisted reconciliation state/result and `state_revision` CAS for direct attempts.
- Manual acknowledgement now requires a prior partial/indeterminate reconciliation outcome.

### Phase 114 — Repository Baseline Provenance
- Direct and Fleet repository attempts capture compact pre-effect repository fingerprints before external effects.
- Baselines remain provenance evidence, never an alternate Fleet state SSOT.

### Phase 115 — System Invariant Auditor
- Added read-only cross-authority checks for Journal integrity, FleetRun/lease consistency, workflow admission and direct-attempt/report state.

### Phase 116 — Explicit Repair Plans
- Added typed repair-plan output that proposes reconciliation/inspection/restart-recovery actions without executing a generic repair engine.

### Phase 117 — Deterministic Fault Injection
- Added named execution fault points and test/dev injectors for exact crash-window verification; production remains `NoFaultInjector`.

### Phase 118 — Recovery UX & Anti-Drift Governance
- Added recovery API/page, invariant/reconciliation visibility, and evidence-gated acknowledgement.
- Added `RUN-004` plus AD-044..AD-050 and strengthened README/AGENTS rejected-simplification policy.
