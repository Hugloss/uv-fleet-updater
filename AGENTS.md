# UV Fleet agent/contributor contract
UV Fleet is pre-live. Prefer the cleanest current architecture over compatibility with deleted internal APIs, but **do not simplify away safety or SSOT guarantees merely because a local alternative looks shorter**.
## Start every non-trivial change here
1. Run `uv run uv-fleet dev architecture`.
2. Run `uv run uv-fleet dev architecture list`; use `... explain <RULE-ID>` for an unfamiliar rule.
3. Read `docs/development/ARCHITECTURE_DECISIONS.md` before changing execution, Journal, projection, lease, capability, or frontend concurrency behavior.
4. For capability work, run `uv run uv-fleet dev capability show <id>` or `... capability scaffold ...` before tracing modules manually.
5. **Pre-live clean repo:** delete obsolete internal APIs outright; do not add aliases, wrappers, schema migrations, or dual paths. A stale local DB is recreated, not migrated.
6. Run `make architecture`, `make check-generated`, focused tests, and the quality ratchet before finishing.
## Dependency direction
```text
API -> services -> runtime/integrations/engine + core
core has no service/API/runtime dependency
React -> loopback HTTP API only
```
## Durable/read/execution SSOT
0. **Composition:** `ApplicationRuntime` is the one process composition root. API dependencies resolve its fields; stateful CLI commands build and close it. Do not hand-wire a second service graph in an entrypoint.
1. **Durable facts:** SQLite locations/exclusions + append-only tamper-evident Journal own persisted application truth.
2. **Read truth:** acquire one `LocalStateReadView`; its `JournalReadView` is the only contributor-facing Journal read abstraction. It verifies facts, builds private disposable indexes and feeds pure projections. Never persist summaries/readiness/attention as parallel truth.
3. **Execution truth:** one `CapabilityDefinition` owns capability semantics; resolve `(action, target)` once into `ResolvedCapabilityIntent`; `FleetTargetSelector` / `FleetCapabilityAdmission` own eligibility; adapters own effects; `ExecutionCommitBoundary` owns the mandatory ownership re-check before Journal commit.
4. **Safety/admission observation:** one ephemeral **Runtime Safety Cut** reads Journal, lease, direct attempts, workflows, and `durable_revision` from one SQLite transaction. Fleet admission additionally reads `LocalStateReadView` from that **same transaction** through `FleetAdmissionPlanner`; target selection consumes the captured state and `FleetRunManager` performs one CAS attempt. It is not a cache/SSOT.
5. **Effect lifecycle:** direct and Fleet repository work share the EffectAttempt transition policy (`CLAIMED -> EFFECT_STARTED -> completed/reconciled outcome`). Direct storage and Fleet Journal representation may differ; completed reports remain Journal-owned.
6. **Projection authority:** named projection builders own derived semantics. Pydantic read models validate structural/local invariants; they must not rebuild their projection to prove themselves.
## Non-negotiable safety decisions
- **Execution result != commit authority.** Adapters can outlive their lease. Production execution commits go through `ExecutionCommitBoundary`; services must not call `Journal.commit_operation()` directly.
- **Keep the Journal hash chain.** It is intentional tamper/corruption evidence for the authoritative log. Never let a cache bypass verification after the DB/WAL changes.
- **Keep SQLite lease authority.** GUI and CLI may execute in different processes. Do not replace it with process-memory locking because “the app is local”.
- **Heartbeat lifecycle belongs to execution, not storage.** `SQLiteExecutionLeaseStore` stays synchronous; `ExecutionLeaseHeartbeat` is visibly owned by `ExecutionCoordinator`.
- **Read cache is disposable derived state.** `JournalReadView` may be reused only when its verified cache key remains current. Persistent checkpoints require measured performance evidence and replay-parity tests.
- **Prove before mutate.** Restart recovery -> one transactional **Runtime Safety Cut** -> one **revision-bound safety proof**. A **stale proof** must be refreshed; direct/workflow admission CASes its durable revision and Fleet admission atomically commits **lease + RUN_ADMITTED** against it. Effects fail closed unless `PROVEN_SAFE`; never use fail-open admission or automatic corruption repair.
- **Async run failures are facts.** Persist `FleetRunFailure` (`code`, `kind`, `retryable`, `stage`, `message`), never only an exception string.
## Current focused ownership
- `cli.py` is process entry only; `cli_runtime.py` only dispatches. Stateful operation/state/recovery/observability commands have separate `cli_runtime_*` owners. State-free developer inspection must never open `ApplicationRuntime`.
- Workflow definitions, execution facts, and execution semantics have separate owners. Persist `WorkflowFailure`, never a new plain `error` string.
- `JournalFactStore` is private persistence/integrity plumbing. `Journal` remains the domain facade; do not expose `JournalFactStore` to services or create another public Journal read/write abstraction.
- `FleetTargetSelector` is a thin registry. Put family-specific eligibility in the focused target-selection owner instead of adding branches to FleetService/FleetTargetSelector.
- `FleetRunProvider` owns React state/actions only. Polling timers, retry/backoff, read diagnostics and event transport stay in `app/fleetRun/watchFleetRun.ts`.
- Architecture checks are discoverable contracts. Add rule metadata to `ARCHITECTURE_RULES` and an executable `check_*` contract; do not restore a manually duplicated runner tuple.
- `VERSION` is the release identity SSOT. Never bump Python/frontend/OpenAPI versions independently. Change `VERSION`, run `make release-stamp`, then `make generate`; `REL-001` verifies every mirror.
- `UvRecipeRunner` is orchestration only. Temporary command construction belongs to `recipe_command.py`, advisory extraction to `recipe_advisories.py`, and report/result semantics to `recipe_reporting.py`.
- `MigrationRunner` coordinates only. Pure command/file policy belongs to `migration_plan.py`, package-manager effects to `migration_execution.py`, local Git publication to `migration_git.py`, and result construction to `migration_reporting.py`. Migration precondition failures use typed domain errors.
- Python source may not add aggregate `common.py`, `utils.py`, or `helpers.py` modules. The former `engine/operations/common.py` was split into explicit command, readiness, and validation owners.
- ReasonCode explanation translation keys are a naming convention, not a switch table. `repositoryExplanations.ts` derives keys and `check-i18n-keys.mjs` proves every generated ReasonCode has all four fields in every locale.
- Architecture rule modules remain focused. Frontend utility/tooling/mutation/diagnostic/UX/reliability/read/transport rules have separate contracts; there is no umbrella hardening contract.
- Workflow advancement decides from one `FleetRunDetail` observation through the workflow transition owner; never re-read the same active run inside one step decision.
- Frontend mutation invalidation is resource-based: mutations declare `ReadResource`s, and the resource map resolves affected read scopes. Keep `ReadController` and `MutationController` separate.
- `ApplicationRuntime` may delegate to named composition functions, but it remains the one statically visible root. No DI container, service locator, or dictionary registry.
- `DurableScopeMutationGuard` owns the rule that configured Fleet scope may change only when there is no live execution lease and no active FleetRun. `LocalState` delegates; it must not reconstruct execution coordination or inspect active-run semantics itself.
- `engine/operations/update.py` owns effects/evidence gathering; `update_outcome.py` owns the pure precedence from `UpdateEvidence` to reason/verdict/return code. Keep those responsibilities separate.
- Fleet HTTP implementation ownership is split across focused `fleet_snapshot`, `fleet_runs`, `fleet_campaigns`, `fleet_command_center`, `fleet_security`, and `fleet_migration` route modules. Public `/api/fleet/...` URLs do not justify a broad route owner.
- Local npm peer validation stays strict. While jsx-a11y 6.10.2 excludes ESLint v10, keep `eslint` + `@eslint/js` on compatible v9 and retain the scoped `eslint: "$eslint"` override; never add `--legacy-peer-deps`.
## Atomic run guarantees
- **At-most-once automatic replay:** repository attempts claim a deterministic operation ID before effects; restart recovery never auto-replays an attempt whose effect outcome is unknown or a partially committed run.
- **Effect boundary:** claim -> fence -> effect-start -> adapter -> commit. A durable claim is not proof that effects began; only an effect-started attempt may become outcome-unknown.
## Graceful shutdown and direct-effect quarantine
- **Graceful shutdown is a transaction.** Stop workflow scheduling, quiesce FleetRun admission, durably request cancellation when not draining to completion, wait for admitted workers to terminalize/release their lease, then close the runtime. Never cancel queued admitted futures, restart background work after quiesce, or reopen a closed supervisor.
- **Direct-effect quarantine:** every direct capability execution requires the durable attempt ledger and claims an operation ID plus baseline before effects. A missing canonical report becomes `OUTCOME_UNKNOWN` and must be reconciled first; `CONFIRMED_NOT_APPLIED` reopens retry automatically, while partial/indeterminate outcomes remain blocked until inspection + acknowledgement. Read-only inspection remains allowed.
- Every capability declares `CommandSafety` explicitly. Do not default or infer a new capability to read-only.
- Completed operation history remains Journal-owned; `direct_operation_attempts` is coordination/recovery state only, never a second report SSOT.
## Capability work
Use the golden path in `docs/development/ADDING_A_CAPABILITY.md`.
Do not colocate `CapabilityDefinition` with runtime adapter code. Domain definition and side effects intentionally live in different layers. DX is provided by tooling, not dependency inversion violations.
A normal capability must not add action-specific branches to `FleetService`, `FleetRunManager`, or frontend concurrency lifecycle. Reuse an existing runner family/selector when its semantics fit.
## Domain errors
Expected cross-boundary failures use `FleetDomainError` subclasses. Every class has:
- stable `code`;
- transport-independent `ErrorKind`;
- explicit `retryable` semantics.
The API maps `ErrorKind` to HTTP status. Do not reintroduce exception-string inspection or a per-error `isinstance()` mapping tree. Generic `ValueError`/`RuntimeError` are for internal model/programming invariants only, never normal service/API outcomes.

## Frontend architecture
- `ux/src/app/`: shell/providers/pages/app-global lifecycle.
- `ux/src/features/<feature>/`: feature UI + small single-purpose hooks; external imports use the named `<Feature>Feature.ts` root.
- `ux/src/domain/`: framework-agnostic contracts/business transforms/concurrency.
- `ux/src/components/common/`: business-free primitives.
Do not create controller/manager/aggregator hooks. Feature hooks access backend only through `ApiClientProvider`; raw `fetch` belongs only in API infrastructure.
Every API write uses `MutationController` + `WriteCommandResult`; there is no “simple/untracked mutation” escape hatch. `ReadController` remains separate because read authority and write admission are different semantics. They may share only narrow generation/causality primitives.
Handled API failures are recorded only by `appDiagnosticStore`, which owns redaction/deduplication/request correlation. Do not duplicate logging in components.
`createApiClient.ts` maps endpoints only. Raw `fetch`/GET retry/timeout/request-ID parsing belong to `app/api/httpTransport.ts`; mutation admission/result/diagnostic policy belongs to `app/api/mutationTransport.ts`. Do not recombine these concerns.
No aggregate `utils.ts` / `helpers.ts`, no `index.ts` barrels, no relative source imports, no TypeScript `any`. Do not relax these rules for convenience; use feature roots and architecture tooling instead.

## Rejected simplifications — do not retry without new evidence
| Proposal | Decision | Why |
|---|---|---|
| Remove Journal hash chain | Reject | Weakens corruption/tamper detection of authoritative facts. |
| Replace SQLite lease with memory/file-only lock | Reject | Weakens GUI/CLI cross-process safety. |
| Put capability definition + adapter in one module | Reject | Mixes domain policy with side effects and reverses dependency ownership. |
| Move lease assertion into raw Journal | Reject | Journal should own facts, not execution mechanics; use `ExecutionCommitBoundary`. |
| Merge ReadController + MutationController | Reject | Different questions: response authority vs write admission. |
| Turn direct operations into FleetRuns only to share execution code | Reject | Direct and Fleet are different orchestration contexts; share EffectAttempt semantics instead of importing Fleet lifecycle into synchronous direct work. |
| Add a generic Saga framework | Reject | Fleet/workflow already have explicit domain-specific durable state machines; a Saga runtime adds vocabulary and indirection without removing the external-effect uncertainty. |
| Add a generic `StateProjection<T>` framework | Reject | Named projections communicate business meaning; generic hooks/registrations hide the semantic owner and do not remove domain rules. |
| Replace `ApplicationRuntime` with DI/service locator/registry | Reject | Hidden runtime lookup makes constructor ownership and API/CLI graph drift harder to inspect; split explicit composition into named build functions instead. |
| Remove `ExecutionCommitBoundary` because admission is atomic | Reject | Admission proves authority before work; commit fencing proves the worker still owns authority after the external effect returns. |
| Treat direct-attempt rows as completed-result SSOT | Reject | They are pre-result coordination/recovery evidence. Canonical `OperationReport` history remains Journal-owned. |
| Add another safety manager or persist a safety snapshot | Reject | One Runtime Safety Cut + auditor + gate already separates observation/classification/admission; another durable/process-local owner creates proof drift. |
| Restore FleetRunManager proof/selection retry loops | Reject | Fleet safety and durable Fleet state now come from one SQLite observation. A stale CAS means the whole plan is stale; hidden convergence loops make admission ownership harder to reason about. |
| Put lease/active-run mutation policy back in `LocalState` | Reject | Persistence should execute scope changes, not know execution-coordinator/run-lifecycle internals; use `DurableScopeMutationGuard`. |
| Inline update reason/verdict precedence in `update.py` | Reject | It mixes side effects with policy and makes late result rewriting hard to audit; classify immutable `UpdateEvidence` in the pure outcome owner. |
| Restore one broad `api/routes/fleet.py` | Reject | Snapshot, runs, campaigns, security, migration and command-center HTTP resources change independently; keep focused implementation owners without changing URLs. |
| Force an unsupported ESLint major with `--legacy-peer-deps` or override-only reasoning | Reject | npm 10 overrides do not rewrite excluded peer majors; choose a declared-compatible root ESLint and keep strict validation. |
| Hold the Runtime Safety Cut transaction across filesystem/subprocess work | Reject | Long-lived SQLite reads do not make external effects atomic and would increase contention; close the cut, then use revision CAS/fences. |
| Add untracked frontend mutations | Reject | Creates a second race/error lifecycle. |
| Persist projection snapshots immediately | Reject for now | Current verified revision cache is cheaper; measure first with `dev projection-profile`. |
| Allow frontend barrels/deep relative imports | Reject | Recreates public-surface/cycle drift; tooling solves discoverability instead. |
| Add external task queue for local runs | Reject for now | Structured local supervisor + SQLite lease already owns required lifecycle. |
| Hand-wire separate API/CLI service graphs | Reject | Creates entrypoint drift and duplicate recovery/lifecycle policy; use `ApplicationRuntime`. |
| Put scheduler threads in `WorkflowService` | Reject | Mixes workflow semantics with technical process lifecycle and hides failures. |
| Collapse async run failures to strings | Reject | Loses machine code, retryability and failure stage after the exception is gone. |
| Put HTTP + mutation policy back in `createApiClient.ts` | Reject | Recreates a transport/controller monolith; endpoint mapping must stay declarative. |
| Recombine campaign families into one runner | Reject | Python/group/review effects change independently; keep the dispatcher thin. |
| Hand-edit release version mirrors | Reject | Creates silent Python/frontend/OpenAPI identity drift; use VERSION + `make release-stamp`. |
| Recombine recipe command/parsing/reporting in `recipes.py` | Reject | Recreates the highest-branching integration monolith. |
| Recombine automatic migration planning/execution/Git/reporting | Reject | Hides transaction boundaries and makes failure semantics generic again. |
| Add Python `common.py` / `utils.py` / `helpers.py` owners | Reject | Aggregate helper files become policy/effect junk drawers; name the actual responsibility. |
| Restore a ReasonCode translation switch | Reject | Duplicates generated vocabulary; enforce the naming convention statically instead. |
| Add compatibility wrappers, schema migrations, old-path aliases, or aggregate test helpers | Reject pre-live | The current code/schema is the contract. Delete obsolete surfaces and recreate stale local state instead of preserving history. |
| Re-read a FleetRun while advancing one workflow step | Reject | Creates a TOCTOU window where the same step can be submitted twice as the run becomes terminal. |
| Cancel queued admitted FleetRun futures during shutdown | Reject | Can orphan a durable run/lease before its worker reaches cancellation/terminalization; quiesce then drain. |
| Run mutating direct CLI operations without a pre-effect attempt claim | Reject | Recreates the crash-blind write path removed from FleetRun execution; use the direct attempt ledger and quarantine. |
| Default new capability safety to read-only | Reject | A missing declaration could bypass recovery quarantine for an effectful command; safety is explicit. |
| Fail-open startup, per-feature safety bypasses, or automatic corruption repair | Reject | Unsafe durable state must stay read/recovery-only; one runtime proof gates effects and the auditor never mutates evidence. |
| Do not claim exactly-once external effects | Reject | SQLite cannot transact Git/uv/filesystem effects; preserve at-most-once automatic replay and explicit uncertainty. |
| Do not automatically rollback uncertain repository state | Reject | Reconcile evidence first; repair must be capability-specific and explicit. |
| Do not add a generic repair engine | Reject | The auditor is read-only and repair plans propose only known-safe next actions; no force-fix-everything path. |
| Reconcile before manual acknowledgement | Reject acknowledgement-first recovery | Evidence classification must run first; acknowledgement is only for partial/indeterminate outcomes. |
If requirements materially change (distributed workers, very large journals, etc.), document the evidence and update `ARCHITECTURE_DECISIONS.md` before changing one of these decisions.

## Architecture changes require documentation changes
When an ownership/safety rule changes, update **all three** in the same change:

1. executable architecture guard;
2. `AGENTS.md` / relevant development guide;
3. `README.md` if the system-level model changed.

A code-only architectural change is incomplete.
## Generated files
Never hand-edit:

- `ux/openapi.json`
- `ux/src/domain/api/generated/schema.d.ts`
- `ux/src/domain/api/generated/enums.ts`
- `ux/src/domain/api/generated/contracts.json`
Run `make generate` and `make check-generated`.

## Default UX
Standard mode keeps the guided path obvious: select repos -> Check -> fix -> Preview -> Update -> inspect -> Prepare review. Advanced tools/diagnostics stay secondary. Preserve natural document scrolling, semantic design tokens and non-blocking recovery.

## Debugging / self-inspection
```bash
uv run uv-fleet dev architecture
uv run uv-fleet dev architecture list
uv run uv-fleet dev architecture explain EXEC-001
uv run uv-fleet dev capability show dependency-update
uv run uv-fleet dev projection-profile --samples 10
uv run uv-fleet dev explain-run <run-id>
```

See `docs/development/CODE_TOUR.md` and `docs/development/DEBUGGING.md`.
