from __future__ import annotations

from collections import Counter

from uv_fleet.core.errors import JournalCorruption
from uv_fleet.core.models.recovery import InvariantAudit, InvariantFinding, InvariantSeverity, RepairAction, RepairPlan
from uv_fleet.core.vocabulary import DirectAttemptStatus
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal, JournalReadView
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore


class SystemInvariantAuditor:
    """Read-only auditor for cross-table/runtime invariants that normal projections cannot express."""

    def __init__(
        self,
        database: LocalDatabase,
        journal: Journal,
        execution: ExecutionCoordinator,
        direct_attempts: DirectOperationAttemptStore,
        workflows: WorkflowExecutionStore,
        *,
        max_snapshot_attempts: int = 3,
    ) -> None:
        self._database = database
        self._journal = journal
        self._execution = execution
        self._attempts = direct_attempts
        self._workflows = workflows
        self._max_snapshot_attempts = max_snapshot_attempts

    def current_state_revision(self) -> int:
        return self._database.state_revision()

    def audit(self) -> InvariantAudit:
        last_revision = self.current_state_revision()
        last_journal_revision: int | None = None
        for _ in range(self._max_snapshot_attempts):
            before_revision = self.current_state_revision()
            audit = self._audit_once(before_revision)
            after_revision = self.current_state_revision()
            last_revision = after_revision
            last_journal_revision = audit.journal_revision
            if before_revision == after_revision:
                return audit.model_copy(update={"state_revision": after_revision})
        return InvariantAudit(
            state_revision=last_revision,
            journal_revision=last_journal_revision,
            findings=[InvariantFinding(
                code="SAFETY_PROOF_UNSTABLE",
                severity=InvariantSeverity.ERROR,
                message=(
                    "Durable state changed while invariants were being audited; "
                    "mutation admission remains blocked until one stable revision can be proved"
                ),
            )],
        )

    def _audit_once(self, state_revision: int) -> InvariantAudit:
        try:
            view = self._journal.read_view()
        except JournalCorruption as exc:
            return InvariantAudit(
                state_revision=state_revision,
                findings=[InvariantFinding(
                    code="JOURNAL_INTEGRITY_FAILED",
                    severity=InvariantSeverity.ERROR,
                    message=str(exc),
                )],
            )
        findings: list[InvariantFinding] = []
        findings.extend(self._execution_findings(view))
        findings.extend(self._attempt_findings(view))
        findings.extend(self._workflow_findings())
        return InvariantAudit(
            state_revision=state_revision,
            journal_revision=view.revision,
            findings=findings,
        )

    def repair_plan(self) -> RepairPlan:
        audit = self.audit()
        actions = [action for finding in audit.findings if (action := _repair_action(finding)) is not None]
        return RepairPlan(findings=audit.findings, actions=actions)

    def _execution_findings(self, view: JournalReadView) -> list[InvariantFinding]:
        findings: list[InvariantFinding] = []
        active_run = view.active_run()
        lease = self._execution.active_lease()
        if lease is not None and lease.kind == "FLEET":
            detail = view.run_detail(lease.fleet_run_id or "")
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
        if active_run is not None and not self._execution.has_active_fleet(active_run.fleet_run_id):
            findings.append(InvariantFinding(
                code="ACTIVE_RUN_WITHOUT_LEASE", severity=InvariantSeverity.ERROR,
                message=f"Active FleetRun {active_run.fleet_run_id} has no active execution lease",
                repair_kind="restart-recovery", repair_target=active_run.fleet_run_id,
            ))
        return findings

    def _attempt_findings(self, view: JournalReadView) -> list[InvariantFinding]:
        findings: list[InvariantFinding] = []
        for attempt in self._attempts.all():
            report = view.operation(attempt.operation_id)
            if attempt.status is DirectAttemptStatus.COMPLETED and report is None:
                findings.append(InvariantFinding(
                    code="COMPLETED_ATTEMPT_WITHOUT_REPORT", severity=InvariantSeverity.ERROR,
                    message=f"Direct attempt {attempt.operation_id} is completed without a Journal report",
                ))
            if attempt.status in {DirectAttemptStatus.CLAIMED, DirectAttemptStatus.EFFECT_STARTED, DirectAttemptStatus.RECONCILING}:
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

    def _workflow_findings(self) -> list[InvariantFinding]:
        counts = Counter(item.workflow_id for item in self._workflows.active())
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
