# Safety

UV Fleet is local-first and binds its backend to loopback only. Safety is intentionally layered because each guard closes a different race; no single lock or transaction can make Git, `uv`, subprocess, filesystem, SQLite, and browser/CLI concurrency one atomic system.

Execution safety relies on SQLite cross-process execution admission, cancellable process groups for external commands, Git/worktree invariants, immutable Fleet targets, explicit capability safety classes, post-update validation, and local-only review preparation with no push.

## Prove before mutate

Startup performs canonical Fleet/direct restart reconciliation first. `SystemInvariantAuditor` then reads one ephemeral **Runtime Safety Cut** from a single SQLite read transaction. That cut contains exactly the durable evidence required for admission safety: `durable_revision`, the integrity-verified Journal view, active execution lease, direct effect attempts, and active workflow executions. It is neither a cache nor a second SSOT.

`RuntimeSafetyService` classifies that cut once and records one **revision-bound safety proof**. The same assessment supplies the invariant audit and repair plan; Recovery does not re-read durable state three different times to construct one response. A failed assessment puts the process in degraded safe mode: reads and evidence/recovery tooling remain available, while effect admission raises `RUNTIME_SAFETY_BLOCKED`.

A **stale proof** is never accepted as current authority. After a read transaction closes, another process can still mutate SQLite, so direct/Fleet/workflow admission must compare-and-set the proved `durable_revision`. Fleet admission is stricter about observation ownership: `FleetAdmissionPlanner` reads the safety cut and durable Fleet state from the **same SQLite transaction**, then target selection consumes that captured state. `FleetRunManager` makes one CAS admission attempt and commits **lease + RUN_ADMITTED** atomically; it does not retry internally to align two independently observed revisions. Lease acquisition/release changes ownership topology and advances `durable_revision`; heartbeat timestamps renew the same owner and deliberately do not.

## Which guard solves which race?

| Guard | Race it prevents | Must remain separate because |
|---|---|---|
| **Runtime Safety Cut** | Torn invariant observation across Journal/lease/attempt/workflow tables | It proves one consistent past observation; it does not reserve future authority. |
| **`durable_revision` admission CAS** | Another process mutates durable state after proof but before admission | A read transaction cannot stay open across execution admission or external work. |
| **Atomic Fleet `lease + RUN_ADMITTED`** | Lease/run split-brain and an admitted owner with no durable FleetRun fact | Lease ownership and run intent must appear together. |
| **Repository effect fence** | Repository/cancellation state changes between durable claim and external effect | SQLite cannot transact the worktree or Git state. |
| **`ExecutionCommitBoundary`** | A worker finishes after losing its lease and tries to publish success | Adapter completion is not commit authority. |
| **EffectAttempt recovery** | Blind replay after a crash when an external effect may already have started | External effects are not exactly-once; uncertainty must be explicit and reconciled. |

## EffectAttempt lifecycle

Direct and Fleet repository work share one semantic effect lifecycle: a durable `CLAIMED` attempt is intent only; the repository/cancellation fence must pass before `EFFECT_STARTED`. Only an effect-started attempt can become outcome-unknown. Recovery classifies evidence into retry-safe or operator-required outcomes rather than guessing or automatically replaying/rolling back.

The physical persistence can differ by orchestration context: direct attempts use the direct coordination ledger while Fleet attempts remain FleetRun Journal facts. The shared lifecycle is the semantic owner. The canonical completed `OperationReport` remains Journal-owned; attempt state is recovery/coordination evidence, not another result SSOT.

## Rejected safety shortcuts

- Do not replace the Runtime Safety Cut with several independently timed reads plus a retry loop.
- Do not restore the FleetRunManager three-attempt proof/selection convergence loop. Fleet safety and durable Fleet state come from one observation; a CAS failure means that plan is stale and must fail before admission.
- Do not persist `safe=true`, a durable safety snapshot, or another safety manager/SSOT.
- Do not hold the safety read transaction open over filesystem scans, subprocesses, or adapters.
- Do not remove admission CAS because the cut is transactional.
- Do not remove `ExecutionCommitBoundary` because Fleet admission is atomic; it protects a later stale-worker race.
- Do not turn every direct operation into a FleetRun merely to share effect safety.
- Do not introduce a generic Saga or repair engine around domain-specific recovery.
- Do not claim exactly-once external effects or automatically rollback uncertain repository state.
- Reconcile before manual acknowledgement; partial/indeterminate outcomes require explicit inspection.
- Do not fail-open on invariant failure or enable automatic corruption repair during proof.

Health and Recovery may create fresh assessments from durable facts, but those observations never mutate evidence. A degraded startup also leaves periodic workflow scheduling stopped for the lifetime of that process; restart after recovery to resume background scheduling.
