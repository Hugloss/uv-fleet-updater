from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.capability_registry import capability_for
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.ports.capability_adapter import (
    CapabilityAdapterResolver,
    CapabilityExecutionRequest,
)
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.runtime.execution import ExecutionCoordinator, ExecutionSession
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.capability_adapters import DefaultCapabilityAdapterRegistry


class CapabilityExecutor:
    """Perform one resolved capability and atomically commit its canonical result."""

    def __init__(
        self,
        journal: Journal,
        execution: ExecutionCoordinator,
        adapters: CapabilityAdapterResolver | None = None,
    ) -> None:
        self._journal = journal
        self._execution = execution
        self._adapters = adapters or DefaultCapabilityAdapterRegistry()

    def run_direct(
        self,
        repository: Path,
        action: OperationAction,
        *,
        target: OperationTarget | None = None,
    ) -> OperationExecution:
        ticket = self._execution.reserve_direct()
        with self._execution.activate(ticket) as session:
            return self._run_and_commit(
                CapabilityExecutionRequest(
                    repository=repository,
                    action=action,
                    fleet_run_id=None,
                    target=target,
                    cancel_requested=session.cancel_requested,
                ),
                session,
            )

    def run_fleet(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str,
        target: OperationTarget | None,
        session: ExecutionSession,
        cancel_requested: Callable[[], bool],
    ) -> OperationExecution:
        session.assert_fleet_owner(fleet_run_id)
        return self._run_and_commit(
            CapabilityExecutionRequest(
                repository=repository,
                action=action,
                fleet_run_id=fleet_run_id,
                target=target,
                cancel_requested=cancel_requested,
            ),
            session,
        )

    def _run_and_commit(
        self,
        request: CapabilityExecutionRequest,
        session: ExecutionSession,
    ) -> OperationExecution:
        capability = capability_for(request.action, request.target)
        adapter = self._adapters.resolve(capability)
        result = adapter.execute(request)
        # Safety boundary: work may have outlived its lease. Never commit until ownership is re-proven.
        session.assert_owner()
        self._journal.commit_operation(result.report)
        return result
