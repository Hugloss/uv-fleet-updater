from __future__ import annotations

from threading import Thread

from uv_fleet.core.identity import new_fleet_run_id
from uv_fleet.core.models.enums import FleetRunStatus, OperationAction
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.models.run import (
    FleetRunDetail,
    FleetRunEventBatch,
    FleetRunHistoryPage,
    FleetRunState,
)
from uv_fleet.core.ports.operation_runner import OperationCancelledError
from uv_fleet.runtime.execution import (
    ExecutionLease,
    ExecutionLeaseLostError,
    ExecutionLeaseManager,
)
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.fleet import FleetService


class FleetRunManager:
    """Own asynchronous fleet execution under one cross-process SQLite lease."""

    def __init__(
        self,
        fleet: FleetService,
        journal: Journal,
        leases: ExecutionLeaseManager,
    ) -> None:
        self._fleet = fleet
        self._journal = journal
        self._leases = leases

    def start(
        self,
        action: OperationAction,
        *,
        target: OperationTarget | None = None,
        repository_ids: set[str] | None = None,
    ) -> FleetRunState:
        fleet_run_id = new_fleet_run_id()
        lease = self._leases.acquire_fleet(fleet_run_id)
        try:
            targets = self._fleet.targets(action, target=target, repository_ids=repository_ids)
            self._journal.create_run(fleet_run_id, action, target)
            state = self._journal.capture_targets(
                fleet_run_id,
                [entry.repository for entry in targets],
            )
        except Exception:
            self._leases.release(lease)
            raise
        worker = Thread(
            target=self._execute,
            args=(fleet_run_id, action, target, targets, lease),
            name=f"uv-fleet-{action.value}-{fleet_run_id}",
            daemon=True,
        )
        worker.start()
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
            self._leases.request_cancel(fleet_run_id)
        except ExecutionLeaseLostError:
            return self._finish_cancel_request_after_lease_loss(fleet_run_id)
        return state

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

    def get(self, fleet_run_id: str) -> FleetRunDetail:
        detail = self._journal.read_view().run_detail(fleet_run_id)
        if detail is None:
            raise KeyError(f"Unknown fleet run: {fleet_run_id}")
        return detail

    def history(
        self,
        *,
        limit: int = 20,
        before_revision: int | None = None,
    ) -> FleetRunHistoryPage:
        return self._journal.read_view().run_history(
            limit=limit,
            before_revision=before_revision,
        )

    def events(self, fleet_run_id: str, after: int = 0) -> FleetRunEventBatch:
        return self._journal.run_events(fleet_run_id, after)

    def _execute(
        self,
        fleet_run_id: str,
        action: OperationAction,
        target: OperationTarget | None,
        targets: list[RepositoryCatalogEntry],
        lease: ExecutionLease,
    ) -> None:
        terminal: tuple[str, str | None] = ("failed", "Fleet execution ended unexpectedly")
        try:
            with self._leases.keep_alive(lease) as lease_lost:
                def cancel_requested() -> bool:
                    return lease_lost.is_set() or self._cancel_requested(lease)

                if cancel_requested():
                    terminal = ("cancel", None)
                else:
                    self._journal.start_run(fleet_run_id)
                    self._fleet.execute(
                        action,
                        fleet_run_id=fleet_run_id,
                        targets=targets,
                        target=target,
                        on_start=lambda repository: self._journal.start_repository(
                            fleet_run_id, repository.repository_id
                        ),
                        fleet_lease=lease,
                        cancel_requested=cancel_requested,
                    )
                    if cancel_requested():
                        terminal = ("cancel", None)
                    else:
                        self._leases.assert_fleet_owner(lease, fleet_run_id)
                        terminal = ("complete", None)
        except OperationCancelledError:
            terminal = ("cancel", None)
        except Exception as exc:
            terminal = ("failed", str(exc))
        finally:
            # Execution ownership ends before the terminal lifecycle fact is published.
            # A client observing COMPLETED/CANCELLED/FAILED can therefore immediately
            # start the next canonical action without a transient busy race.
            self._leases.release(lease)
        kind, error = terminal
        if kind == "complete":
            self._journal.complete_run(fleet_run_id)
        elif kind == "cancel":
            self._finish_cancel_or_fail(fleet_run_id)
        else:
            self._terminalize_failure(fleet_run_id, error or "Fleet execution failed")

    def _cancel_requested(self, lease: ExecutionLease) -> bool:
        try:
            return self._leases.cancellation_requested(lease)
        except ExecutionLeaseLostError:
            return True

    def _finish_cancel_or_fail(self, fleet_run_id: str) -> None:
        detail = self.get(fleet_run_id)
        if detail.run.status is FleetRunStatus.CANCELLING:
            self._journal.cancel_run(fleet_run_id)
        elif not detail.run.status.terminal:
            self._journal.fail_run(fleet_run_id, "Execution lease was lost")

    def _terminalize_failure(self, fleet_run_id: str, error: str) -> None:
        detail = self.get(fleet_run_id)
        if detail.run.status is FleetRunStatus.CANCELLING:
            self._journal.cancel_run(fleet_run_id)
        elif not detail.run.status.terminal:
            self._journal.fail_run(fleet_run_id, error)
