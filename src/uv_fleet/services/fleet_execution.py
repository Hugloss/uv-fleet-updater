from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed

from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.repository import RepositoryCatalogEntry, RepositoryIdentity
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.ports.operation_runner import OperationCancelledError
from uv_fleet.core.policy import DEFAULT_FLEET_PARALLELISM
from uv_fleet.runtime.coordinator import ExecutionSession
from uv_fleet.services.operations import OperationService

StartCallback = Callable[[RepositoryIdentity], None]
CancelCallback = Callable[[], bool]


def execute_fleet_operations(
    operations: OperationService,
    targets: list[RepositoryCatalogEntry],
    action: OperationAction,
    fleet_run_id: str,
    target: OperationTarget | None,
    on_start: StartCallback,
    fleet_execution: ExecutionSession,
    cancel_requested: CancelCallback,
    *,
    parallel_safe: bool,
) -> list[OperationExecution]:
    if parallel_safe:
        return _parallel(operations, targets, action, fleet_run_id, target, on_start, fleet_execution, cancel_requested)
    return _serial(operations, targets, action, fleet_run_id, target, on_start, fleet_execution, cancel_requested)


def _execute_one(
    operations: OperationService,
    entry: RepositoryCatalogEntry,
    action: OperationAction,
    fleet_run_id: str,
    target: OperationTarget | None,
    on_start: StartCallback,
    fleet_execution: ExecutionSession,
    cancel_requested: CancelCallback,
) -> OperationExecution:
    if cancel_requested():
        raise OperationCancelledError("Fleet run cancellation requested")
    on_start(entry.repository)
    return operations.run(
        entry.repository.path,
        action,
        fleet_run_id=fleet_run_id,
        target=target,
        fleet_execution=fleet_execution,
        cancel_requested=cancel_requested,
    )


def _serial(
    operations: OperationService,
    targets: list[RepositoryCatalogEntry],
    action: OperationAction,
    fleet_run_id: str,
    target: OperationTarget | None,
    on_start: StartCallback,
    fleet_execution: ExecutionSession,
    cancel_requested: CancelCallback,
) -> list[OperationExecution]:
    return [
        _execute_one(operations, entry, action, fleet_run_id, target, on_start, fleet_execution, cancel_requested)
        for entry in targets
    ]


def _parallel(
    operations: OperationService,
    targets: list[RepositoryCatalogEntry],
    action: OperationAction,
    fleet_run_id: str,
    target: OperationTarget | None,
    on_start: StartCallback,
    fleet_execution: ExecutionSession,
    cancel_requested: CancelCallback,
) -> list[OperationExecution]:
    executions: list[OperationExecution] = []
    errors: list[Exception] = []
    with ThreadPoolExecutor(max_workers=DEFAULT_FLEET_PARALLELISM) as executor:
        futures = [
            executor.submit(_execute_one, operations, entry, action, fleet_run_id, target, on_start, fleet_execution, cancel_requested)
            for entry in targets
        ]
        for future in as_completed(futures):
            try:
                executions.append(future.result())
            except Exception as exc:
                errors.append(exc)
    if errors:
        raise errors[0]
    return executions
