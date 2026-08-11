# Architecture decisions that protect UV Fleet from drift

This file records decisions that can look like unnecessary complexity when viewed in isolation. They exist because UV Fleet performs concurrent, potentially destructive maintenance across repositories and must remain understandable under failure.

When proposing a reversal, bring new requirements or measurements. Do not remove a guarantee only because the replacement is locally shorter.

## AD-001 — Journal facts are append-only and hash-linked

**Decision:** Keep canonical SHA-256 fact chaining and verify the chain before constructing a new read cut.

**Why:** Operation/run facts are the durable SSOT. Accidental mutation, corrupt serialization or manual database edits must fail closed rather than quietly create a plausible projection.

**Not chosen:** Plain mutable SQLite rows without integrity linkage.

**Performance rule:** A verified `JournalReadView` may be reused while its journal head and database/WAL signature remain unchanged. Cache state is disposable and never authority.

## AD-002 — Execution leases remain SQLite-backed

**Decision:** Keep SQLite as cross-process execution authority.

**Why:** The local FastAPI process and CLI can overlap. An in-memory lock only coordinates one process and would permit conflicting execution.

**Not chosen:** process-only mutex, file-only lock, external Redis/task queue.

**Lifecycle rule:** `SQLiteExecutionLeaseStore` is synchronous storage. `ExecutionLeaseHeartbeat` owns the managed heartbeat worker and `ExecutionCoordinator` owns its lifetime.

## AD-003 — Adapter completion does not authorize a commit

**Decision:** Every production adapter result is committed through `ExecutionCommitBoundary`.

**Why:** A long-running adapter can finish after lease ownership is lost. The lease must be revalidated after the adapter returns and immediately before the Journal commit.

**Not chosen:** requiring each executor/capability to remember `session.assert_owner()`; embedding lease knowledge inside raw `Journal.commit_operation()`.

The Journal owns facts. The execution boundary owns authority to write those facts.

## AD-004 — Capability policy and effects stay separated

**Decision:** `CapabilityDefinition` remains in core; effectful adapters/runners remain in engine/integrations/services.

**Why:** Colocation would reduce navigation at the cost of mixing domain policy with side effects and reversing dependency direction.

**DX replacement:** use `uv-fleet dev capability show <id>` and `uv-fleet dev capability scaffold ...`.

## AD-005 — JournalReadView is the only public Journal read abstraction

**Decision:** Facts are decoded into one immutable `JournalReadView`, which internally owns private indexes and folded run state.

**Why:** The previous public `JournalProjectionContext` made contributors reason about an extra layer without adding a distinct ownership boundary.

**Not chosen:** storing current-state tables/snapshots as a second truth source.

## AD-006 — Projection performance is revision-aware, not authority-cached

**Decision:** Reuse a previously integrity-verified process-local `JournalReadView` only while journal head and database/WAL signature remain unchanged.

**Why:** Repeated unchanged reads should be cheap, but persistent projection state introduces schema migration, invalidation and replay parity complexity.

**Escalation rule:** use `uv-fleet dev projection-profile` and representative large-journal benchmarks before introducing persistent checkpoints. Any checkpoint must be deletable and rebuild to the same projection from Journal facts.

## AD-007 — Read and mutation concurrency remain separate

**Decision:** Keep `ReadController` and `MutationController` separate. Share only `ConcurrencyGeneration` / `CausalityClock` primitives.

**Why:** Mutation admission answers whether a write may start. Read authority answers whether a response may still update current UI intent. One controller would conflate different state machines.

**Not chosen:** untracked/simple API writes. All API writes use the same canonical mutation result lifecycle.

## AD-008 — Frontend import governance stays strict

**Decision:** No source barrels, deep relative imports, aggregate utility junk drawers or cross-feature private imports.

**Why:** These rules prevent public-surface creep, cycles and hidden ownership in a frontend that is intentionally layered.

**DX replacement:** explicit feature roots, `@/` alias, architecture explanations and focused owner modules.

## AD-009 — Domain errors own meaning; transports own translation

**Decision:** `FleetDomainError` subclasses expose `code`, `ErrorKind` and `retryable`. HTTP maps `ErrorKind` to status codes.

**Why:** Adding a domain failure should not require a growing route/API `isinstance()` map or exception-string parsing.

**Not chosen:** generic `ValueError`/`RuntimeError` as expected service outcomes.

## AD-010 — Architecture rules teach as well as reject

**Decision:** Every architecture check is represented by a stable rule ID with a title, owner, explanation and remediation.

**Why:** Strict contracts without discoverability create contributor paralysis. The solution is explainable tooling, not weaker rules.

Use:

```bash
uv run uv-fleet dev architecture list
uv run uv-fleet dev architecture explain EXEC-001
```

## Changing a decision

A decision change must include:

1. concrete new requirement or measurement;
2. updated tests proving the new invariant;
3. updated executable architecture guard;
4. updated `AGENTS.md` and affected development guide;
5. updated `README.md` when the system model changes.

## AD-011 — One process composition root

**Decision:** `ApplicationRuntime` constructs the durable state, execution infrastructure and application services once per process. FastAPI dependencies resolve fields from that runtime; stateful CLI commands build and close the same composition model.

**Why:** Parallel API/CLI factory graphs duplicate recovery, adapter wiring and lifecycle policy. They can silently diverge while each remains locally reasonable.

**Not chosen:** per-entrypoint service factories or container/framework-specific hidden injection.

## AD-012 — Background worker lifetime is runtime-owned

**Decision:** `WorkflowScheduler` owns the periodic worker and exposes observable scheduler state. `WorkflowService` owns only workflow semantics.

**Why:** A service-owned daemon thread hides process lifecycle and previously swallowed failures. Technical worker lifetime must be explicitly started/stopped by `ApplicationRuntime`/FastAPI lifespan.

**Not chosen:** daemon scheduler threads, `except Exception: continue` loops, or an external queue without a distributed-worker requirement.

## AD-013 — Asynchronous failures remain structured facts

**Decision:** Fleet-run terminal failures persist as `FleetRunFailure` with code, `ErrorKind`, retryability, stage and human message.

**Why:** Background work outlives request exceptions. A plain string loses root semantic identity and recovery information exactly when post-mortem diagnostics need it most.

**Not chosen:** `error: str | None` as the durable fleet-run failure contract.

## AD-014 — Frontend endpoint mapping is not transport policy

**Decision:** `createApiClient.ts` maps typed endpoints only. `httpTransport.ts` owns raw HTTP/read retry/timeout/request correlation; `mutationTransport.ts` owns write admission/result/diagnostics.

**Why:** Combining these responsibilities makes one API client file a policy monolith and obscures which layer owns retry, race and error behavior.

**Not chosen:** feature-local `fetch`, transport retry logic inside endpoint definitions, or a single all-purpose API controller.

## AD-015 — Campaign dispatcher stays thin

**Decision:** `CampaignRunner` routes typed intent only. Python, dependency-group, review-preparation, validation and reporting effects live in focused integration owners.

**Why:** These campaign families evolve for different reasons. Recombining them saves navigation at the cost of branching complexity and large-effect ownership.

**Not chosen:** one campaign implementation containing every target/action branch.


## AD-016 — CLI commands have focused owners

**Decision:** `cli.py` owns process entry only; parser construction, state-free developer commands, and stateful runtime commands live in separate focused modules.

**Why:** contributor tooling and normal runtime commands have different lifecycle requirements. State-free inspection must never open SQLite/execution infrastructure.

## AD-017 — Workflow definitions and executions are separate durable concerns

**Decision:** `WorkflowDefinitionStore` owns saved definitions; `WorkflowExecutionStore` owns execution facts; `WorkflowExecutionEngine` owns lifecycle semantics. Workflow failures persist as structured `WorkflowFailure` facts.

**Why:** CRUD, scheduling, execution state, and failure semantics change for different reasons. Plain error strings lose code, retryability, and failure stage.

## AD-018 — Journal fact plumbing stays private behind Journal

**Decision:** `JournalFactStore` owns SQLite rows, hash verification, encoding, and verified read-cache lifecycle. `Journal` remains the one domain-facing journal facade.

**Why:** hash/cache/row mechanics are important but should not dominate normal run/operation semantics. This is an internal decomposition, not a second Journal abstraction.

## AD-019 — Target selection is capability-family owned

**Decision:** `FleetTargetSelector` is only the selector registry/restriction boundary. Dependency, Python, migration/review eligibility live in focused owners.

**Why:** target families inspect different repository facts and evolve independently; recombining them recreates branch-heavy fleet policy.

## AD-020 — FleetRunProvider does not own polling transport

**Decision:** React provider owns run state/actions/context only. Timer, event polling, read cancellation, backoff, and read diagnostics live in `app/fleetRun/watchFleetRun.ts`.

**Why:** provider lifecycle and polling transport are separate reasons to change. This keeps the app-level provider compositional without introducing an aggregator hook.

## AD-021 — Architecture checks are discoverable from the rule catalog

**Decision:** executable `*_contract.py` checks are discovered and resolved against `ARCHITECTURE_RULES`; `check_architecture.py` is only the runner.

**Why:** a manually duplicated runner list can silently omit a new rule or keep a removed contract alive. Missing rule/check pairs now fail before architecture validation runs.

## AD-022 — VERSION is the release identity SSOT

**Decision:** Change `VERSION` first, then use `make release-stamp` to synchronize Python and frontend package metadata before regenerating OpenAPI/contracts. `REL-001` validates every mirror.

**Why:** Phase 83 exposed real drift: backend/OpenAPI were 83.0.0 while `ux/package.json` remained 77.0.0. Manual multi-file version bumps are not a reliable process.

**Not chosen:** independently maintained backend/frontend release versions for one bundled local application.

## AD-023 — Recipe integration has focused effect/interpretation owners

**Decision:** `UvRecipeRunner` coordinates only. Command preparation/temporary lifetime, structured output decoding, security-advisory extraction, and report semantics have separate focused integration owners.

**Why:** The previous runner contained the backend's highest branching function because recursive audit interpretation and process/report policy were mixed together.

**Not chosen:** one recipe runner containing command templates, JSON traversal, security semantics, temporary output and durable report construction.

## AD-024 — Automatic migration is an explicit local transaction

**Decision:** automatic migration is modeled as pure plan -> effectful package execution -> changed-file validation/local Git publication -> immutable report construction. Runtime precondition failures are typed domain errors.

**Why:** Migration mutates manifests/lockfiles and creates a review commit. Those stages have different rollback/recovery semantics and should be reviewable independently.

**Not chosen:** a single long runner with inline Git/uv branches and generic `ValueError` outcomes.

## AD-025 — Aggregate Python helper modules are forbidden

**Decision:** source modules named `common.py`, `utils.py`, or `helpers.py` are forbidden. Shared behavior must have a narrow owner name.

**Why:** `engine/operations/common.py` had accumulated command cancellation, toolchain detection, readiness and post-update validation—four unrelated reasons to change.

**Not chosen:** keeping a generic helper bucket because multiple operations import it.

## AD-026 — Explanation localization follows generated ReasonCode vocabulary

**Decision:** frontend explanation keys are derived as `explanations.<ReasonCode>.<field>`. The static i18n audit verifies every generated ReasonCode has `what`, `reason`, `impact`, and `nextAction` in every locale.

**Why:** A 180+ line switch repeated the enum solely to construct mechanically predictable translation keys. The convention plus executable parity check removes duplication without reducing safety.

**Not chosen:** a hand-maintained ReasonCode-to-i18n-key mapping.

## AD-027 — Architecture contract modules have focused ownership

**Decision:** architecture discovery remains automatic, but unrelated base checks live in focused source-shape, backend-boundary, frontend, SSOT/API, and policy/release contract modules. `base_contract.py` must not return.

**Why:** Making the runner tiny did not remove cognitive load if one contract module still contained unrelated rule implementations.

**Not chosen:** a single base architecture contract that owns every foundational rule.



## AD-028 — Workflow advancement uses one FleetRun observation

**Decision:** One `WorkflowExecutionEngine.advance()` decision reads the active FleetRun exactly once and passes that immutable `FleetRunDetail` through completion logic.

**Why:** Fleet runs complete asynchronously. Reading the same run twice can observe non-terminal state first and terminal state second, causing the engine to fall through and submit the same workflow step again without advancing its index. One observation makes the decision internally consistent; the next scheduler tick is the next observation boundary.

**Rejected:** “Confirm” run status with a second read inside the same advancement. This creates a time-of-check/time-of-use race instead of adding safety.

## AD-029 — Workflow steps use durable deterministic claims

**Decision:** Before a workflow step starts any FleetRun, `WorkflowExecutionStore.claim_current_step()` durably records a FleetRun ID derived from `(workflow_run_id, step_index)`. Re-entry uses the same ID.

**Why:** A crash or concurrent tick between “start run” and “record run ID” can orphan work and start the same logical step twice. Claim-first makes retry idempotent.

**Not chosen:** generate a new FleetRun ID on each attempt.

## AD-030 — Workflow execution transitions are compare-and-set

**Decision:** `WorkflowExecution.record_version` is incremented on every persisted transition and updates require the expected revision. Stale writers raise `WorkflowExecutionStale`.

**Why:** Multiple scheduler/API callers can observe the same execution. Blind updates let an older observation overwrite a newer step/terminal state.

**Not chosen:** process-local mutexes as the correctness boundary; GUI/CLI/runtime processes may differ.

## AD-031 — Workflow executions snapshot their executable plan

**Decision:** `WorkflowExecutionPlan` captures the step list, stop-on-attention policy, name, and definition update identity when execution begins. Advancing never re-reads mutable definition semantics.

**Why:** Editing/deleting a saved workflow mid-run must not alter or erase work already admitted.

**Not chosen:** dynamically applying the newest workflow definition to an active execution.

## AD-032 — FleetRun admission is one immutable fact

**Decision:** `RUN_ADMITTED` is the first and only admission fact; it carries action/target and the immutable repository target set. The former `RUN_QUEUED -> TARGETS_CAPTURED` split is removed.

**Why:** Those two facts are one logical admission decision. Splitting them created a crash window and made durable/global revision semantics harder to reason about.

**Not chosen:** compatibility wrappers for `create_run()` / `capture_targets()`; this project is pre-live and the split is unsafe.

## AD-033 — Fixed FleetRun identities are idempotent

**Decision:** `FleetRunManager.start(..., fleet_run_id=...)` treats the supplied identity as an idempotency key. If the same ID is already bound to the same operation intent, it returns that run rather than resubmitting work.

**Why:** Durable workflow claims only prevent duplicates if the downstream run boundary also recognizes retries as the same logical action.

**Not chosen:** “best effort” duplicate suppression only in the process-local supervisor.

## AD-034 — Repository and terminal facts are atomic claims

**Decision:** `REPOSITORY_CLAIMED` commits the deterministic operation identity and baseline, `REPOSITORY_EFFECT_STARTED` commits only after the repository/cancellation fence passes, operation report + completion remain one `FleetOperationCommitted` fact, and all run completion/cancel/failure intents pass through `Journal.terminalize_run()`.

**Why:** A duplicate worker must lose the durable claim before execution, and claim alone must not be confused with proof that external effects began. Terminal races still have one serialized winner.

**Not chosen:** side effect first / audit event later, or read-then-append terminalization in services.

## AD-035 — Cancellation fact and lease flag are one transaction

**Decision:** `ExecutionCoordinator.request_cancel_with()` persists the Journal cancellation request and SQLite lease `cancel_requested_at` flag in the same transaction.

**Why:** Cancellation is one logical state transition spanning domain history and execution authority. Separate commits can leave one side cancelled and the other still executing.

**Not chosen:** eventual consistency between Journal cancellation state and the lease row.


## AD-036 — Repository attempts claim operation identity before effects

**Decision:** `REPOSITORY_CLAIMED` contains a deterministic operation ID derived from the FleetRun and repository identity plus the pre-effect baseline. `REPOSITORY_EFFECT_STARTED` reuses that identity, and the exact same ID must appear in the committed report.

**Why:** A process can die after external effects but before durable result commit. Pre-effect identity makes that attempt traceable and prevents a later result from being attached to a different logical attempt.

**Not chosen:** generating the operation ID inside the runner after the repository-start fact.

## AD-037 — External effects use at-most-once automatic replay semantics

**Decision:** UV Fleet never automatically replays a repository attempt that crossed `REPOSITORY_EFFECT_STARTED` but has no durable completion, and never automatically replays a whole run after only some repository results committed.

**Why:** SQLite cannot atomically commit `uv`, Git, or filesystem side effects. Calling this exactly-once would be false; replaying an uncertain attempt can duplicate effects.

**Not chosen:** blind restart retries or a process-local deduplication cache.

## AD-038 — Restart recovery derives from the durable run cut

**Decision:** `FleetRunRecovery` owns restart reconciliation after execution infrastructure is composed. It distinguishes safe pre-effect interruption, unknown in-flight effects, partial durable completion, completed-without-terminal-fact, and cancellation recovery.

**Why:** These states have different safe outcomes. Persistence (`LocalState`) should not own execution-recovery policy.

**Not chosen:** marking every interrupted run failed with one generic recovery error.

## AD-039 — Operation commit identity is immutable and idempotent

**Decision:** committing the exact same `OperationReport` for an existing operation ID is a no-op; trying to reuse that ID for different canonical report content raises `JournalConflict`.

**Why:** duplicate delivery of the same completed result is harmless, while rebinding an attempt identity would corrupt lineage.

**Not chosen:** always rejecting duplicate delivery or last-write-wins operation identity.

## AD-040 — Runtime shutdown is quiesce, durable cancellation, then drain

**Decision:** process shutdown stops workflow scheduling, moves FleetRun submission into a one-way quiescing state, durably requests cancellation when work is not being drained normally, waits for admitted tasks to terminalize and release execution ownership, then closes the runtime. A closed supervisor never reopens, and `ApplicationRuntime` rejects background restart after quiescing begins.

**Why:** cancelling a queued future after `RUN_ADMITTED`/lease reservation leaves durable ownership without the worker that knows how to clean it. Startup recovery can repair that state, but graceful shutdown should not create crash-recovery work.

**Not chosen:** `ThreadPoolExecutor.shutdown(cancel_futures=True)` or process-local supervisor resurrection after shutdown.

## AD-041 — Direct operations claim identity before effects

**Decision:** every direct capability execution requires `DirectOperationAttemptStore` and creates a durable `direct_operation_attempts` claim before invoking its adapter; there is no executor bypass mode. The claim carries the operation ID used by the eventual `OperationReport`.

**Why:** direct writes previously had the same effect-before-report crash window as Fleet repository work but lacked a durable attempt identity.

**Not chosen:** treating direct CLI execution as exempt because it is synchronous from the caller's point of view. Process death is still asynchronous to SQLite/Git/uv.

## AD-042 — Unknown direct mutation outcomes quarantine replacement effects

**Decision:** startup reconciliation checks every `STARTED` direct attempt against the Journal. If its canonical report exists, the coordination row self-heals to `COMPLETED`; otherwise it becomes `OUTCOME_UNKNOWN`. Unknown mutating attempts block replacement effects on that repository until explicit operator acknowledgement, while read-only inspection remains allowed.

**Why:** automatically repeating a direct mutation after an uncertain process death can duplicate external effects. The attempt ledger is coordination state only; acknowledgement never fabricates history.

**Not chosen:** blind retry, last-write-wins attempt rows, or turning the attempt ledger into a second operation-report store.

## AD-043 — Capability effect safety is explicit

**Decision:** every `CapabilityDefinition` must explicitly declare `CommandSafety`; there is no default classification.

**Why:** direct-effect quarantine depends on knowing whether replacement execution can mutate environment/worktree state. A default-to-read-only omission would be a safety bypass.

**Not chosen:** inference from action names/runner families or a permissive default.


## AD-044 — Repository baselines are recovery evidence, not state authority

**Decision:** Effectful repository attempts capture a compact `RepositoryStateFingerprint` before effects. The fingerprint is attached to the attempt/run fact as immutable provenance evidence; it is never projected as an independent Fleet state authority.

**Why:** After process death, current repository evidence can distinguish an unchanged worktree from a changed one even when the canonical operation report was never committed. Keeping this evidence subordinate to Journal facts preserves SSOT.

**Not chosen:** full repository snapshots, mutable recovery shadow state, or treating the fingerprint as a replacement for Journal history.

## AD-045 — Recovery decisions are typed, durable and compare-and-set

**Decision:** Uncertain attempts reconcile to `CONFIRMED_APPLIED`, `CONFIRMED_NOT_APPLIED`, `PARTIALLY_APPLIED`, or `INDETERMINATE`. Direct-attempt recovery transitions persist a per-attempt `record_version` CAS.

**Why:** Recovery is a state transition, not an advisory string. Concurrent recovery callers must not independently overwrite the same decision.

**Not chosen:** last-write-wins recovery status, boolean `safe_to_retry`, or acknowledgement as the first recovery action.

## AD-046 — Reconciliation precedes retry or acknowledgement

**Decision:** `CONFIRMED_NOT_APPLIED` is the only evidence classification that automatically reopens replacement effects; canonical Journal evidence closes `CONFIRMED_APPLIED`. Partial/indeterminate outcomes remain quarantined and may be acknowledged only after inspection. Raw `OUTCOME_UNKNOWN` cannot be acknowledged.

**Why:** If the system can collect evidence, asking the operator to guess first discards useful safety information.

**Not chosen:** blind retry, acknowledgement-first recovery, or automatic rollback of uncertain repository changes.

## AD-047 — The invariant auditor is read-only

**Decision:** `SystemInvariantAuditor` may inspect Journal integrity, leases, run state, workflow admission and attempt/report consistency, but it never mutates those authorities.

**Why:** Detection and repair have different risk profiles. An auditor that changes state while diagnosing it becomes another hidden execution engine.

**Not chosen:** auto-healing inside audit traversal or a generic doctor command that mutates whatever it finds.

## AD-048 — Repair plans are explicit proposals, not a generic repair engine

**Decision:** `RepairPlan` names concrete next actions such as reconciliation or inspection and records whether confirmation is required. There is no generic `apply()`/`--force-fix-everything` recovery executor.

**Why:** Unknown external effects cannot be repaired safely by a transport-agnostic mechanism. Repairs must remain evidence- and capability-specific.

**Not chosen:** automatic rollback of uncertain work, generic SQL state rewriting, or “best effort” cleanup.

## AD-049 — Fault injection is explicit test/dev composition

**Decision:** Execution exposes named `FaultPoint` boundaries and production composes `NoFaultInjector`; tests/dev tooling may explicitly compose a deterministic injector.

**Why:** Crash/restart correctness should be proved at exact boundaries instead of relying on scheduler timing or random process kills.

**Not chosen:** production environment flags that randomly kill work or hidden fault behavior in domain services.

## AD-050 — Recovery UX shows evidence and uncertainty

**Decision:** The Recovery surface exposes baseline/current evidence, typed reconciliation outcome, invariant findings and explicit operator actions. It does not translate uncertainty into a generic retry button.

**Why:** Recovery must help the operator understand why automatic replay is blocked and what evidence is available.

**Not chosen:** silent quarantine, generic “Something went wrong”, or manual acknowledgement before reconciliation.

## AD-051 — Pre-live persistence has one genesis schema

**Decision:** `DATABASE_SCHEMA_VERSION = 1` describes the complete current SQLite schema. UV Fleet does not carry an internal schema migration chain before first release. A database with another non-zero schema version is rejected with an instruction to recreate local state.

**Why:** the app is pre-live and all durable state is disposable development data. Carrying schema 2..9 history makes contributors reason about releases that never existed and creates migration code that has no supported user population.

**Not chosen:** `ALTER TABLE` migrations, version-by-version upgrade functions, or accepting older development databases.

## AD-052 — Removed internal surfaces are deleted, not wrapped

**Decision:** when an internal API/script/model path is replaced, update every in-repo caller and delete the old surface in the same change. `OperationReport` therefore has no compatibility `schema_version`, and the former API-type stamping wrapper is removed.

**Why:** aliases and wrappers create multiple valid ways to do the same thing and preserve architecture history as runtime cognitive load.

**Not chosen:** deprecated routes, forwarding modules, import aliases, or compatibility entrypoints for pre-release internals.

## AD-053 — Stateful CLI behavior has focused command owners

**Decision:** `cli_runtime.py` is a thin dispatcher. Direct operations, durable-state commands, recovery commands, and observability commands live in separate `cli_runtime_*` owners.

**Why:** these commands have different dependencies and failure semantics. A single large dispatcher makes a small CLI change require understanding unrelated recovery/run inspection behavior.

**Not chosen:** private function aliases in `cli_runtime.py` that preserve the old module surface.

## AD-054 — Frontend governance rules are independently owned

**Decision:** utility ownership, executable tooling, mutation lifecycle, diagnostics, UX tokens, service-free reliability, deterministic reads, and transport policy each have their own architecture contract and rule ID (`FE-003` through `FE-010`).

**Why:** a single frontend-governance checker hid unrelated policies behind one pass/fail result and became another governance monolith.

**Not chosen:** one `frontend_governance_contract.py` that delegates to private subchecks.

## AD-055 — There is no generic hardening umbrella

**Decision:** domain error semantics, diagnostic correlation, application composition, CLI ownership, Journal integrity, execution safety, projections, and frontend transport are checked by their owning rules. `HARD-001` and `hardening_contract.py` are removed.

**Why:** “hardening” is not an architectural owner. Keeping a catch-all checker duplicated stronger rules and required contributors to understand two enforcement locations for the same invariant.

**Not chosen:** retaining a compatibility umbrella that re-runs owner-specific checks.

## AD-056 — Test setup follows the same narrow-ownership rule

**Decision:** tests use named factories/fakes (`operation_reports`, `repository_state`, `runtime_stack`, `capability_adapters`). Generic `tests/helpers.py` and `tests/support.py` are forbidden.

**Why:** test helper buckets accumulate hidden setup semantics and make tests look simpler while moving complexity into an unowned shared module.

**Not chosen:** exempting test code from the anti-junk-drawer rule.

## AD-057 — Architecture guards describe current invariants, not deleted-history catalogs

**Decision:** executable checks verify the current required shape and generic forbidden patterns. Developer reports and contributor contracts do not maintain long `REMOVED_PATHS` museums for files deleted many phases ago.

**Why:** historical path lists make the repository teach obsolete architecture. The cleanest anti-drift rule is to state what must be true now and reject generic compatibility mechanisms.

**Not chosen:** keeping every deleted filename forever as an architecture artifact.

## AD-058 — Repository intent and external effect start are different durable states

**Decision:** Fleet attempts use `REPOSITORY_CLAIMED` followed by `REPOSITORY_EFFECT_STARTED`; direct attempts use `CLAIMED` followed by `EFFECT_STARTED`.

**Why:** a durable operation identity/baseline proves intent, but does not prove that `uv`, Git, subprocess, or filesystem effects actually began. Conflating the two creates false quarantine after a pre-effect crash.

**Not chosen:** one generic `STARTED` state/event or a compatibility alias for the deleted vocabulary.

## AD-059 — Repository state is fenced immediately before effect admission

**Decision:** after the durable claim, `RepositoryEffectFence` re-checks cancellation and recomputes the repository fingerprint before `EFFECT_STARTED` is committed.

**Why:** the repository can be changed by a user or another process between baseline capture and execution. UV Fleet must detect that TOCTOU window before invoking an effectful adapter.

**Not chosen:** trusting the earlier snapshot indefinitely or attempting to lock the entire repository against every external tool.

## AD-060 — Pre-effect failure is proven not-applied

**Decision:** a direct attempt that fails while still `CLAIMED` transitions to `CONFIRMED_NOT_APPLIED`; it is not quarantined. A FleetRun interrupted with claim-only repository facts is restart-safe when no earlier repository effects were committed.

**Why:** quarantine is reserved for genuine uncertainty. Treating an exception before effect admission as outcome-unknown forces unnecessary operator work and weakens the meaning of recovery states.

**Not chosen:** mark every post-claim exception `OUTCOME_UNKNOWN`.

## AD-061 — Outcome unknown begins only after the effect-start fact

**Decision:** only `EFFECT_STARTED` attempts without a canonical `OperationReport` may become `OUTCOME_UNKNOWN` and enter evidence reconciliation.

**Why:** this makes the crash boundary precise and explainable: before it, replay is safe; after it, SQLite cannot prove what an external tool changed.

**Not chosen:** inference from exception type, elapsed time, or whether a command process happened to be spawned.

## AD-062 — Cancellation is checked on both sides of repository evidence capture

**Decision:** the effect fence checks cancellation before and after the current fingerprint is captured.

**Why:** a cancellation arriving while state is being inspected must still stop work before `EFFECT_STARTED` and adapter invocation.

**Not chosen:** a single earlier cancellation check in `FleetTargetExecution` or `CapabilityExecutor`.

## AD-063 — Completion lineage requires claim and effect-start

**Decision:** the FleetRun projector accepts `REPOSITORY_COMPLETED` only for the exact operation identity that was first claimed and then effect-started.

**Why:** a report must never be attached to a repository merely because an operation ID was reserved. Effect admission is part of the causal lineage of the completed work.

**Not chosen:** completion after claim-only or report-side inference of missing lifecycle facts.

## AD-064 — Pre-live cleanup deletes ambiguous attempt vocabulary

**Decision:** `REPOSITORY_STARTED`, direct `STARTED`, and `Journal.start_repository()` are removed outright. Tests, docs, generated contracts, and architecture guards use only the current two-stage model.

**Why:** aliases would preserve two meanings for “started” and make it possible for new code to bypass the effect fence.

**Not chosen:** deprecated enum members, forwarding Journal methods, schema compatibility values, or migration shims.

## AD-065 — Startup proves durable invariants before effect admission

**Decision:** restart reconciliation runs before `RuntimeSafetyService.refresh()`. New external effects are admitted only from a `PROVEN_SAFE` proof.

**Why:** atomic execution cannot protect a process that starts new work while its pre-existing durable state is already inconsistent.

**Not chosen:** start normally, log invariant failures, and hope later recovery fixes them.

## AD-066 — Degraded mode is read/recovery capable but mutation closed

**Decision:** failed startup proof keeps the API/UI usable for reads, diagnostics and recovery while `RuntimeSafetyGate` blocks direct effects, FleetRun admission and workflow starts before durable admission.

**Why:** operators need evidence to repair state, but unsafe durable state must never become a reason to create more effects.

**Not chosen:** fatal process exit for every invariant finding or fail-open mutation admission.

## AD-067 — One runtime safety gate owns external-effect admission

**Decision:** CLI/API/workflow execution share one process-local `RuntimeSafetyGate`; routes/features do not invent local safety booleans or bypass flags.

**Why:** separate checks drift and create exactly the alternate mutation semantics the repository has systematically removed.

**Not chosen:** route middleware only, `ignore_safety` flags, or capability-specific health exceptions.

## AD-068 — Runtime safety proof is refreshable evidence, not durable truth

**Decision:** Health and Recovery re-run the read-only auditor and atomically refresh the process-local proof.

**Why:** successful reconciliation should restore safe manual admission without rewriting a second state store.

**Not chosen:** persist a `safe=true` database flag or treat the startup proof as permanently current.

## AD-069 — Degraded startup does not silently resume periodic mutations

**Decision:** if startup was degraded, `WorkflowScheduler` is not started. A later healthy proof permits manual effects, but background periodic scheduling resumes only after application restart.

**Why:** recovery activity should not unexpectedly trigger asynchronous mutations as a side effect of reading Health/Recovery.

**Not chosen:** auto-start the scheduler from a recovery endpoint or proof refresh callback.

## AD-070 — Background worker failures remain typed

**Decision:** managed scheduler failures are represented by `BackgroundFailure` with code, `ErrorKind`, retryability, stage, message and observation time.

**Why:** a plain `last_error` string discards the same semantics already preserved for run/workflow/API failures.

**Not chosen:** logging-only failure visibility or string parsing in health/UX layers.

## AD-071 — Invariant proof never performs automatic corruption repair

**Decision:** `SystemInvariantAuditor` remains read-only. Repair plans may recommend known actions, but startup proof never rewrites Journal facts, force-releases live-looking leases or guesses external-effect outcomes.

**Why:** proof and repair have different authority. Mixing them can destroy the evidence required to understand an unsafe state.

**Not chosen:** auto-heal-on-start, force-fix-all, or downgrading corruption to a warning to preserve availability.

## AD-072 — Runtime safety proof is revision-bound

**Decision:** every `RuntimeSafetyProof` carries the durable `durable_revision` and integrity-verified Journal revision that were proved.

**Why:** a process-local healthy boolean becomes stale when another CLI/browser process changes SQLite state. Revision identity makes proof freshness explicit without persisting a second safety SSOT.

**Not chosen:** timeless `PROVEN_SAFE`, TTL-only safety, or a durable `safe=true` flag.

## AD-073 — Invariant audit reads one transactional Runtime Safety Cut

**Decision:** `SystemInvariantAuditor` reads Journal, execution lease, direct attempts, active workflows, and `durable_revision` from one SQLite read transaction and classifies that ephemeral `RuntimeSafetyCut`. The former before/after revision retry loop and `SAFETY_PROOF_UNSTABLE` assembly state are removed.

**Why:** all invariant-relevant durable facts already live in the same SQLite database. One read transaction is simpler and stronger than reconstructing a stable cut across several independently timed store transactions.

**Not chosen:** torn multi-transaction audits, bounded stable-cut retry loops, a persisted safety snapshot, or holding the read transaction open over external work.

## AD-074 — One safety assessment owns proof, audit, and repair-plan provenance

**Decision:** `RuntimeSafetyService.assess()` reads one Runtime Safety Cut, produces one invariant audit, records one proof, and derives one repair plan from that same audit. Recovery status consumes that assessment rather than independently auditing several times.

**Why:** a single response must not combine findings and proof from different durable revisions. Repair planning is classification of an existing audit, not another observation.

**Not chosen:** `RecoveryService.status()` refreshing/auditing/re-planning from separate cuts or another generic safety-manager layer.

## AD-075 — Direct execution lease acquisition CASes the proved durable revision

**Decision:** direct execution acquires its SQLite lease only when `state_metadata.durable_revision` still equals the admitted proof revision inside the same `BEGIN IMMEDIATE` transaction.

**Why:** a transactional Runtime Safety Cut proves a consistent past observation; another process can still mutate after that read transaction closes. Admission CAS closes that TOCTOU window.

**Not chosen:** treating the safety cut as reservation authority or checking revision in one transaction and acquiring the lease in another.

## AD-076 — Fleet lease and RUN_ADMITTED are one atomic admission

**Decision:** Fleet target selection is accepted only when it carries the same `durable_revision` as the proof, then SQLite atomically validates that revision, creates the Fleet lease and appends `RUN_ADMITTED`.

**Why:** this prevents stale target admission and the transient invariant where a Fleet lease exists without its FleetRun fact.

**Not chosen:** reserve lease -> select targets -> Journal admission as separate durable transactions.

## AD-077 — Workflow execution creation CASes the proved durable revision

**Decision:** `WorkflowExecutionStore.begin()` requires the runtime-safety `durable_revision` and verifies it inside the insertion transaction. Per-execution optimistic concurrency is separately named `record_version`.

**Why:** workflow plans must snapshot a definition from an admitted durable cut, while later row transitions need a distinct CAS version. Reusing one name for both concepts obscures concurrency semantics.

**Not chosen:** `state_revision` for both global safety epoch and row version, or creating a workflow execution from a definition read before a concurrent durable-state change.

## AD-078 — Lease ownership transitions participate in durable revision

**Decision:** lease acquire/release and expired-lease replacement advance `durable_revision`; heartbeat renewals do not.

**Why:** ownership topology can change invariant truth, while heartbeat timestamp churn represents the same owner and would make safety proofs immediately stale for no semantic reason.

**Not chosen:** excluding all lease changes from revision identity or incrementing the revision every heartbeat.

## AD-079 — Direct and Fleet share EffectAttempt semantics, not one universal Run

**Decision:** direct and Fleet repository effects share one domain transition policy for claim, effect-start, completion, uncertainty, reconciliation, quarantine, and retry safety. Their outer orchestration/persistence representations remain context-specific.

**Why:** the duplicated complexity is the repository effect lifecycle, not the fact that a direct synchronous operation and a multi-target FleetRun are the same orchestration object. Sharing the smaller semantic owner removes duplication without importing Fleet lifecycle into direct execution.

**Not chosen:** turning every direct operation into a FleetRun, a generic Saga framework, blind replay after `EFFECT_STARTED`, or a second Fleet attempt-result SSOT.

## AD-080 — Projection builders are the sole semantic owner of derived read state

**Decision:** named projection builders compute explanations, readiness, summary, attention, provenance and snapshot identity. Pydantic read models validate structural/local invariants and do not re-run projection functions to validate the values a builder just produced.

**Why:** builder -> model -> builder-again made the same invariant have two authorities and created reverse projection/model dependencies. Semantic correctness belongs in one projection owner plus focused tests.

**Not chosen:** a generic `StateProjection<T>` framework, persistent projection authority without profiling evidence, or Pydantic validators that require global projection history.

## AD-081 — Capability intent is resolved once at the boundary

**Decision:** incoming `(OperationAction, OperationTarget)` is resolved once into immutable `ResolvedCapabilityIntent`. Fleet selection, run admission, target execution and adapters consume that intent instead of repeatedly consulting the global capability registry.

**Why:** repeated resolution makes global composition an implicit dependency of many layers and risks independent reinterpretation of the same request. One resolved intent keeps capability meaning stable through admission/execution.

**Not chosen:** deep service-locator registry lookups, putting adapters inside `CapabilityDefinition`, or compatibility paths that accept both resolved and unresolved intent.

## AD-082 — Workflow outcome progression has one transition owner

**Decision:** one pure workflow transition function maps `(WorkflowExecution, FleetRunDetail)` to the next workflow state. One FleetRun observation is used per advancement decision; durable step claim, deterministic FleetRun ID and `record_version` CAS remain separate persistence guarantees.

**Why:** orchestration code should not scatter the same terminal/attention/failure mapping through engine/store/service branches. A domain transition owner reduces branches without introducing a workflow framework.

**Not chosen:** re-reading a FleetRun during one decision, a generic Saga/workflow engine, or moving scheduler thread lifecycle into `WorkflowService`.

## AD-083 — Composition may be split, but dependency resolution remains explicit

**Decision:** `ApplicationRuntime` remains the single public process composition root. Its construction is split into a small number of named build functions/bundles whose constructor relationships remain statically visible.

**Why:** the root had accumulated too much constructor detail, but a DI container/service locator would hide ownership and make API/CLI graph drift harder to inspect. Explicit composition is a feature for agentic maintenance.

**Not chosen:** dependency-injection framework, dictionary registry, service locator, or separate API/CLI composition roots.

## AD-084 — Frontend invalidation is resource-based while read/write controllers stay separate

**Decision:** reads declare typed `ReadResource` dependencies and mutations declare resources they invalidate; the central resource map derives affected `ReadScope`s. `ReadController` and `MutationController` remain separate and share only the causality primitives/resource vocabulary.

**Why:** direct mutation->screen/read-scope tables couple features to one another. Resource invalidation reduces that coupling without conflating response-authority logic with write-admission logic.

**Not chosen:** a merged generic request coordinator, component-owned invalidation policy, or frontend durable/shadow state.

## AD-085 — Frontend peer compatibility is explicit, never globally relaxed

**Decision:** keep npm peer validation enabled. While `eslint-plugin-jsx-a11y` 6.10.2 declares ESLint support only through v9, pin `eslint` and `@eslint/js` together on v9.39.5 and retain the narrow `package.json#overrides` mapping from the plugin's `eslint` edge to `$eslint`. `make setup` remains `npm install` and `make locks` remains `npm install --package-lock-only`.

**Why:** npm 10 overrides choose what a dependency edge resolves to; they do not rewrite an incompatible third-party peer range. The clean local graph therefore needs both a root ESLint major that the plugin actually declares compatible and narrow resolution to that root dependency. This keeps strict validation useful instead of silencing the conflict.

**Not chosen:** forcing ESLint v10 with `--legacy-peer-deps`, `--force`, or a claim that the scoped override amends peer metadata; `legacy-peer-deps=true` in `.npmrc`; or upgrading npm solely to gain another metadata-patching mechanism. Revisit the v9 pin/override when upstream jsx-a11y declares the newer major and a normal strict install/lock succeeds.

## AD-086 — Fleet admission uses one durable observation, then one CAS attempt

**Decision:** `FleetAdmissionPlanner` reads `RuntimeSafetyCut` and `LocalStateReadView` from the same SQLite read transaction. After the transaction closes, repository discovery/target selection consumes that captured durable state and produces one immutable `FleetAdmissionPlan`. `FleetRunManager` performs one CAS admission attempt; it does not retry to align separately observed proof/selection revisions.

**Why:** the former bounded convergence loop was correct but encoded a split-observation architecture. One observation makes ownership explicit; the existing CAS is the sole durable race check after the observation closes, while the repository effect fence protects later filesystem drift.

**Not chosen:** three-attempt proof/selection loops, holding the SQLite read transaction over filesystem discovery, or removing admission CAS because the observation was transactional.

## AD-087 — Durable scope mutation admission has one focused guard

**Decision:** `DurableScopeMutationGuard` owns the rule that locations/exclusions may mutate only while there is neither a live execution lease nor an active FleetRun. `LocalState` delegates that policy instead of constructing `ExecutionCoordinator` or interpreting run lifecycle itself.

**Why:** persistence should own transactions/data writes, while execution/run knowledge belongs to coordination. The combined rule still executes inside the same SQLite write transaction as the state mutation.

**Not chosen:** duplicating idle checks in each mutation method, letting `LocalState` construct execution services, or reducing the rule to lease-only/run-only checks.

## AD-088 — Dependency update outcome is classified from immutable evidence

**Decision:** `engine/operations/update.py` performs commands, gathers validation/Git evidence, and delegates final reason/verdict/return-code/resolution precedence to the pure `classify_update_outcome(UpdateEvidence)` owner. Repository integrity failures outrank command/validation success; validation policy failures outrank ordinary UPDATED/NO_UPDATES success.

**Why:** late inline rewriting of reason/verdict mixed effectful orchestration with policy and made precedence difficult to test independently. A pure classifier makes every branch explicit without adding a generic result framework.

**Not chosen:** reintroducing `_validation_outcome`/late mutation in `update.py`, a generic rule engine, or moving operation policy into API/UI presentation.

## AD-089 — Fleet HTTP implementation is resource-owned

**Decision:** keep the public `/api/fleet/...` hierarchy but implement snapshot, runs, campaigns, command center, security, and migration in focused route modules. `api/app.py` includes those routers explicitly.

**Why:** URL hierarchy is a transport design; it does not require unrelated resources to share one Python module. Focused route ownership lowers change coupling while preserving generated API compatibility.

**Not chosen:** restoring `api/routes/fleet.py`, changing URLs merely to match files, or adding a generic router registry.

## AD-090 — Current ownership is enforced as an executable contributor contract

**Decision:** architecture checks explicitly protect the scoped npm override/no-global-peer-relaxation rule, single-observation Fleet admission, delegated scope-mutation guard, pure update outcome owner, and focused Fleet API routers. Documentation describes the current owners and rejected shortcuts; tests use named factories rather than importing setup helpers from other test modules.

**Why:** a refactor is incomplete if the old architecture remains the easiest path for the next contributor or agent. Executable contracts make the desired owner discoverable and prevent a future cleanup from recreating the exact coupling just removed.

**Not chosen:** phase-only documentation, comments without executable checks, cross-test helper imports, or compatibility wrappers preserving removed owner paths.

