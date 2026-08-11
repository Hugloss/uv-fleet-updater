from __future__ import annotations

from uv_fleet.core.errors import ExecutionBusy, InvalidRunTransition, JournalConflict, OwnershipLost, RunNotFound, RuntimeSafetyStale
from uv_fleet.core.identity import new_fleet_run_id
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.run import FleetRunDetail, FleetRunEventBatch, FleetRunFailure, FleetRunHistoryPage, FleetRunState
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import FleetRunFailureStage, FleetRunStatus, FleetRunTerminalIntent, OperationAction
from uv_fleet.runtime.execution import ExecutionCoordinator, ExecutionTicket, RunExecutionSupervisor, RunTaskSnapshot
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.runtime_safety import RuntimeSafetyService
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
        runtime_safety: RuntimeSafetyService,
        supervisor: RunExecutionSupervisor | None = None,
    ) -> None:
        self._fleet = fleet
        self._journal = journal
        self._execution = execution
        self._runtime_safety = runtime_safety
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
        fleet_run_id: str | None = None,
    ) -> FleetRunState:
        fleet_run_id = fleet_run_id or new_fleet_run_id()
        existing = self._matching_existing_run(fleet_run_id, action, target)
        if existing is not None:
            return existing
        active = self._journal.active_run()
        if active is not None:
            raise ExecutionBusy(
                f"Fleet execution {active.fleet_run_id} is already {active.status.value.lower()}"
            )
        for _ in range(3):
            proof = self._runtime_safety.admit_effects()
            selection = self._fleet.target_selection(
                action, target=target, repository_ids=repository_ids
            )
            if proof.state_revision != selection.state_revision:
                continue
            assert proof.state_revision is not None
            try:
                ticket, state = self._execution.reserve_fleet_with(
                    fleet_run_id,
                    expected_state_revision=proof.state_revision,
                    mutate=lambda connection: self._journal.admit_run_in(
                        connection,
                        fleet_run_id,
                        action,
                        [entry.repository for entry in selection.targets],
                        target,
                    ),
                )
            except RuntimeSafetyStale:
                continue
            except JournalConflict:
                existing = self._matching_existing_run(fleet_run_id, action, target)
                if existing is not None:
                    return existing
                raise
            try:
                self._submit(fleet_run_id, action, target, list(selection.targets), ticket)
            except Exception:
                self._execution.abandon(ticket)
                raise
            return state
        raise RuntimeSafetyStale(
            "Durable state kept changing while FleetRun admission was being established"
        )

    def cancel(self, fleet_run_id: str) -> FleetRunState:
        detail = self.get(fleet_run_id)
        if detail.run.status.cancel_request_satisfied:
            return detail.run
        if detail.run.status.terminal:
            raise InvalidRunTransition(f"Fleet run is already terminal: {fleet_run_id}")
        try:
            return self._execution.request_cancel_with(
                fleet_run_id,
                lambda connection: self._journal.request_cancel_in(connection, fleet_run_id),
            )
        except InvalidRunTransition:
            return self._cancel_race_result(fleet_run_id)
        except OwnershipLost:
            return self._finish_cancel_request_after_lease_loss(fleet_run_id)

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

    def quiesce(self) -> None:
        self._supervisor.quiesce()

    def cancel_active_for_shutdown(self) -> FleetRunState | None:
        active = self._journal.active_run()
        if active is None or active.status.terminal:
            return active
        try:
            return self.cancel(active.fleet_run_id)
        except InvalidRunTransition:
            return self.get(active.fleet_run_id).run

    def shutdown(self, *, wait: bool = True) -> None:
        self._supervisor.shutdown(wait=wait)

    def _matching_existing_run(
        self,
        fleet_run_id: str,
        action: OperationAction,
        target: OperationTarget | None,
    ) -> FleetRunState | None:
        detail = self._journal.read_view().run_detail(fleet_run_id)
        if detail is None:
            return None
        if detail.run.action is not action or detail.run.target != target:
            raise JournalConflict(
                f"Fleet run identity {fleet_run_id} is already bound to another operation intent"
            )
        return detail.run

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
            self._journal.terminalize_run(
                fleet_run_id,
                FleetRunTerminalIntent.FAIL,
                FleetRunFailure.from_exception(exc, stage=FleetRunFailureStage.SUBMISSION),
            )
            raise

    def _finish_cancel_request_after_lease_loss(self, fleet_run_id: str) -> FleetRunState:
        detail = self.get(fleet_run_id)
        if detail.run.status is FleetRunStatus.CANCELLED:
            return detail.run
        if not detail.run.status.terminal:
            return self._journal.terminalize_run(
                fleet_run_id,
                FleetRunTerminalIntent.CANCEL,
            )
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
