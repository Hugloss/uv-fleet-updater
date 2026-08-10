from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.models.enums import OperationAction
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.ports.operation_runner import OperationRunner
from uv_fleet.runtime.execution import ExecutionLease, ExecutionLeaseManager
from uv_fleet.runtime.journal import Journal


class OperationService:
    def __init__(
        self,
        runner: OperationRunner,
        journal: Journal,
        leases: ExecutionLeaseManager,
    ) -> None:
        self._runner = runner
        self._journal = journal
        self._leases = leases

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        target: OperationTarget | None = None,
        fleet_lease: ExecutionLease | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        if fleet_run_id is not None:
            if fleet_lease is None:
                raise ValueError("Fleet operations require the owning execution lease")
            self._leases.assert_fleet_owner(fleet_lease, fleet_run_id)
            return self._run_and_commit(
                repository,
                action,
                fleet_run_id=fleet_run_id,
                target=target,
                lease=fleet_lease,
                cancel_requested=cancel_requested,
            )

        lease = self._leases.acquire_direct()
        try:
            with self._leases.keep_alive(lease) as lease_lost:
                return self._run_and_commit(
                    repository,
                    action,
                    target=target,
                    lease=lease,
                    cancel_requested=lease_lost.is_set,
                )
        finally:
            self._leases.release(lease)

    def _run_and_commit(
        self,
        repository: Path,
        action: OperationAction,
        *,
        lease: ExecutionLease,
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
        execution = self._runner.run(repository, action, **runner_kwargs)
        self._leases.assert_owner(lease)
        self._journal.commit_operation(execution.report)
        return execution
