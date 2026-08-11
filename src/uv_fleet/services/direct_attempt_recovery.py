from __future__ import annotations

from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.reconciliation import RepositoryReconciler
from uv_fleet.core.vocabulary import EffectAttemptStatus


class DirectOperationAttemptRecovery:
    """Reconcile direct pre-effect claims against Journal facts and repository evidence."""

    def __init__(
        self,
        attempts: DirectOperationAttemptStore,
        journal: Journal,
        reconciler: RepositoryReconciler | None = None,
    ) -> None:
        self._attempts = attempts
        self._journal = journal
        self._reconciler = reconciler or RepositoryReconciler(journal)

    def recover(self) -> None:
        for attempt in self._attempts.recovery_candidates():
            if self._journal.operation(attempt.operation_id) is not None:
                self._attempts.complete(attempt.operation_id)
                continue
            if attempt.status is EffectAttemptStatus.CLAIMED:
                self._attempts.confirm_not_applied(
                    attempt.operation_id,
                    note="Application ended before the durable effect-start boundary",
                )
                continue
            if attempt.status is EffectAttemptStatus.EFFECT_STARTED:
                attempt = self._attempts.mark_unknown(
                    attempt.operation_id,
                    note="Application ended after the effect-start boundary but before a canonical operation report was committed",
                )
            self.reconcile(attempt.operation_id)

    def reconcile(self, operation_id: str) -> DirectOperationAttempt:
        claimed = self._attempts.begin_reconciliation(operation_id)
        result = self._reconciler.reconcile(
            claimed.repository_path,
            claimed.operation_id,
            safety=claimed.safety,
            baseline=claimed.baseline,
        )
        return self._attempts.finish_reconciliation(
            operation_id,
            result,
            expected_revision=claimed.record_version,
        )
