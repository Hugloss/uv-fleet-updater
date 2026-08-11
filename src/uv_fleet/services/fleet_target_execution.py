from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.policy import DEFAULT_FLEET_PARALLELISM
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.engine.git import fingerprint
from uv_fleet.runtime.execution import ExecutionSession
from uv_fleet.runtime.fault_injection import FaultInjector, FaultPoint, NoFaultInjector
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.repository_effect_fence import RepositoryEffectFence


class FleetTargetExecution:
    """Execute one captured Fleet target set; owns repository-level parallelism only."""

    def __init__(
        self,
        executor: CapabilityExecutor,
        journal: Journal,
        *,
        effect_fence: RepositoryEffectFence | None = None,
        faults: FaultInjector | None = None,
    ) -> None:
        self._executor = executor
        self._journal = journal
        self._effect_fence = effect_fence or RepositoryEffectFence()
        self._faults = faults or NoFaultInjector()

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
        baseline = fingerprint(entry.repository.path, session.cancel_requested)
        operation_id = self._journal.claim_repository(
            fleet_run_id,
            entry.repository.repository_id,
            baseline=baseline,
        )
        self._faults.hit(FaultPoint.AFTER_REPOSITORY_CLAIMED)
        self._effect_fence.verify(entry.repository.path, baseline, session.cancel_requested)
        self._journal.start_repository_effect(
            fleet_run_id,
            entry.repository.repository_id,
            operation_id,
        )
        self._faults.hit(FaultPoint.AFTER_REPOSITORY_EFFECT_STARTED)
        self._executor.run_fleet(
            entry.repository.path,
            action,
            fleet_run_id=fleet_run_id,
            operation_id=operation_id,
            target=target,
            session=session,
            cancel_requested=session.cancel_requested,
        )
