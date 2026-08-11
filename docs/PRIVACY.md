# Privacy and fully local operation

UV Fleet is a fully local developer control plane. React, FastAPI, Git, uv, pytest, repository discovery, and state projection all execute on the developer machine.

## Browser storage

Harmless presentation preferences may persist through the dedicated `ux/src/app/preferences.ts` boundary. Today this includes the selected language.

The browser must not become a second source of truth for repository/business state. Do not persist repository locations, exclusions, readiness, operation reports, fleet runs/progress, Git/uv state, or source contents in localStorage, sessionStorage, IndexedDB, cookies, or another browser database.

## Durable backend state

UV Fleet intentionally persists its backend-owned local state in one SQLite database:

- configured repository locations;
- repository exclusion policy (canonical path, reason, timestamp);
- immutable `OperationReport` journal facts;
- immutable fleet lifecycle events;
- saved workflow definitions and workflow-execution orchestration facts;
- one renewable execution-lease row containing local coordination metadata such as owner PID, heartbeat timestamp, run ID, and cancellation request timestamp while work is active.

The default database lives in the operating system's local application-data area. Set `UV_FLEET_DB` to override the path. The database contains metadata and structured operation results, not repository source-file contents.

`LocalState.read_view()` reads locations, exclusions, and the append-only journal in one SQLite read transaction. A published `FleetSnapshot` therefore represents one consistent database cut rather than a mixture of independently timed reads. Execution-lease heartbeats are coordination traffic rather than application facts, so they deliberately do not advance `durable_revision` or change snapshot identity.

On restart, history and configured scope persist. Results produced by an earlier application session project as `STALE` until revalidated in the current session. A still-live execution owner is respected rather than "recovered" by another backend process. Once the previous lease is genuinely abandoned, an interrupted cancellation is finalized as `CANCELLED`; another abandoned non-terminal run is recorded as failed instead of leaving a permanent active-run lock.

UI-triggered engine execution still disables persistent engine report/history output. The engine writes its structured report to an OS temporary directory, FastAPI validates and commits the canonical report to SQLite, and the temporary directory is deleted.

## Network boundaries

The supported server command binds only to loopback (`127.0.0.1`, `localhost`, or `::1`). FastAPI adds same-origin Content Security Policy and trusted-host restrictions.

The React application talks only to the local `/api` boundary. UV Fleet does not add telemetry, analytics, or a source-code upload service.
Opt-in watch notifications use the browser/operating-system Notification API only after the user grants permission. Notification text is generated locally from workflow health-change projections; UV Fleet does not send notification content to a remote service.

Dependency maintenance itself can require network access: Git can contact configured remotes, uv can contact configured package indexes, and security-audit operations can contact their configured advisory service.

## Enforcement

`make check` enforces the local-app/SSOT contract through ESLint and `scripts/check_architecture.py`. Browser business-state persistence, telemetry beacons, external frontend URLs, extra backend persistence stores, and direct SQLite access outside the persistence boundary fail the quality gate. Direct localStorage access is allowed only through `ux/src/app/preferences.ts` for harmless presentation preferences.
