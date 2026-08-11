# UV Fleet

UV Fleet is a local-first control plane for maintaining many Python repositories with `uv`.

The product intentionally combines a simple guided UX with unusually strict execution and state semantics. The goal is not architectural novelty: it is to make destructive multi-repository maintenance predictable, recoverable, and hard to corrupt as the product grows.

## Start the app

Requirements: Python 3.12+, `uv` 0.12.3+, Git, Node 22.13+ and npm.

```bash
make setup
make dev
```

Frontend npm peer validation remains strict. `eslint-plugin-jsx-a11y` 6.10.2 declares support through ESLint v9, so the root `eslint` + `@eslint/js` toolchain is pinned to the matching v9.39.5 release. `ux/package.json` also keeps the narrow `eslint-plugin-jsx-a11y -> eslint: "$eslint"` override requested for local resolution. `make setup` and `make locks` remain normal npm commands; do not add `--legacy-peer-deps`. See `docs/DEVELOPMENT.md`.

Open `http://127.0.0.1:5173`. See [docs/QUICKSTART.md](docs/QUICKSTART.md) for first-run usage.

## Normal workflow

1. Add the folder containing your repositories.
2. Select repositories.
3. Run **Check fleet**.
4. Resolve anything marked **Needs attention** and recheck.
5. Run **Preview updates**.
6. Run **Update repositories** for the safe set.
7. Inspect the current run/results.
8. Use **Prepare review** when a verified update is ready. UV Fleet creates a local branch/commit and never pushes it.

## Architecture in one page

UV Fleet has one execution architecture, one process composition root and one durable truth model. There is no compatibility engine, parallel result store, frontend shadow state, or separately wired CLI/API graph.

```text
PROCESS COMPOSITION
ApplicationRuntime
  -> SQLite / LocalState
  -> execution + supervisor
  -> services
  -> managed WorkflowScheduler
API dependencies and stateful CLI commands resolve this same graph

WRITE PATH
React
  -> FastAPI
  -> FleetAdmissionPlanner         one safety + durable Fleet-state observation
  -> FleetRunManager              one CAS admission/query/cancel/submission
  -> FleetService                 capture one pinned state cut
  -> FleetTargetSelector / FleetCapabilityAdmission
  -> RunExecutionSupervisor       owned process-local task lifetime
  -> FleetRunExecution / FleetTargetExecution
  -> CapabilityExecutor           resolve + execute typed adapter
  -> ExecutionCommitBoundary      re-prove lease ownership
  -> Journal                      append canonical fact

READ PATH
SQLite transaction
  -> LocalStateReadView
  -> JournalReadView              integrity-verified immutable read cut
       -> private in-memory indexes / one fold per run
       -> revision-aware disposable process cache
  -> core/projections/*
  -> FleetSnapshot / product read models
  -> FastAPI
  -> ApiClientProvider
  -> focused feature hooks
```

Execution admission/cancellation goes through `ExecutionCoordinator`. The SQLite lease store is a synchronous persistence adapter; `ExecutionLeaseHeartbeat` is the explicit owner of heartbeat worker lifetime. `RunExecutionSupervisor` owns process-local run tasks but never replaces SQLite lease authority or Journal authority. Periodic workflow execution is similarly explicit: `WorkflowScheduler` owns its managed non-daemon worker, while `WorkflowService` owns only workflow semantics. Scheduler failures remain observable instead of being silently discarded.

Asynchronous fleet-run failures are durable structured facts (`FleetRunFailure`): machine code, semantic error kind, retryability, failure stage and message survive after the originating exception/process is gone.

## Two-stage repository effect boundary

Every repository operation separates **durable intent** from the point external effects may actually begin:

```text
CLAIMED(operation_id + repository baseline)
  -> verify cancellation + repository fingerprint still matches
  -> EFFECT_STARTED
  -> uv / Git / filesystem effects
  -> ownership re-check
  -> canonical Journal result
```

This distinction is intentional. A process that dies after `CLAIMED` but before `EFFECT_STARTED` has not crossed the external-effect boundary and is safe to retry. A process that dies after `EFFECT_STARTED` without a canonical report is outcome-unknown and must use evidence-based reconciliation. If the repository changes between baseline capture and the effect fence, UV Fleet fails with `REPOSITORY_STATE_CHANGED` and does not invoke the adapter. Do not collapse these states back into a generic `STARTED` flag/event. See RUN-005 and AD-058 through AD-064.

## Pre-live clean-repository policy

UV Fleet is not released yet, so the repository intentionally preserves **current invariants, not historical internal compatibility**. Breaking internal/API/schema changes are preferred when they simplify ownership or correctness. There are no compatibility wrappers, deprecated routes, operation-report schema-version shims, or SQLite migration chain. The durable database is one current genesis schema (`DATABASE_SCHEMA_VERSION = 1`); if a developer has an older local database, delete/recreate it rather than adding migration code.

This policy does **not** permit weakening Journal hashing, SQLite lease authority, atomic run claims, recovery quarantine, or frontend concurrency. Those are current safety properties, not compatibility baggage.

## Why some apparently simpler designs are intentionally rejected

These are architecture decisions, not temporary implementation details:

- **Do not add pre-live compatibility wrappers or schema migrations.** Delete obsolete internal surfaces, update callers/tests in the same change, and recreate stale local databases. Historical internal APIs are not supported.
- **Do not remove the Journal hash chain.** The Journal is the authoritative operation/run log. Hash verification makes corruption or accidental mutation fail closed. The read cache is disposable and may never bypass integrity verification after the database/WAL changes.
- **Do not replace the SQLite execution lease with an in-memory lock.** GUI and CLI may overlap across processes. Process-memory locking would silently weaken that guarantee.
- **Do not put `CapabilityDefinition` and runtime adapters in the same module.** Definitions are domain policy; adapters perform effects. Capability DX is solved with `uv-fleet dev capability show/scaffold`, not by reversing dependency direction.
- **Do not commit adapter results directly to the Journal.** An adapter may finish after its lease expired. `ExecutionCommitBoundary` must re-prove ownership immediately before the commit.
- **Do not merge ReadController and MutationController.** Reads answer whether a response is still authoritative; writes answer whether an action may start. They share only narrow generation/causality primitives.
- **Do not turn direct operations into FleetRuns merely for code reuse.** Direct and Fleet have different orchestration lifecycles. They share the EffectAttempt transition policy and commit/recovery guarantees, not one universal outer Run model.
- **Do not introduce a generic Saga framework.** FleetRun and workflow recovery are already explicit durable domain state machines; generic saga registration adds indirection without making external Git/uv/filesystem effects transactional.
- **Do not introduce a generic `StateProjection<T>` framework.** Named projection builders are the semantic owners and communicate domain meaning; generic projection hooks obscure which rule builds readiness/attention/provenance.
- **Do not replace `ApplicationRuntime` with a DI registry/service locator.** Named composition functions may shorten the root while keeping every dependency statically visible. Hidden lookup is not simplification.
- **Do not remove `ExecutionCommitBoundary` after atomic admission.** Atomic admission closes the pre-work race; the commit boundary closes the later stale-worker race after an adapter returns.
- **Do not treat `direct_operation_attempts` as completed-result truth.** It is coordination/recovery evidence before canonical completion; the Journal remains the `OperationReport` SSOT.
- **Do not add another safety manager or persist a safety snapshot.** One ephemeral Runtime Safety Cut feeds one audit/proof/repair assessment; durable admission authority is still the `durable_revision` CAS.
- **Do not restore the Fleet proof/selection convergence retry loop.** `FleetAdmissionPlanner` reads safety evidence and durable Fleet state from one SQLite transaction; `FleetRunManager` performs one CAS admission attempt. A stale plan fails before admission rather than being hidden by an internal retry loop.
- **Do not move execution/lease knowledge back into `LocalState`.** `DurableScopeMutationGuard` owns the combined “no active lease + no active FleetRun” rule for scope mutation.
- **Do not inline update-result precedence back into `update.py`.** The effectful operation gathers `UpdateEvidence`; `update_outcome.py` is the pure authority for reason/verdict/return-code precedence.
- **Do not restore a broad `api/routes/fleet.py`.** Keep the public URL hierarchy while implementation ownership stays split by Fleet resource.
- **Do not force an unsupported ESLint major with `--legacy-peer-deps` or by assuming `overrides` rewrites peer metadata.** Keep the root ESLint version inside installed plugins’ declared peer ranges; the scoped jsx-a11y override binds resolution to that compatible root version without relaxing the rest of the graph.
- **Do not add “untracked” API mutations.** One mutation model prevents simple-looking writes from becoming a second race-prone lifecycle.
- **Do not persist FleetSnapshot/projection/checkpoint state as authority without measured need.** Journal/state facts remain SSOT. `JournalReadView` caching is revision-aware, process-local and disposable.
- **Do not relax frontend barrels/import boundaries to reduce typing.** Discoverability is solved with feature roots, tooling and architecture explanations; weakening boundaries recreates cycle/public-surface drift.
- **Do not hand-wire a second API/CLI dependency graph.** `ApplicationRuntime` owns construction, startup recovery and background/shutdown lifecycle. Multiple roots drift even if their constructors initially look identical.
- **Do not move scheduler threading back into `WorkflowService`.** Services own semantic workflow transitions; runtime owns technical worker lifetime and failure observation.
- **Do not reduce durable run failures to strings.** Background failures must preserve code/kind/retryability/stage for post-mortem diagnosis.
- **Do not turn `createApiClient.ts` back into the HTTP/mutation controller.** It owns endpoint mapping only; HTTP transport and mutation lifecycle have focused owners.
- **Do not recombine campaign families into one large implementation.** The dispatcher is intentionally thin; Python, dependency-group and review effects have independent owners.
- **Do not claim exactly-once external effects.** SQLite cannot atomically commit subprocess, Git, package-manager and filesystem effects. Preserve at-most-once automatic replay and explicit uncertainty instead.
- **Do not automatically rollback uncertain repository state.** Reconcile baseline/current evidence first; repair must be capability-specific, evidence-based and explicitly selected.
- **Do not add a generic repair engine.** `SystemInvariantAuditor` is read-only and `RepairPlan` only describes known next actions; there is deliberately no force-fix-everything mutation path.
- **Reconcile before manual acknowledgement.** Evidence classification is the first recovery action when available. Only partial or indeterminate outcomes can be acknowledged after inspection.
- **Do not collapse repository `CLAIMED` and `EFFECT_STARTED` into one generic start state.** A durable claim proves intent only. The repository/cancellation fence must pass before UV Fleet records that external effects may begin; only effect-started attempts can become outcome-unknown.

See [docs/development/ARCHITECTURE_DECISIONS.md](docs/development/ARCHITECTURE_DECISIONS.md) for the detailed rationale and replacement patterns.

## Capability golden path

Capability semantics remain distributed by responsibility, but contributors should not have to reconstruct that path manually.

```bash
uv run uv-fleet dev capability show dependency-update

uv run uv-fleet dev capability scaffold \
  --id hello-world \
  --action status \
  --runner ENGINE \
  --label "Hello world" \
  --description "Demonstrate the capability golden path."
```

The scaffold command emits the exact definition owner, runner owner, adapter family, target-selection owner, test skeleton and architecture checklist. It intentionally does **not** merge domain policy and side-effect code.

A normal capability should not require capability-specific branches in `FleetService`, `FleetRunManager`, or frontend concurrency code.

## Architecture rules are executable and explainable

```bash
uv run uv-fleet dev architecture
uv run uv-fleet dev architecture list
uv run uv-fleet dev architecture explain EXEC-001
make architecture
```

Architecture failures include a stable rule ID, reason and remediation. The rules are intended to teach the architecture while preventing drift, not merely reject code.

Examples:

- `EXEC-001` — guarded execution commit;
- `JRN-001` — append-only tamper-evident Journal;
- `CAP-001` — capability definition/adaptor ownership;
- `SSOT-001` — facts are authoritative, read models are derived;
- `FE-001`–`FE-010` — frontend ownership, utilities, tooling, mutation/read lifecycle, diagnostics, UX, reliability, and transport ownership;
- `PRELIVE-001` — no compatibility/schema-migration baggage;
- `CLI-001` — thin stateful CLI dispatch with focused command owners.

## Projection performance

The current optimization is deliberately conservative:

1. verify the Journal hash chain;
2. build one immutable indexed `JournalReadView`;
3. fold each run once;
4. reuse the verified view while journal head + database/WAL signature remain unchanged;
5. discard the cache on any Journal append or detected file change.

Measure before adding persistent checkpoints:

```bash
uv run uv-fleet dev projection-profile --samples 10
```

A persistent projection store is justified only by measured replay cost and must remain rebuildable from Journal facts.

## Error semantics

Expected failures use `FleetDomainError` with three stable properties:

- `code` — machine-readable identity;
- `kind` — transport-independent `INVALID_REQUEST`, `NOT_FOUND`, `CONFLICT`, or `INTERNAL`;
- `retryable` — recovery semantics.

The HTTP layer maps `ErrorKind` to status codes. Adding a domain error must not require extending an API `isinstance()` tree.

## Frontend reliability model

Transport ownership is intentionally split: `app/api/httpTransport.ts` owns raw loopback HTTP, read retry/timeout and request-correlation parsing; `app/api/mutationTransport.ts` owns canonical mutation result/diagnostic behavior; `createApiClient.ts` is only the typed endpoint map.

Frontend writes use scoped synchronous mutation admission and return `WriteCommandResult`. Reads use separate identity/generation authority and `ReadResource`. Accepted writes advance a causal revision; dependent reads must be accepted at or after that revision. Late writes/reads may not overwrite newer user intent.

Handled failures are recorded once in the bounded session diagnostic store, which owns redaction, deduplication, request correlation, scope and causal revision. App-wide and feature-local error boundaries provide tiered recovery.

## Repository layout

```text
src/uv_fleet/
  api/                 FastAPI transport/contracts
  core/                domain models, vocabulary, capability policy, projections
  engine/              typed Python Git/uv operation engine
  integrations/        focused recipe/campaign/migration effects; thin family dispatchers
  runtime/             SQLite state, Journal, execution coordination + managed schedulers
  application.py       single process composition root
  cli_runtime*.py      focused stateful CLI command owners behind a thin dispatcher
  services/            application orchestration and product read services
ux/src/
  app/                 shell/providers/recovery/diagnostics
  features/            feature-owned UI + focused hooks
  domain/              framework-agnostic contracts/transforms/concurrency
  components/common/   business-free UI primitives
  testing/             service-free in-memory app fixture
scripts/architecture/  executable architecture checks
docs/development/      contributor golden paths and rationale
```

## Quality gates

Coverage floors live in `quality-floors.json` and are a one-way ratchet. Translation parity, generated OpenAPI contracts, CSS budget, architecture ownership, strict TypeScript and test gates are build requirements.

```bash
make architecture
make check-generated
make quality-check
make check
```

Generated API files must never be hand-edited:

- `ux/openapi.json`
- `ux/src/domain/api/generated/schema.d.ts`
- `ux/src/domain/api/generated/enums.ts`
- `ux/src/domain/api/generated/contracts.json`

## Contributor entrypoints

Read [AGENTS.md](AGENTS.md) first. Then use:

- [docs/development/CODE_TOUR.md](docs/development/CODE_TOUR.md)
- [docs/development/ARCHITECTURE_DECISIONS.md](docs/development/ARCHITECTURE_DECISIONS.md)
- [docs/development/ADDING_A_CAPABILITY.md](docs/development/ADDING_A_CAPABILITY.md)
- [docs/development/WRITE_PATH.md](docs/development/WRITE_PATH.md)
- [docs/development/READ_PATH.md](docs/development/READ_PATH.md)

## Contributor flow and focused runtime ownership

The normal change path is intentionally explicit without requiring contributors to trace technical plumbing:

```text
CLI process -> focused command owner -> ApplicationRuntime
Workflow definition -> WorkflowExecutionEngine -> FleetRunManager -> capability path
Journal domain operation -> JournalFactStore -> verified append-only SQLite facts
Capability selector -> focused family eligibility owner -> captured immutable targets
React FleetRunProvider -> watchFleetRun infrastructure -> ReadController/ApiClient
Architecture rule metadata -> discovered *_contract.py check -> build failure/remediation
```

`JournalFactStore` and workflow stores are internal persistence owners, not alternative sources of truth. The Journal remains authoritative for operation/run facts, SQLite remains the cross-process durable coordinator, and Fleet snapshots remain disposable projections.

When changing these boundaries, update the executable guard, `AGENTS.md`, and `docs/development/ARCHITECTURE_DECISIONS.md` in the same change. Do not reintroduce all-in-one CLI files, workflow error strings, branch-heavy target selection, provider-owned polling, or a manually maintained architecture-check list.

## Focused integration and release ownership

Phases 84–90 remove several remaining change-cost traps without weakening the runtime model:

```text
VERSION
  -> release-stamp -> Python package metadata + frontend package metadata
  -> generated OpenAPI/contracts

recipe capability
  -> recipe_command -> uv process
  -> recipe_advisories -> typed findings
  -> recipe_reporting -> immutable OperationReport

automatic migration
  -> migration_plan -> migration_execution -> migration_git -> migration_reporting

engine operation
  -> command_execution / readiness / validation
  (no aggregate common.py)

ReasonCode
  -> explanations.<CODE>.<field> convention
  -> static all-locale parity audit

architecture rule
  -> focused *_contract.py owner
  -> discovered registry runner

workflow step
  -> one FleetRunDetail observation
  -> terminal/non-terminal decision
  -> advance or start exactly once
```

Release bumps start by changing `VERSION`, then running `make release-stamp` and `make generate`. The architecture gate checks Python metadata, `ux/package.json`, and OpenAPI against the same release identity.

The integration split is intentionally about ownership, not micro-files: command preparation, advisory parsing, pure migration policy, effectful execution, Git publication, and durable report construction have different failure modes and therefore different owners. Do not recombine them simply to reduce navigation.

### Workflow advancement consistency

Workflow progression intentionally makes each step decision from one immutable `FleetRunDetail`. Do not re-read the same run to “confirm” terminal state: the run is asynchronous, so two reads can straddle completion and resubmit the current step. A later scheduler tick is the retry boundary when the observed run is still active.


## Crash-safe run consistency

FleetRun admission is atomic, but external `uv`/Git effects cannot be transactionally committed with SQLite. UV Fleet therefore enforces the strongest safe local guarantee instead of claiming false exactly-once execution:

```text
RUN_ADMITTED
  -> REPOSITORY_CLAIMED(repository_id, deterministic operation_id, baseline)
  -> repository/cancellation fence
  -> REPOSITORY_EFFECT_STARTED(repository_id, same operation_id)
  -> external capability effects
  -> lease ownership re-check
  -> OperationReport(operation_id) + REPOSITORY_COMPLETED in one Journal fact
```

The completion report must use the operation ID claimed before effects began. An identical duplicate report is idempotent; attempting to bind that ID to different report content fails closed.

After restart, `FleetRunRecovery` classifies the durable cut instead of blindly replaying work: claim-only repository work is retryable because the effect boundary was never crossed; an unfinished effect-started attempt is `REPOSITORY_EFFECT_OUTCOME_UNKNOWN` and is never auto-replayed; a partially committed run is non-retryable as a whole; and a run whose every repository result was committed is recovered directly to `COMPLETED`. Use `uv run uv-fleet dev explain-run <run-id>` to see repository/operation identities that require manual inspection.

This is intentionally **at-most-once automatic side-effect execution**, not a claim of exactly-once external effects. Exactly-once would require the package manager/Git/filesystem effects to participate in the same transaction as SQLite, which they do not.

## Evidence-based recovery and reconciliation

Every effectful attempt captures a compact pre-effect `RepositoryStateFingerprint` (HEAD, branch/worktree state, `pyproject.toml` and `uv.lock` digests). The fingerprint is immutable provenance evidence attached to the attempt, never a second Fleet state SSOT. If the canonical Journal report is missing, `RepositoryReconciler` compares baseline and current evidence and classifies the outcome as `CONFIRMED_APPLIED`, `CONFIRMED_NOT_APPLIED`, `PARTIALLY_APPLIED`, or `INDETERMINATE`. Direct recovery transitions are persisted with a per-attempt `record_version` compare-and-set so concurrent recovery callers cannot overwrite each other.

`CONFIRMED_NOT_APPLIED` is retry-safe and automatically removes quarantine. `CONFIRMED_APPLIED` closes from canonical Journal evidence. `PARTIALLY_APPLIED` and `INDETERMINATE` remain quarantined until repository inspection and explicit acknowledgement. `OUTCOME_UNKNOWN` itself cannot be acknowledged: reconciliation must happen first. `SystemInvariantAuditor` is read-only and checks Journal/lease/run/workflow/direct-attempt relationships; `RepairPlan` only proposes explicit reconciliation/inspection actions and never executes a generic repair. Deterministic `FaultPoint` injection is available through explicit test/dev composition so process-death boundaries can be proven without changing production behavior.

The Recovery page and `/api/recovery` expose unresolved attempts, reconciliation evidence, invariant findings and repair-plan guidance. CLI equivalents are `uv run uv-fleet dev reconcile-attempt <operation-id>` and `uv run uv-fleet dev invariants check|repair-plan`.

## Graceful shutdown and direct-operation recovery

Normal shutdown is not treated as a miniature crash. `ApplicationRuntime` stops the workflow scheduler first, quiesces new FleetRun submission, durably requests cancellation when the caller is not explicitly draining work to completion, waits for admitted workers to observe that state and release the SQLite lease, and only then closes. `RunExecutionSupervisor` is one-way (`ACCEPTING -> QUIESCING -> CLOSED`) and never cancels an admitted queued future or silently reopens after closure. `ApplicationRuntime` also rejects background restart once quiescing has begun.

Direct capability execution and Fleet repository execution now share one **EffectAttempt lifecycle**: claim is durable intent, the repository/cancellation fence must pass before effect-start, and only effect-started work can become outcome-unknown. The outer orchestration remains intentionally different: direct work is synchronous single-repository execution while FleetRun owns multi-target lifecycle. `CapabilityExecutor` cannot be constructed with a bypass around the direct durable attempt ledger. Before direct execution, `DirectOperationAttemptStore` records the operation ID, repository, action, target, and explicit `CommandSafety`. The canonical `OperationReport` still belongs only to the Journal. On restart:

```text
CLAIMED direct attempt
  -> restart before effect start -> CONFIRMED_NOT_APPLIED

EFFECT_STARTED direct attempt
  -> matching Journal OperationReport exists -> COMPLETED (self-healed)
  -> no report -> evidence reconciliation
       -> CONFIRMED_NOT_APPLIED -> retry-safe
       -> PARTIALLY_APPLIED / INDETERMINATE -> quarantine remains
```

Use `uv run uv-fleet dev direct-attempts` to list unresolved attempts, `uv run uv-fleet dev reconcile-attempt <operation-id>` to classify available evidence, and `uv run uv-fleet dev acknowledge-attempt <operation-id> --note "..."` only after a partial/indeterminate result has been inspected. Acknowledgement never invents an operation report or rewrites history.

Every `CapabilityDefinition` must choose `READ_ONLY`, `ENVIRONMENT_MUTATION`, or `WORKTREE_MUTATION` explicitly. This classification is a safety input, not presentation metadata.


## Prove before mutate: runtime safety mode

Phases 133–139 add one more fail-closed boundary above the atomic/crash-safe execution model: UV Fleet must prove that its durable state is internally consistent before it admits any new external effect.

Startup therefore runs canonical Fleet/direct restart reconciliation first, then `SystemInvariantAuditor` reads one transactional **Runtime Safety Cut** containing the integrity-verified Journal, active lease, direct attempts, active workflows, and one `durable_revision`. `RuntimeSafetyService` derives the invariant audit, repair plan, and `RuntimeSafetyProof` from that single observation. The proof is a **revision-bound safety proof** carrying the exact durable revision and Journal revision it verified. If another CLI/browser process changes durable state after the cut closes, the old proof is a **stale proof** and must be refreshed before any new effect is admitted.

Direct capability execution, FleetRun admission and manual workflow starts all go through `RuntimeSafetyService` before durable admission. Direct and workflow admission compare-and-set the proved `durable_revision` inside SQLite. Fleet safety evidence and durable Fleet state are captured by `FleetAdmissionPlanner` from the same SQLite transaction; target selection consumes that captured state, and Fleet admission atomically commits **lease + RUN_ADMITTED** in one CAS transaction. The transactional Runtime Safety Cut therefore removes torn multi-read auditing, but it deliberately does **not** replace admission CAS, the repository effect fence, or `ExecutionCommitBoundary`; those close later races.

```text
startup
  -> durable restart reconciliation
  -> invariant audit
  -> RuntimeSafetyProof
       -> PROVEN_SAFE -> effect admission enabled
       -> DEGRADED    -> reads + Recovery remain available, effects blocked

manual/automatic effect admission
  -> RuntimeSafetyGate
  -> execution lease / durable claim
  -> repository fence
  -> effect-start
  -> adapter
  -> guarded commit
```

Health and Recovery reads refresh the proof from current durable facts, so evidence repair can re-enable manual effect admission without rebuilding the service graph. If startup was degraded, periodic workflow scheduling remains stopped until the application is restarted; UV Fleet does not silently resume background mutations merely because a later read found the invariants healthy.

Managed background workers also preserve typed failure semantics. `WorkflowSchedulerSnapshot.last_failure` carries code, `ErrorKind`, retryability, stage, message and observation time rather than a lossy exception string.

### Still rejected

- **Fail-open startup:** never start mutations and merely log a failed invariant audit. Reads/recovery may remain available, but external effects fail closed.
- **Automatic corruption repair:** Journal/hash/invariant corruption is evidence to inspect. Do not rewrite facts, force-release apparently live leases, or auto-heal unknown external effects during startup.
- **Per-feature safety bypasses:** do not add `ignore_safety`, “simple mutation”, route-only checks, or independent feature health booleans. One runtime proof gates every external-effect admission path.
- **Treating a stale proof as permanent truth:** Health/Recovery and admission re-prove the current state. A proof is valid only for its recorded durable revision; stale admission fails before any claim and any later retry must create a fresh observation/proof. The proof is process-local admission evidence, not another durable SSOT.
- **Silently resuming the scheduler after degraded startup:** require an explicit application restart after recovery before periodic background mutation resumes.
