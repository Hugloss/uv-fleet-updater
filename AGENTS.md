# UV Fleet contributor guide

UV Fleet is pre-live. Prefer the cleanest current architecture over compatibility with deleted internal APIs.

## Start here

1. Read `docs/development/CODE_TOUR.md`.
2. Use `uv run uv-fleet dev architecture` to inspect the current write/read paths.
3. Put behavior in the owning layer; do not create shadow state.
4. Run `make architecture` and `make check-generated` before finishing.

## Dependency direction

```text
API -> services -> core/runtime/integrations -> engine adapters
                         core has no service/API dependency
React -> HTTP API only
```

## Three SSOT rules

1. **Durable facts:** SQLite locations/exclusions + append-only Journal own persisted application facts.
2. **Read truth:** acquire one `LocalStateReadView`; derive UI state with pure projections. Do not persist summaries/attention/readiness as parallel truth.
3. **Execution truth:** capability policy lives in `core/capabilities.py`; one-repository execution/commit lives in `CapabilityExecutor`; fleet lifecycle lives in `FleetRunManager`.

## Add a capability

Use the Capability Registry. Do not add action-specific execution branches to `FleetService` or React when a capability definition can express the rule. See `docs/development/ADDING_A_CAPABILITY.md`.

## Engine

There is one native Python engine under `src/uv_fleet/engine/`. GUI and CLI use the same implementation. Do not add shell/mani/legacy execution paths. Command execution must go through the typed cancellable command layer.

## Runtime execution

Application layers use `ExecutionCoordinator` / `ExecutionSession`. The SQLite execution lease store is private runtime infrastructure and must not be imported by services, API, or integrations.

## Frontend architecture

Use strict ownership:

- `ux/src/app/`: shell orchestration, providers, pages, and truly app-global state such as the active fleet run.
- `ux/src/features/<feature>/`: feature UI plus small single-purpose hooks. Other layers may import a feature only through its named `<Feature>Feature.ts` root file.
- `ux/src/domain/`: framework-agnostic API contracts, business rules, transforms, and reusable cross-feature logic.
- `ux/src/components/common/`: business-free UI primitives.

Do not create controller/manager/aggregator hooks. Pages compose focused hooks directly. Feature hooks may access the backend only through `ApiClientProvider`; raw `fetch` belongs only in `app/createApiClient.ts`. Every write goes through the token-based `MutationController` and returns `WriteCommandResult` (`saved`, `saved-refresh-required`, `stale`, or `write-error`). Handled API failures are recorded only by the bounded session `appDiagnosticStore`, which owns redaction and deduplication. Do not add aggregate `utils.ts`/`helpers.ts` junk drawers: helper-like modules must have one narrow owner responsibility. Do not add `index.ts` barrels, relative source imports, or `any`. ESLint, Dependency Cruiser, Knip, and `make architecture` are build-time architecture gates.

## Generated files

Never hand-edit:

- `ux/openapi.json`
- `ux/src/domain/api/generated/schema.d.ts`
- `ux/src/domain/api/generated/enums.ts`
- `ux/src/domain/api/generated/contracts.json`

Run `make generate` and `make check-generated`.

## Junior/default UX

Standard mode must keep the guided path obvious: select repos -> Check -> fix issues -> Preview -> Update -> inspect -> Prepare review. Advanced tools/diagnostics belong in Tools or Settings -> Advanced.

## Size / complexity

Architecture checks enforce source-size and ownership limits. Prefer focused pure modules over generic frameworks.

## Debugging

```bash
uv run uv-fleet dev architecture
uv run uv-fleet dev explain-run <run-id>
```

See `docs/development/DEBUGGING.md`.
