from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Thread

from uv_fleet.core.capabilities import capability_for
from uv_fleet.core.identity import new_fleet_run_id
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.run import FleetRunDetail, FleetRunEventBatch, FleetRunHistoryPage, FleetRunState
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.policy import DEFAULT_FLEET_PARALLELISM
from uv_fleet.core.vocabulary import FleetRunStatus, OperationAction
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.runtime.execution import ExecutionCoordinator, ExecutionLeaseLostError, ExecutionSession, ExecutionTicket
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.fleet import FleetService


class FleetRunManager:
    """Own fleet lifecycle; CapabilityExecutor owns one-repository execution/commit."""

    def __init__(
        self,
        fleet: FleetService,
        executor: CapabilityExecutor,
        journal: Journal,
        execution: ExecutionCoordinator,
    ) -> None:
        self._fleet = fleet
        self._executor = executor
        self._journal = journal
        self._execution = execution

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
            state = self._journal.capture_targets(fleet_run_id, [entry.repository for entry in targets])
        except Exception:
            self._execution.abandon(ticket)
            raise
        Thread(
            target=self._execute,
            args=(fleet_run_id, action, target, targets, ticket),
            name=f"uv-fleet-{action.value}-{fleet_run_id}",
            daemon=True,
        ).start()
        return state

    def cancel(self, fleet_run_id: str) -> FleetRunState:
        detail = self.get(fleet_run_id)
        if detail.run.status.cancel_request_satisfied:
            return detail.run
        if detail.run.status.terminal:
            raise ValueError(f"Fleet run is already terminal: {fleet_run_id}")
        try:
            state = self._journal.request_cancel(fleet_run_id)
        except ValueError:
            return self._cancel_race_result(fleet_run_id)
        try:
            self._execution.request_cancel(fleet_run_id)
        except ExecutionLeaseLostError:
            return self._finish_cancel_request_after_lease_loss(fleet_run_id)
        return state

    def get(self, fleet_run_id: str) -> FleetRunDetail:
        detail = self._journal.read_view().run_detail(fleet_run_id)
        if detail is None:
            raise KeyError(f"Unknown fleet run: {fleet_run_id}")
        return detail

    def history(self, *, limit: int = 20, before_revision: int | None = None) -> FleetRunHistoryPage:
        return self._journal.read_view().run_history(limit=limit, before_revision=before_revision)

    def events(self, fleet_run_id: str, after: int = 0) -> FleetRunEventBatch:
        return self._journal.run_events(fleet_run_id, after)

    def _execute(
        self,
        fleet_run_id: str,
        action: OperationAction,
        target: OperationTarget | None,
        targets: list[RepositoryCatalogEntry],
        ticket: ExecutionTicket,
    ) -> None:
        terminal: tuple[str, str | None] = ("failed", "Fleet execution ended unexpectedly")
        try:
            with self._execution.activate(ticket) as session:
                if session.cancel_requested():
                    terminal = ("cancel", None)
                else:
                    self._journal.start_run(fleet_run_id)
                    self._execute_targets(fleet_run_id, action, target, targets, session)
                    if session.cancel_requested():
                        terminal = ("cancel", None)
                    else:
                        session.assert_fleet_owner(fleet_run_id)
                        terminal = ("complete", None)
        except OperationCancelledError:
            terminal = ("cancel", None)
        except Exception as exc:
            terminal = ("failed", str(exc))
        self._terminalize(fleet_run_id, *terminal)

    def _execute_targets(
        self,
        fleet_run_id: str,
        action: OperationAction,
        target: OperationTarget | None,
        targets: list[RepositoryCatalogEntry],
        session: ExecutionSession,
    ) -> None:
        parallel_safe = capability_for(action, target).descriptor.parallel_safe
        if not parallel_safe:
            for entry in targets:
                self._execute_one(fleet_run_id, action, target, entry, session)
            return
        errors: list[Exception] = []
        with ThreadPoolExecutor(max_workers=DEFAULT_FLEET_PARALLELISM) as pool:
            futures = [
                pool.submit(self._execute_one, fleet_run_id, action, target, entry, session)
                for entry in targets
            ]
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as exc:
                    errors.append(exc)
        if errors:
            raise errors[0]

    def _execute_one(
        self,
        fleet_run_id: str,
        action: OperationAction,
        target: OperationTarget | None,
        entry: RepositoryCatalogEntry,
        session: ExecutionSession,
    ) -> None:
        if session.cancel_requested():
            raise OperationCancelledError("Fleet run cancellation requested")
        self._journal.start_repository(fleet_run_id, entry.repository.repository_id)
        self._executor.run_fleet(
            entry.repository.path,
            action,
            fleet_run_id=fleet_run_id,
            target=target,
            session=session,
            cancel_requested=session.cancel_requested,
        )

    def _terminalize(self, fleet_run_id: str, kind: str, error: str | None) -> None:
        if kind == "complete":
            self._journal.complete_run(fleet_run_id)
            return
        detail = self.get(fleet_run_id)
        if kind == "cancel" or detail.run.status is FleetRunStatus.CANCELLING:
            if not detail.run.status.terminal:
                self._journal.cancel_run(fleet_run_id)
            return
        if not detail.run.status.terminal:
            self._journal.fail_run(fleet_run_id, error or "Fleet execution failed")

    def _finish_cancel_request_after_lease_loss(self, fleet_run_id: str) -> FleetRunState:
        detail = self.get(fleet_run_id)
        if detail.run.status is FleetRunStatus.CANCELLED:
            return detail.run
        if detail.run.status is FleetRunStatus.CANCELLING:
            try:
                return self._journal.cancel_run(fleet_run_id)
            except ValueError:
                return self._cancel_race_result(fleet_run_id)
        return self._cancel_race_result(fleet_run_id)

    def _cancel_race_result(self, fleet_run_id: str) -> FleetRunState:
        detail = self.get(fleet_run_id)
        if detail.run.status.cancel_request_satisfied:
            return detail.run
        if detail.run.status.terminal:
            raise ValueError(f"Fleet run is already terminal: {fleet_run_id}")
        raise RuntimeError(f"Fleet run cancellation did not reach a stable state: {fleet_run_id}")
