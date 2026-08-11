# Data flow

## Execute a fleet action

```text
React POST /api/fleet/runs
  -> FleetRunManager admits the run and reserves execution
  -> FleetRunExecution owns lease activation/terminalization
  -> FleetTargetExecution owns repository-level serial/parallel work
  -> FleetService resolves capability + validates targets/prerequisites
  -> Journal captures immutable run intent/targets
  -> CapabilityExecutor executes each repository
  -> native engine / recipe / campaign / migration adapter
  -> CapabilityExecutor atomically commits OperationReport
  -> FleetRunExecution terminalizes lifecycle
```

## Read current state

```text
LocalDatabase BEGIN
  -> state revision + locations + exclusions + journal cut
  -> LocalStateReadView
  -> repository/run/product projections
  -> FleetSnapshot/API
  -> createApiClient runtime validation
  -> focused feature hook
  -> app page composition
```

Do not perform several unrelated Journal reads to build one snapshot; use the pinned read view.


## Frontend write boundary

```text
UI action
  -> focused feature/app action
  -> ApiClientProvider
  -> MutationController acquires unique token synchronously
  -> createApiClient validates request contract
  -> local /api write
  -> createApiClient validates response contract
  -> token release + busy=false
```

There is no feature-level backend provider integration and no parallel mutation path. Reads may run concurrently; writes are serialized by rejecting overlap at the shared mutation boundary.

## Runtime safety admission dataflow

Before any new external effect is admitted, restart reconciliation feeds a read-only system invariant audit. The result is recorded as one process-local `RuntimeSafetyProof`. `CapabilityExecutor`, `FleetRunManager`, and `WorkflowService` all consume the same `RuntimeSafetyGate` before their own admission steps. A degraded proof never changes Journal facts by itself; it only closes mutation admission while preserving read/recovery dataflow.

Health and Recovery re-run the auditor and refresh this gate. There is no durable safety shadow state and no feature-local override.
