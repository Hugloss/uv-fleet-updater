# Changelog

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
