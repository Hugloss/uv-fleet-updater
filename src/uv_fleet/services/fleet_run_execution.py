from __future__ import annotations

from enum import StrEnum

from uv_fleet.core.capability_registry import capability_for
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import FleetRunStatus, OperationAction
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.runtime.execution import ExecutionCoordinator, ExecutionTicket
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.fleet_target_execution import FleetTargetExecution


class _TerminalIntent(StrEnum):
    COMPLETE = "COMPLETE"
    CANCEL = "CANCEL"
    FAIL = "FAIL"


class FleetRunExecution:
    """Own one admitted Fleet run from lease activation through terminal journal state."""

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
        terminal = _TerminalIntent.FAIL
        error: str | None = "Fleet execution ended unexpectedly"
        try:
            with self._execution.activate(ticket) as session:
                if session.cancel_requested():
                    terminal, error = _TerminalIntent.CANCEL, None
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
                        terminal, error = _TerminalIntent.CANCEL, None
                    else:
                        session.assert_fleet_owner(fleet_run_id)
                        terminal, error = _TerminalIntent.COMPLETE, None
        except OperationCancelledError:
            terminal, error = _TerminalIntent.CANCEL, None
        except Exception as exc:
            terminal, error = _TerminalIntent.FAIL, str(exc)
        self._terminalize(fleet_run_id, terminal, error)

    def _terminalize(
        self,
        fleet_run_id: str,
        intent: _TerminalIntent,
        error: str | None,
    ) -> None:
        if intent is _TerminalIntent.COMPLETE:
            self._journal.complete_run(fleet_run_id)
            return
        detail = self._journal.read_view().run_detail(fleet_run_id)
        if detail is None:
            return
        if intent is _TerminalIntent.CANCEL or detail.run.status is FleetRunStatus.CANCELLING:
            if not detail.run.status.terminal:
                self._journal.cancel_run(fleet_run_id)
            return
        if not detail.run.status.terminal:
            self._journal.fail_run(fleet_run_id, error or "Fleet execution failed")
