from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.policy import DEFAULT_FLEET_PARALLELISM
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.runtime.execution import ExecutionSession
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.capability_executor import CapabilityExecutor


class FleetTargetExecution:
    """Execute one captured Fleet target set; owns repository-level parallelism only."""

    def __init__(self, executor: CapabilityExecutor, journal: Journal) -> None:
        self._executor = executor
        self._journal = journal

    def execute(
        self,
        fleet_run_id: str,
        action: OperationAction,
        target: OperationTarget | None,
        targets: list[RepositoryCatalogEntry],
        session: ExecutionSession,
        *,
        parallel_safe: bool,
    ) -> None:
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
