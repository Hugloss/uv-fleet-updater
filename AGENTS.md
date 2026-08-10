# AGENTS.md — UV Fleet contributor contract

UV Fleet is designed so junior developers and coding agents can make safe changes without understanding the whole system first.

## Start here

1. Read `docs/development/CODE_TOUR.md`.
2. Decide whether your change belongs to the **write path**, **read path**, **integration boundary**, or **React presentation**.
3. Follow the dependency direction below.
4. Add/adjust tests before changing canonical state semantics.
5. Run `make generate` after contract/model changes.
6. Run `make check-generated`, `make architecture`, and the relevant tests before finishing.

## Dependency direction

Backend:

```text
api → services → core
         ↓
 integrations / runtime
```

Frontend:

```text
app → pages → features → components
             ↓
           api / i18n
```

Rules:

- `core` never imports API, services, runtime, or integrations.
- services do not import FastAPI routes.
- subprocess/Git/uv calls belong in integrations or the standalone engine boundary.
- FastAPI routes translate HTTP ↔ service calls; do not build workflows in routes.
- React HTTP goes through `ux/src/api/client.ts`; no feature/component may call `fetch()` directly.
- user-facing React strings use i18n resources.

## Three non-negotiable SSOT rules

1. **Facts:** `OperationReport` and append-only journal events are canonical historical facts. Never recover business state by parsing stdout or UI state.
2. **Writes:** `Journal` is the only writer of operation/run facts. `LocalDatabase` is the only durable app database. Do not add shadow result/run/issue/history stores.
3. **Reads:** capture one `LocalStateReadView` / `JournalReadView`, then derive current state through pure core projections. Do not mutate projections or mix revisions.

Detailed invariants: `docs/development/SSOT.md`.

## Adding a capability

Use the Capability Registry. Do not add action-specific branches back into `FleetService` or `ProductOperationRunner`.

See `docs/development/ADDING_A_CAPABILITY.md`.

## Generated files

Never hand-edit generated machine contracts:

- `ux/openapi.json`
- `ux/src/api/generated/`
- `src/uv_fleet/engine/generated/`

Use:

```bash
make generate
make check-generated
```

See `docs/development/GENERATED_FILES.md`.

## Junior-first UX contract

The default GUI is a task interface:

```text
Select repositories → Check fleet → Resolve issues → Preview updates → Update → Inspect / Prepare review
```

- Standard mode is the default.
- advanced capabilities belong in Tools.
- technical diagnostics belong under Settings → Advanced or expandable Technical details.
- do not restore a monolithic Overview page.
- default failures explain **What happened / What this means / What to do** before codes/IDs.

## Engine contract

`src/uv_fleet/engine/uv-fleet-updater.sh` is only a thin standalone launcher. Deterministic shell responsibilities are split under `engine/shell/`; application execution enters through the typed Python `EngineRunner`/`EngineInvocation` boundary.

Do not rebuild a monolithic engine script. See `docs/development/ENGINE.md`.

## Code-size limits

Hard ceilings:

- Python source/test: 600 lines
- Python function: 70 lines
- Python class: 220 lines
- TS/TSX source/test: 600 lines
- shell module: 500 lines

Prefer a clear owner module well before the ceiling.

## Debugging

To trace a durable fleet run:

```bash
uv run uv-fleet dev explain-run <fleet-run-id>
```

See `docs/development/DEBUGGING.md`.

## Before you finish

```bash
make generate          # only if contracts/models changed
make check-generated
make architecture
uv run pytest
```

If frontend dependencies are installed, also run `make check-ux`.
