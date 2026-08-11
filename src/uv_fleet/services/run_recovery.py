from __future__ import annotations

from uv_fleet.core.capability_registry import resolve_capability_intent
from uv_fleet.core.models.run import FleetRunFailure
from uv_fleet.core.run_projection import open_repository_attempts
from uv_fleet.core.vocabulary import FleetRunStatus, FleetRunTerminalIntent, ReconciliationOutcome
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.reconciliation import RepositoryReconciler


class FleetRunRecovery:
    """Reconcile one interrupted FleetRun without automatically replaying uncertain effects."""

    def __init__(
        self,
        journal: Journal,
        execution: ExecutionCoordinator,
        reconciler: RepositoryReconciler | None = None,
    ) -> None:
        self._journal = journal
        self._execution = execution
        self._reconciler = reconciler or RepositoryReconciler(journal)

    def recover(self) -> None:
        active = self._journal.active_run()
        if active is None:
            return
        if self._execution.has_active_fleet(active.fleet_run_id):
            return
        if active.status is FleetRunStatus.CANCELLING:
            self._journal.terminalize_run(active.fleet_run_id, FleetRunTerminalIntent.CANCEL)
            return

        events = self._journal.run_events(active.fleet_run_id).events
        attempts = open_repository_attempts(events)
        if attempts:
            target_paths = {item.repository_id: item.path for item in active.targets}
            safety = resolve_capability_intent(active.action, active.target).definition.safety
            reconciled = [
                attempt.model_copy(
                    update={
                        "reconciliation": self._reconciler.reconcile(
                            target_paths[attempt.repository_id],
                            attempt.operation_id,
                            safety=safety,
                            baseline=attempt.baseline,
                        )
                    }
                )
                for attempt in attempts
            ]
            outcomes = {item.reconciliation.outcome for item in reconciled if item.reconciliation}
            if outcomes == {ReconciliationOutcome.CONFIRMED_NOT_APPLIED} and active.progress.completed == 0:
                failure = FleetRunFailure.confirmed_not_applied(reconciled)
            else:
                failure = FleetRunFailure.uncertain_repository_effects(reconciled)
            self._journal.terminalize_run(
                active.fleet_run_id,
                FleetRunTerminalIntent.FAIL,
                failure,
            )
            return

        if active.progress.completed == active.progress.total:
            self._journal.terminalize_run(
                active.fleet_run_id,
                FleetRunTerminalIntent.COMPLETE,
            )
            return

        if active.progress.completed > 0:
            failure = FleetRunFailure.partial_recovery(
                completed=active.progress.completed,
                total=active.progress.total,
            )
        else:
            failure = FleetRunFailure.recovery(
                "Application restarted before any repository operation durably completed"
            )
        self._journal.terminalize_run(
            active.fleet_run_id,
            FleetRunTerminalIntent.FAIL,
            failure,
        )
