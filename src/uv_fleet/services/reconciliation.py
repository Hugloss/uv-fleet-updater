from __future__ import annotations

from pathlib import Path

from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.models.reconciliation import RepositoryReconciliation
from uv_fleet.core.vocabulary import CommandSafety, ReconciliationOutcome
from uv_fleet.engine.git import fingerprint
from uv_fleet.runtime.journal import Journal


class RepositoryReconciler:
    """Classify uncertain external effects from durable intent plus repository evidence."""

    def __init__(self, journal: Journal) -> None:
        self._journal = journal

    def reconcile(
        self,
        repository: Path,
        operation_id: str,
        *,
        safety: CommandSafety,
        baseline: RepositoryStateFingerprint,
    ) -> RepositoryReconciliation:
        report = self._journal.operation(operation_id)
        current = fingerprint(repository)
        if report is not None:
            return RepositoryReconciliation(
                outcome=ReconciliationOutcome.CONFIRMED_APPLIED,
                reason="Canonical Journal report is present for the claimed operation identity",
                baseline=baseline,
                current=current,
                journal_report_present=True,
            )
        if safety is CommandSafety.READ_ONLY:
            return RepositoryReconciliation(
                outcome=ReconciliationOutcome.CONFIRMED_NOT_APPLIED,
                reason="Read-only capability has no repository mutation to replay",
                baseline=baseline,
                current=current,
            )
        if safety is CommandSafety.ENVIRONMENT_MUTATION:
            return RepositoryReconciliation(
                outcome=ReconciliationOutcome.INDETERMINATE,
                reason=(
                    "Repository files cannot prove whether an environment-only mutation completed; "
                    "automatic replay remains blocked"
                ),
                baseline=baseline,
                current=current,
            )
        if current.state_id == baseline.state_id:
            return RepositoryReconciliation(
                outcome=ReconciliationOutcome.CONFIRMED_NOT_APPLIED,
                reason="Repository fingerprint is unchanged from the durable pre-effect baseline",
                baseline=baseline,
                current=current,
            )
        return RepositoryReconciliation(
            outcome=ReconciliationOutcome.PARTIALLY_APPLIED,
            reason=(
                "Repository differs from the pre-effect baseline but no canonical operation report exists; "
                "some external effects may have been applied"
            ),
            baseline=baseline,
            current=current,
        )
