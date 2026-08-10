from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.ports.operation_runner import OperationRunner
from uv_fleet.runtime.coordinator import ExecutionCoordinator, ExecutionSession
from uv_fleet.runtime.journal import Journal


class OperationService:
    def __init__(
        self,
        runner: OperationRunner,
        journal: Journal,
        execution: ExecutionCoordinator,
    ) -> None:
        self._runner = runner
        self._journal = journal
        self._execution = execution

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        target: OperationTarget | None = None,
        fleet_execution: ExecutionSession | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        if fleet_run_id is not None:
            if fleet_execution is None:
                raise ValueError("Fleet operations require the owning execution session")
            fleet_execution.assert_fleet_owner(fleet_run_id)
            return self._run_and_commit(
                repository,
                action,
                fleet_run_id=fleet_run_id,
                target=target,
                execution=fleet_execution,
                cancel_requested=cancel_requested,
            )

        ticket = self._execution.reserve_direct()
        with self._execution.activate(ticket) as execution:
            return self._run_and_commit(
                repository,
                action,
                target=target,
                execution=execution,
                cancel_requested=execution.cancel_requested,
            )

    def _run_and_commit(
        self,
        repository: Path,
        action: OperationAction,
        *,
        execution: ExecutionSession,
        target: OperationTarget | None = None,
        fleet_run_id: str | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        runner_kwargs = {
            "fleet_run_id": fleet_run_id,
            "cancel_requested": cancel_requested,
        }
        if target is not None:
            runner_kwargs["target"] = target
        result = self._runner.run(repository, action, **runner_kwargs)
        execution.assert_owner()
        self._journal.commit_operation(result.report)
        return result
