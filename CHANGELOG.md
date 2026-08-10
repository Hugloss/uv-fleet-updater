# Changelog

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
