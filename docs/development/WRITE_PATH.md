# Write path

A supported mutation follows one direction:

```text
admit → capture targets → start lifecycle → execute → commit report → terminal event
```

`OperationService` is the single operation-result commit caller. Fleet repository completion is committed atomically with its `OperationReport`; do not persist a report first and acknowledge it later.

Execution admission/cancellation/heartbeat mechanics are hidden behind `ExecutionCoordinator` / `ExecutionSession`. Services should not manipulate SQLite lease rows or heartbeat threads directly.
