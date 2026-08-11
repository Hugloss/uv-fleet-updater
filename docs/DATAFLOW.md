# Data flow

## Direct operation

```text
CLI/direct service request
  -> resolve action + target once -> ResolvedCapabilityIntent
  -> RuntimeSafetyService.assess/admit_effects
       -> one transactional Runtime Safety Cut
       -> revision-bound RuntimeSafetyProof
  -> CAS durable_revision + acquire direct lease
  -> EffectAttempt CLAIMED + pre-effect RepositoryStateFingerprint
  -> repository/cancellation fence
  -> EffectAttempt EFFECT_STARTED
  -> typed adapter
  -> ExecutionCommitBoundary re-proves ownership
  -> Journal OperationReport
  -> EffectAttempt COMPLETED
```

If the process disappears after `EFFECT_STARTED` but before canonical completion, restart recovery reconciles evidence. It never blindly replays the external effect.

## Fleet action

```text
React POST /api/fleet/runs
  -> resolve action + target once -> ResolvedCapabilityIntent
  -> FleetAdmissionPlanner
       -> one SQLite read transaction
            -> RuntimeSafetyCut
            -> LocalStateReadView using the same verified Journal cut/revision
       -> close read transaction
       -> admit that exact safety cut
       -> FleetService target selection from the captured LocalStateReadView
       -> FleetAdmissionPlan(durable_revision, immutable targets)
  -> one SQLite CAS + atomic lease + RUN_ADMITTED
  -> RunExecutionSupervisor
  -> FleetRunExecution
  -> FleetTargetExecution
       -> repository attempt CLAIMED
       -> repository/cancellation fence
       -> EFFECT_STARTED
       -> CapabilityExecutor using the resolved intent
       -> ExecutionCommitBoundary
       -> OperationReport + repository completion
  -> FleetRun reducer/projector
  -> serialized terminalization
```

A changed durable revision causes the single admission CAS to fail before a Fleet lease/run fact is created. `FleetRunManager` does not auto-loop to converge observations; a new request/explicit retry obtains a new plan. Atomic admission does not remove the later effect fence or commit-ownership check.

## Read current Fleet state

```text
LocalDatabase BEGIN
  -> durable_revision + locations + exclusions + Journal cut
  -> LocalStateReadView
  -> repository/run/product projections
  -> named projection builders
  -> FleetSnapshot/API
  -> generated TypeScript API contract
  -> focused feature hook/page
```

Do not perform several unrelated Journal reads to build one snapshot. Projection models are outputs, not an additional semantic authority.

## Runtime safety assessment

```text
LocalDatabase BEGIN (read)
  -> durable_revision
  -> verified JournalReadView
  -> active lease
  -> direct effect attempts
  -> active workflow executions
  -> RuntimeSafetyCut
COMMIT read transaction
  -> SystemInvariantAuditor.audit(cut)
  -> RepairPlan from the same audit
  -> RuntimeSafetyProof from the same revision
```

There is no before/after stable-cut retry loop and no durable safety shadow state. The CAS at admission still closes the post-read TOCTOU window.

## Workflow advancement

```text
WorkflowExecution
  -> deterministic current-step FleetRun ID
  -> one FleetRunDetail observation
  -> workflow transition reducer
       -> wait / advance / complete / attention / fail / cancel
  -> row record_version CAS
```

Do not re-read the same FleetRun inside one advancement decision or wrap this domain lifecycle in a generic Saga framework.

## Frontend causality

```text
write
  -> MutationController token
  -> API mutation
  -> CausalityClock advances
  -> mutation declares invalidated ReadResources
  -> resource map resolves affected ReadScopes
  -> active dependent reads are superseded/invalidated

read
  -> ReadController(scope, identity, minimum causality)
  -> abort/supersede older same-scope work
  -> accept response only when generation + causality are authoritative
```

`ReadController` and `MutationController` intentionally remain separate. There is no feature-owned concurrency lifecycle and no merged generic request coordinator.
