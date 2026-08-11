from __future__ import annotations

from collections import Counter

from uv_fleet.core.errors import JournalCorruption
from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.core.models.recovery import InvariantAudit, InvariantFinding, InvariantSeverity, RepairAction, RepairPlan
from uv_fleet.core.vocabulary import EffectAttemptStatus
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.durable_revision import read_durable_revision
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.execution.lease_contract import ExecutionTransaction
from uv_fleet.runtime.journal import Journal, JournalReadView
from uv_fleet.runtime.safety_cut import RuntimeSafetyCut
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore


class SystemInvariantAuditor:
    """Classify one transactionally consistent durable safety cut.

    The auditor deliberately does not reconstruct a stable snapshot from multiple
    store transactions.  Every fact used by one audit comes from one SQLite read
    transaction, so proof provenance has exactly one durable revision.
    """

    def __init__(
        self,
        database: LocalDatabase,
        journal: Journal,
        execution: ExecutionCoordinator,
        direct_attempts: DirectOperationAttemptStore,
        workflows: WorkflowExecutionStore,
    ) -> None:
        self._database = database
        self._journal = journal
        self._execution = execution
        self._attempts = direct_attempts
        self._workflows = workflows

    def current_durable_revision(self) -> int:
        return self._database.durable_revision()

    def read_cut(self) -> RuntimeSafetyCut:
        """Read every safety-relevant durable fact from one SQLite transaction."""
        with self._database.transaction() as connection:
            return self.read_cut_in(connection)

    def read_cut_in(self, connection: ExecutionTransaction) -> RuntimeSafetyCut:
        """Read safety evidence from a caller-owned transaction without opening another cut."""
        durable_revision = read_durable_revision(connection)
        try:
            journal = self._journal.read_view_from_connection(connection)
            journal_error = None
        except JournalCorruption as exc:
            journal = None
            journal_error = str(exc)
        return RuntimeSafetyCut(
            durable_revision=durable_revision,
            journal=journal,
            journal_error=journal_error,
            active_lease=self._execution.active_lease_in(connection),
            direct_attempts=tuple(self._attempts.all_in(connection)),
            active_workflows=tuple(self._workflows.active_in(connection)),
        )

    def audit(self, cut: RuntimeSafetyCut | None = None) -> InvariantAudit:
        cut = cut or self.read_cut()
        if cut.journal is None:
            return InvariantAudit(
                durable_revision=cut.durable_revision,
                findings=[InvariantFinding(
                    code="JOURNAL_INTEGRITY_FAILED",
                    severity=InvariantSeverity.ERROR,
                    message=cut.journal_error or "Journal integrity validation failed",
                )],
            )
        findings: list[InvariantFinding] = []
        findings.extend(self._execution_findings(cut))
        findings.extend(self._attempt_findings(cut))
        findings.extend(self._workflow_findings(cut))
        return InvariantAudit(
            durable_revision=cut.durable_revision,
            journal_revision=cut.journal.revision,
            findings=findings,
        )

    def repair_plan(self, audit: InvariantAudit) -> RepairPlan:
        """Derive operator actions from an existing audit; never observe durable state again."""
        actions = [action for finding in audit.findings if (action := _repair_action(finding)) is not None]
        return RepairPlan(findings=list(audit.findings), actions=actions)

    @staticmethod
    def unresolved_attempts(cut: RuntimeSafetyCut) -> list[DirectOperationAttempt]:
        return [attempt for attempt in cut.direct_attempts if attempt.quarantines_repository]

    def _execution_findings(self, cut: RuntimeSafetyCut) -> list[InvariantFinding]:
        assert cut.journal is not None
        findings: list[InvariantFinding] = []
        active_run = cut.journal.active_run()
        lease = cut.active_lease
        if lease is not None and lease.kind == "FLEET":
            detail = cut.journal.run_detail(lease.fleet_run_id or "")
            if detail is None:
                findings.append(InvariantFinding(
                    code="LEASE_WITHOUT_FLEET_RUN", severity=InvariantSeverity.ERROR,
                    message=f"Execution lease references unknown FleetRun {lease.fleet_run_id}",
                    repair_kind="inspect-lease", repair_target=lease.fleet_run_id or lease.token,
                ))
            elif detail.run.status.terminal:
                findings.append(InvariantFinding(
                    code="TERMINAL_RUN_HAS_ACTIVE_LEASE", severity=InvariantSeverity.ERROR,
                    message=f"Terminal FleetRun {detail.run.fleet_run_id} still owns an active execution lease",
                    repair_kind="inspect-lease", repair_target=detail.run.fleet_run_id,
                ))
        if active_run is not None and not (
            lease is not None
            and lease.kind == "FLEET"
            and lease.fleet_run_id == active_run.fleet_run_id
        ):
            findings.append(InvariantFinding(
                code="ACTIVE_RUN_WITHOUT_LEASE", severity=InvariantSeverity.ERROR,
                message=f"Active FleetRun {active_run.fleet_run_id} has no active execution lease",
                repair_kind="restart-recovery", repair_target=active_run.fleet_run_id,
            ))
        return findings

    @staticmethod
    def _attempt_findings(cut: RuntimeSafetyCut) -> list[InvariantFinding]:
        assert cut.journal is not None
        findings: list[InvariantFinding] = []
        for attempt in cut.direct_attempts:
            report = cut.journal.operation(attempt.operation_id)
            if attempt.status is EffectAttemptStatus.COMPLETED and report is None:
                findings.append(InvariantFinding(
                    code="COMPLETED_ATTEMPT_WITHOUT_REPORT", severity=InvariantSeverity.ERROR,
                    message=f"Direct attempt {attempt.operation_id} is completed without a Journal report",
                ))
            if attempt.status in {EffectAttemptStatus.CLAIMED, EffectAttemptStatus.EFFECT_STARTED, EffectAttemptStatus.RECONCILING}:
                findings.append(InvariantFinding(
                    code="UNFINISHED_DIRECT_ATTEMPT", severity=InvariantSeverity.ERROR,
                    message=f"Direct attempt {attempt.operation_id} is still {attempt.status.value}",
                    repair_kind="reconcile-direct-attempt", repair_target=attempt.operation_id,
                ))
            if attempt.quarantines_repository:
                findings.append(InvariantFinding(
                    code="DIRECT_EFFECT_QUARANTINED", severity=InvariantSeverity.WARNING,
                    message=f"Repository {attempt.repository_id} remains quarantined by direct attempt {attempt.operation_id} ({attempt.status.value})",
                    repair_kind="inspect-repository", repair_target=attempt.operation_id,
                ))
            if attempt.reconciliation is not None and attempt.reconciliation.retry_safe != attempt.retry_safe:
                findings.append(InvariantFinding(
                    code="RECONCILIATION_RETRY_STATE_MISMATCH", severity=InvariantSeverity.ERROR,
                    message=f"Direct attempt {attempt.operation_id} retry state disagrees with reconciliation evidence",
                ))
        return findings

    @staticmethod
    def _workflow_findings(cut: RuntimeSafetyCut) -> list[InvariantFinding]:
        counts = Counter(item.workflow_id for item in cut.active_workflows)
        return [
            InvariantFinding(
                code="MULTIPLE_ACTIVE_WORKFLOW_EXECUTIONS", severity=InvariantSeverity.ERROR,
                message=f"Workflow {workflow_id} has {count} active executions",
            )
            for workflow_id, count in counts.items() if count > 1
        ]


def _repair_action(finding: InvariantFinding) -> RepairAction | None:
    if finding.repair_kind == "reconcile-direct-attempt" and finding.repair_target:
        return RepairAction(
            action="reconcile-direct-attempt", target=finding.repair_target,
            destructive=False, requires_confirmation=False,
            explanation="Re-run evidence classification; do not replay the external operation",
        )
    if finding.repair_kind == "inspect-repository" and finding.repair_target:
        return RepairAction(
            action="inspect-repository", target=finding.repair_target,
            destructive=False, requires_confirmation=True,
            explanation="No automatic repair is safe for partial/indeterminate external effects",
        )
    if finding.repair_kind == "restart-recovery" and finding.repair_target:
        return RepairAction(
            action="restart-recovery", target=finding.repair_target,
            destructive=False, requires_confirmation=False,
            explanation="Run the canonical startup reconciliation path; do not replay repository effects directly",
        )
    if finding.repair_kind == "inspect-lease" and finding.repair_target:
        return RepairAction(
            action="inspect-lease", target=finding.repair_target,
            destructive=False, requires_confirmation=True,
            explanation="An apparently live lease is never force-released automatically",
        )
    return None
