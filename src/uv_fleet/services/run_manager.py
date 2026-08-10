from __future__ import annotations

from uv_fleet.core.errors import InvalidRunTransition, OwnershipLost, RunNotFound
from uv_fleet.core.identity import new_fleet_run_id
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.run import FleetRunDetail, FleetRunEventBatch, FleetRunHistoryPage, FleetRunState
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import FleetRunStatus, OperationAction
from uv_fleet.runtime.execution import ExecutionCoordinator, ExecutionTicket, RunExecutionSupervisor, RunTaskSnapshot
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.fleet_run_execution import FleetRunExecution
from uv_fleet.services.fleet_target_execution import FleetTargetExecution


class FleetRunManager:
    """Admit/query/cancel Fleet runs; execution lifecycle is delegated to FleetRunExecution."""

    def __init__(
        self,
        fleet: FleetService,
        executor: CapabilityExecutor,
        journal: Journal,
        execution: ExecutionCoordinator,
        supervisor: RunExecutionSupervisor | None = None,
    ) -> None:
        self._fleet = fleet
        self._journal = journal
        self._execution = execution
        self._supervisor = supervisor or RunExecutionSupervisor()
        self._run_execution = FleetRunExecution(
            execution,
            journal,
            FleetTargetExecution(executor, journal),
        )

    def start(
        self,
        action: OperationAction,
        *,
        target: OperationTarget | None = None,
        repository_ids: set[str] | None = None,
    ) -> FleetRunState:
        fleet_run_id = new_fleet_run_id()
        ticket = self._execution.reserve_fleet(fleet_run_id)
        try:
            targets = self._fleet.targets(action, target=target, repository_ids=repository_ids)
            self._journal.create_run(fleet_run_id, action, target)
            state = self._journal.capture_targets(
                fleet_run_id,
                [entry.repository for entry in targets],
            )
            self._submit(fleet_run_id, action, target, targets, ticket)
            return state
        except Exception:
            self._execution.abandon(ticket)
            raise

    def cancel(self, fleet_run_id: str) -> FleetRunState:
        detail = self.get(fleet_run_id)
        if detail.run.status.cancel_request_satisfied:
            return detail.run
        if detail.run.status.terminal:
            raise InvalidRunTransition(f"Fleet run is already terminal: {fleet_run_id}")
        try:
            state = self._journal.request_cancel(fleet_run_id)
        except InvalidRunTransition:
            return self._cancel_race_result(fleet_run_id)
        try:
            self._execution.request_cancel(fleet_run_id)
        except OwnershipLost:
            return self._finish_cancel_request_after_lease_loss(fleet_run_id)
        return state

    def get(self, fleet_run_id: str) -> FleetRunDetail:
        detail = self._journal.read_view().run_detail(fleet_run_id)
        if detail is None:
            raise RunNotFound(f"Unknown fleet run: {fleet_run_id}")
        return detail

    def history(self, *, limit: int = 20, before_revision: int | None = None) -> FleetRunHistoryPage:
        return self._journal.read_view().run_history(limit=limit, before_revision=before_revision)

    def events(self, fleet_run_id: str, after: int = 0) -> FleetRunEventBatch:
        return self._journal.run_events(fleet_run_id, after)

    def task(self, fleet_run_id: str) -> RunTaskSnapshot | None:
        return self._supervisor.snapshot(fleet_run_id)

    def shutdown(self, *, wait: bool = False) -> None:
        self._supervisor.shutdown(wait=wait)

    def _submit(
        self,
        fleet_run_id: str,
        action: OperationAction,
        target: OperationTarget | None,
        targets: list[RepositoryCatalogEntry],
        ticket: ExecutionTicket,
    ) -> None:
        try:
            self._supervisor.submit(
                fleet_run_id,
                lambda: self._run_execution.execute(fleet_run_id, action, target, targets, ticket),
            )
        except Exception as exc:
            self._journal.fail_run(fleet_run_id, f"Fleet execution could not be submitted: {exc}")
            raise

    def _finish_cancel_request_after_lease_loss(self, fleet_run_id: str) -> FleetRunState:
        detail = self.get(fleet_run_id)
        if detail.run.status is FleetRunStatus.CANCELLED:
            return detail.run
        if detail.run.status is FleetRunStatus.CANCELLING:
            try:
                return self._journal.cancel_run(fleet_run_id)
            except InvalidRunTransition:
                return self._cancel_race_result(fleet_run_id)
        return self._cancel_race_result(fleet_run_id)

    def _cancel_race_result(self, fleet_run_id: str) -> FleetRunState:
        detail = self.get(fleet_run_id)
        if detail.run.status.cancel_request_satisfied:
            return detail.run
        if detail.run.status.terminal:
            raise InvalidRunTransition(f"Fleet run is already terminal: {fleet_run_id}")
        raise InvalidRunTransition(
            f"Fleet run cancellation did not reach a stable state: {fleet_run_id}"
        )
