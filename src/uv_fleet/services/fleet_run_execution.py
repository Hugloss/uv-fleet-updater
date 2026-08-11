from __future__ import annotations

from uv_fleet.core.capability_registry import capability_for
from uv_fleet.core.errors import ErrorKind
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.run import FleetRunFailure
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import FleetRunFailureStage, FleetRunTerminalIntent, OperationAction
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.runtime.execution import ExecutionCoordinator, ExecutionTicket
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.fleet_target_execution import FleetTargetExecution


class FleetRunExecution:
    """Own one admitted Fleet run from lease activation through one atomic terminal intent."""

    def __init__(
        self,
        execution: ExecutionCoordinator,
        journal: Journal,
        targets: FleetTargetExecution,
    ) -> None:
        self._execution = execution
        self._journal = journal
        self._targets = targets

    def execute(
        self,
        fleet_run_id: str,
        action: OperationAction,
        target: OperationTarget | None,
        targets: list[RepositoryCatalogEntry],
        ticket: ExecutionTicket,
    ) -> None:
        terminal = FleetRunTerminalIntent.FAIL
        failure: FleetRunFailure | None = FleetRunFailure(
            code="UNEXPECTED_RUN_FAILURE",
            kind=ErrorKind.INTERNAL,
            retryable=False,
            stage=FleetRunFailureStage.EXECUTION,
            message="Fleet execution ended unexpectedly",
        )
        try:
            with self._execution.activate(ticket) as session:
                if session.cancel_requested():
                    terminal, failure = FleetRunTerminalIntent.CANCEL, None
                else:
                    self._journal.start_run(fleet_run_id)
                    capability = capability_for(action, target)
                    self._targets.execute(
                        fleet_run_id,
                        action,
                        target,
                        targets,
                        session,
                        parallel_safe=capability.parallel_safe,
                    )
                    if session.cancel_requested():
                        terminal, failure = FleetRunTerminalIntent.CANCEL, None
                    else:
                        session.assert_fleet_owner(fleet_run_id)
                        terminal, failure = FleetRunTerminalIntent.COMPLETE, None
        except OperationCancelledError:
            terminal, failure = FleetRunTerminalIntent.CANCEL, None
        except Exception as exc:
            terminal, failure = FleetRunTerminalIntent.FAIL, FleetRunFailure.from_exception(
                exc, stage=FleetRunFailureStage.EXECUTION
            )
        self._journal.terminalize_run(fleet_run_id, terminal, failure)
