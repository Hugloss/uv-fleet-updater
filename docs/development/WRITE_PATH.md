# Write path

`FleetRunManager` owns fleet lifecycle. `FleetService` answers which repositories may run. `CapabilityExecutor` performs one capability and is the single operation-result commit caller.

```text
API -> FleetRunManager -> FleetService -> CapabilityExecutor -> engine/adapter -> Journal
```

Fleet completion is committed atomically with its `OperationReport`; do not persist a report and acknowledge it through a second writer later.
