# Write path

```text
HTTP request / CLI
  -> admission
  -> ExecutionCoordinator lease
  -> typed CapabilityAdapter
  -> adapter returns OperationExecution
  -> ExecutionCommitBoundary
       -> assert current lease ownership
       -> Journal.commit_operation(OperationReport)
  -> append-only Journal fact
```

The critical rule is automatic: **adapter completion is not commit authority**. A lease may be lost while a command runs. `ExecutionCommitBoundary` revalidates ownership immediately before the Journal commit.

Services must not call `Journal.commit_operation()` directly for execution results. Journal itself remains execution-mechanism agnostic; lease knowledge belongs at the explicit execution commit boundary rather than inside raw Journal persistence.

For fleet work, `FleetRunManager` owns admission/query/cancel, `RunExecutionSupervisor` owns background task lifetime, `FleetRunExecution` owns one admitted run lifecycle, and `FleetTargetExecution` owns repository scheduling.


## Process and background ownership

`ApplicationRuntime` is the single composition root for stateful process entrypoints. Do not reproduce the constructor graph in API dependencies or CLI code. FastAPI lifespan starts/stops runtime-owned background workers; stateful CLI commands close the runtime in `finally`.

`WorkflowScheduler` owns periodic worker lifetime and observable tick/failure state. `WorkflowService.tick()` contains semantic work only. Background fleet-run failures are persisted as `FleetRunFailure` so code/kind/retryability/stage remain available after request/exception context is gone.

## Repository attempt identity and crash boundary

Fleet repository effects have an additional durable claim before the adapter runs:

```text
REPOSITORY_CLAIMED(repository_id, deterministic operation_id, baseline)
  -> repository/cancellation fence
  -> REPOSITORY_EFFECT_STARTED(same operation_id)
  -> adapter/uv/Git/filesystem effects
  -> ExecutionCommitBoundary ownership re-check
  -> OperationReport(same operation_id) + REPOSITORY_COMPLETED atomically
```

Do not generate a different operation identity inside a fleet adapter. `RUN-002` enforces identity/recovery lineage and `RUN-005` enforces claim -> fence -> effect-start -> adapter ordering. A claim-only restart is safe-to-retry; only an effect-started attempt without a canonical report is outcome-unknown.

SQLite cannot make external Git/uv/filesystem changes transactional. Therefore restart semantics are **at-most-once automatic replay**, not false exactly-once execution. `FleetRunRecovery` completes a run when all reports are already durable, marks pre-effect interruption retryable, and blocks automatic replay for open or partially committed repository work. Inspect those attempts with `uv run uv-fleet dev explain-run <run-id>` before starting replacement work.
## Evidence-based recovery boundary

External Git/uv/filesystem effects cannot share SQLite's transaction. Every effectful attempt therefore captures a pre-effect `RepositoryStateFingerprint` before the effect boundary. If the canonical `OperationReport` is absent after interruption, `RepositoryReconciler` compares durable baseline evidence with current repository state and records a typed outcome. `CONFIRMED_NOT_APPLIED` is retry-safe; `PARTIALLY_APPLIED` and `INDETERMINATE` remain quarantined. Manual acknowledgement is not valid before reconciliation.

`SystemInvariantAuditor` only reads authorities. `RepairPlan` proposes explicit reconciliation/inspection/restart-recovery actions; it never mutates state through a generic repair engine. Named `FaultPoint` injection exists for deterministic tests/dev composition only, while production uses `NoFaultInjector`.

Do not claim exactly-once external effects, automatically rollback uncertain repository state, add a generic force-repair path, or replace evidence reconciliation with acknowledgement-first recovery. See AD-044 through AD-050.


## Runtime proof before every new effect

The repository/effect protocol starts only after the process has proved its durable coordination state is safe:

```text
startup/recovery
  -> FleetRunRecovery + DirectOperationAttemptRecovery
  -> SystemInvariantAuditor.audit()
  -> RuntimeSafetyProof
       -> PROVEN_SAFE
            -> direct/Fleet/workflow admission may continue
       -> DEGRADED
            -> read + Recovery only
            -> RUNTIME_SAFETY_BLOCKED before lease/attempt/adapter
```

`RuntimeSafetyProof` is process-local evidence, not durable state. Health and Recovery refresh it from current facts. Do not persist a second `safe` flag, bypass it in one route/capability, or perform automatic corruption repair while proving invariants. If the process started degraded, periodic workflow scheduling remains stopped until the application is restarted after recovery.

The proof is revision-bound: `durable_revision`/`journal_revision` identify the exact Runtime Safety Cut that was proved. Admission never trusts a stale proof. Direct/workflow admission uses SQLite revision CAS; Fleet target selection is accepted only from that revision and the execution lease + `RUN_ADMITTED` fact are committed atomically. Heartbeats do not advance the revision because they renew the same ownership; lease acquisition/release does because ownership topology changed.
