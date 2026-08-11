from __future__ import annotations

from tests.factories.runtime_safety import proven_runtime_safety

from pathlib import Path

import pytest

from tests.factories.repository_state import baseline_for
from tests.factories.operation_reports import make_operation_report
from uv_fleet.core.errors import DirectEffectQuarantined, StateConflict
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.ports.capability_adapter import CapabilityExecutionRequest
from uv_fleet.core.vocabulary import (
    CommandSafety,
    EffectAttemptStatus,
    OperationAction,
    ReconciliationOutcome,
)
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.fault_injection import FaultPoint, RaisingFaultInjector
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.durable_revision import read_durable_revision
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.direct_attempt_recovery import DirectOperationAttemptRecovery
from uv_fleet.services.invariant_auditor import SystemInvariantAuditor
from uv_fleet.services.reconciliation import RepositoryReconciler


class _FixedResolver:
    def __init__(self, adapter: object) -> None:
        self._adapter = adapter

    def resolve(self, _capability):
        return self._adapter


class _SuccessfulAdapter:
    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
        report = make_operation_report(
            request.repository,
            request.action,
            fleet_run_id=request.fleet_run_id,
            operation_id=request.operation_id,
        )
        return OperationExecution(returncode=0, stdout="", stderr="", report=report)


def _repository(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / "pyproject.toml").write_text("[project]\nname='fixture'\n", encoding="utf-8")
    return repository


def test_unchanged_worktree_attempt_is_confirmed_safe_to_retry(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    journal = Journal(database)
    repository = _repository(tmp_path)
    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    attempts.mark_unknown(attempt.operation_id, note="process ended")

    recovered = DirectOperationAttemptRecovery(attempts, journal).reconcile(attempt.operation_id)

    assert recovered.status is EffectAttemptStatus.CONFIRMED_NOT_APPLIED
    assert recovered.reconciliation is not None
    assert recovered.reconciliation.outcome is ReconciliationOutcome.CONFIRMED_NOT_APPLIED
    assert recovered.retry_safe
    replacement = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    assert replacement.status is EffectAttemptStatus.CLAIMED


def test_changed_worktree_attempt_remains_quarantined(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    journal = Journal(database)
    repository = _repository(tmp_path)
    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    attempts.mark_unknown(attempt.operation_id, note="process ended")
    (repository / "pyproject.toml").write_text("[project]\nname='changed'\n", encoding="utf-8")

    recovered = DirectOperationAttemptRecovery(attempts, journal).reconcile(attempt.operation_id)

    assert recovered.status is EffectAttemptStatus.PARTIALLY_APPLIED
    assert recovered.reconciliation is not None
    assert recovered.reconciliation.outcome is ReconciliationOutcome.PARTIALLY_APPLIED
    assert not recovered.retry_safe
    with pytest.raises(DirectEffectQuarantined):
        attempts.begin(
            repository,
            OperationAction.UPDATE,
            target=None,
            safety=CommandSafety.WORKTREE_MUTATION,
            baseline=baseline_for(repository),
        )


def test_environment_mutation_is_indeterminate_without_canonical_report(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    repository = _repository(tmp_path)

    result = RepositoryReconciler(journal).reconcile(
        repository,
        "op-environment",
        safety=CommandSafety.ENVIRONMENT_MUTATION,
        baseline=baseline_for(repository),
    )

    assert result.outcome is ReconciliationOutcome.INDETERMINATE
    assert not result.retry_safe


def test_reconciliation_compare_and_set_rejects_stale_writer(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    journal = Journal(database)
    repository = _repository(tmp_path)
    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    attempts.mark_unknown(attempt.operation_id, note="process ended")
    claimed = attempts.begin_reconciliation(attempt.operation_id)
    result = RepositoryReconciler(journal).reconcile(
        repository,
        attempt.operation_id,
        safety=attempt.safety,
        baseline=attempt.baseline,
    )
    attempts.finish_reconciliation(attempt.operation_id, result, expected_revision=claimed.record_version)

    with pytest.raises(StateConflict):
        attempts.finish_reconciliation(attempt.operation_id, result, expected_revision=claimed.record_version)


def test_invariant_auditor_is_read_only_and_plans_inspection_for_uncertain_effect(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    workflows = WorkflowExecutionStore(database)
    repository = _repository(tmp_path)
    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    attempts.mark_unknown(attempt.operation_id, note="process ended")
    (repository / "pyproject.toml").write_text("[project]\nname='changed'\n", encoding="utf-8")
    DirectOperationAttemptRecovery(attempts, journal).reconcile(attempt.operation_id)
    auditor = SystemInvariantAuditor(database, journal, execution, attempts, workflows)

    with database.transaction() as connection:
        before = read_durable_revision(connection)
    audit = auditor.audit()
    plan = auditor.repair_plan(audit)
    with database.transaction() as connection:
        after = read_durable_revision(connection)

    assert before == after
    assert any(item.code == "DIRECT_EFFECT_QUARANTINED" for item in audit.findings)
    actions = [item for item in plan.actions if item.target == attempt.operation_id]
    assert actions and actions[0].action == "inspect-repository"
    assert actions[0].requires_confirmation
    assert not actions[0].destructive


def test_fault_after_direct_attempt_claim_is_reconciled_without_replay(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    repository = _repository(tmp_path)
    executor = CapabilityExecutor(
        journal,
        execution,
        _FixedResolver(_SuccessfulAdapter()),
        direct_attempts=attempts,
        runtime_safety=proven_runtime_safety(database),
        faults=RaisingFaultInjector({FaultPoint.AFTER_DIRECT_ATTEMPT_CLAIM}),
    )

    with pytest.raises(RuntimeError, match="AFTER_DIRECT_ATTEMPT_CLAIM"):
        executor.run_direct(repository, OperationAction.UPDATE)

    assert len(attempts.claimed()) == 1
    DirectOperationAttemptRecovery(attempts, journal).recover()
    recovered = attempts.all()[0]
    assert recovered.status is EffectAttemptStatus.CONFIRMED_NOT_APPLIED
    assert journal.operation(recovered.operation_id) is None


def test_fault_after_operation_commit_self_heals_from_journal(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    repository = _repository(tmp_path)
    executor = CapabilityExecutor(
        journal,
        execution,
        _FixedResolver(_SuccessfulAdapter()),
        direct_attempts=attempts,
        runtime_safety=proven_runtime_safety(database),
        faults=RaisingFaultInjector({FaultPoint.AFTER_OPERATION_COMMIT}),
    )

    with pytest.raises(RuntimeError, match="AFTER_OPERATION_COMMIT"):
        executor.run_direct(repository, OperationAction.UPDATE)

    attempt = attempts.all()[0]
    assert journal.operation(attempt.operation_id) is not None
    DirectOperationAttemptRecovery(attempts, journal).recover()
    assert attempts.get(attempt.operation_id).status is EffectAttemptStatus.COMPLETED


def test_reconciler_covers_canonical_report_and_read_only(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    repository = _repository(tmp_path)
    applied_id = "op-applied"
    journal.commit_operation(
        make_operation_report(
            repository,
            OperationAction.UPDATE,
            fleet_run_id=None,
            operation_id=applied_id,
        )
    )
    reconciler = RepositoryReconciler(journal)

    applied = reconciler.reconcile(
        repository,
        applied_id,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    read_only = reconciler.reconcile(
        repository,
        "op-read-only",
        safety=CommandSafety.READ_ONLY,
        baseline=baseline_for(repository),
    )
    assert applied.outcome is ReconciliationOutcome.CONFIRMED_APPLIED
    assert applied.journal_report_present
    assert read_only.outcome is ReconciliationOutcome.CONFIRMED_NOT_APPLIED


def test_auditor_healthy_and_started_attempt_repair_plan(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    workflows = WorkflowExecutionStore(database)
    auditor = SystemInvariantAuditor(database, journal, execution, attempts, workflows)
    audit = auditor.audit()
    assert audit.healthy
    assert auditor.repair_plan(audit).actions == []

    repository = _repository(tmp_path)
    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    audit = auditor.audit()
    plan = auditor.repair_plan(audit)
    action = next(item for item in plan.actions if item.target == attempt.operation_id)
    assert action.action == "reconcile-direct-attempt"
    assert not action.requires_confirmation


def test_invariant_auditor_covers_execution_and_repair_plan_branches(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from uv_fleet.core.models.recovery import InvariantFinding, InvariantSeverity
    from uv_fleet.core.vocabulary import FleetRunStatus
    from uv_fleet.services.invariant_auditor import _repair_action
    from uv_fleet.runtime.safety_cut import RuntimeSafetyCut

    class FakeExecution:
        def __init__(self, lease, active: bool = False) -> None:
            self.lease = lease
            self.active = active

        def active_lease(self):
            return self.lease

        def has_active_fleet(self, _fleet_run_id: str) -> bool:
            return self.active

    class FakeView:
        def __init__(self, active_run=None, detail=None) -> None:
            self._active_run = active_run
            self._detail = detail

        def active_run(self):
            return self._active_run

        def run_detail(self, _fleet_run_id: str):
            return self._detail

    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    workflows = WorkflowExecutionStore(database)

    missing_lease = SimpleNamespace(kind="FLEET", fleet_run_id="fleet-missing", token="lease-1")
    auditor = SystemInvariantAuditor(database, journal, FakeExecution(missing_lease), attempts, workflows)  # type: ignore[arg-type]
    missing = auditor._execution_findings(RuntimeSafetyCut(
        durable_revision=0, journal=FakeView(), journal_error=None, active_lease=missing_lease,
        direct_attempts=(), active_workflows=(),
    ))  # type: ignore[arg-type]
    assert [item.code for item in missing] == ["LEASE_WITHOUT_FLEET_RUN"]

    terminal = SimpleNamespace(run=SimpleNamespace(status=FleetRunStatus.COMPLETED, fleet_run_id="fleet-terminal"))
    terminal_lease = SimpleNamespace(kind="FLEET", fleet_run_id="fleet-terminal", token="lease-2")
    auditor = SystemInvariantAuditor(database, journal, FakeExecution(terminal_lease), attempts, workflows)  # type: ignore[arg-type]
    assert auditor._execution_findings(RuntimeSafetyCut(
        durable_revision=0, journal=FakeView(detail=terminal), journal_error=None, active_lease=terminal_lease,
        direct_attempts=(), active_workflows=(),
    ))[0].code == "TERMINAL_RUN_HAS_ACTIVE_LEASE"  # type: ignore[arg-type]

    active = SimpleNamespace(fleet_run_id="fleet-active")
    auditor = SystemInvariantAuditor(database, journal, FakeExecution(None, active=False), attempts, workflows)  # type: ignore[arg-type]
    assert auditor._execution_findings(RuntimeSafetyCut(
        durable_revision=0, journal=FakeView(active_run=active), journal_error=None, active_lease=None,
        direct_attempts=(), active_workflows=(),
    ))[0].code == "ACTIVE_RUN_WITHOUT_LEASE"  # type: ignore[arg-type]

    cases = {
        "reconcile-direct-attempt": (False, False),
        "inspect-repository": (False, True),
        "restart-recovery": (False, False),
        "inspect-lease": (False, True),
    }
    for kind, (destructive, confirmation) in cases.items():
        action = _repair_action(InvariantFinding(
            code="TEST", severity=InvariantSeverity.ERROR, message="test",
            repair_kind=kind, repair_target="target",
        ))
        assert action is not None
        assert action.destructive is destructive
        assert action.requires_confirmation is confirmation
    assert _repair_action(InvariantFinding(
        code="NONE", severity=InvariantSeverity.INFO, message="none"
    )) is None


def test_completed_direct_attempt_without_report_is_an_invariant_failure(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    workflows = WorkflowExecutionStore(database)
    repository = _repository(tmp_path)
    attempt = attempts.begin(
        repository,
        OperationAction.PLAN,
        target=None,
        safety=CommandSafety.READ_ONLY,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    attempts.complete(attempt.operation_id)

    audit = SystemInvariantAuditor(database, journal, execution, attempts, workflows).audit()

    assert any(item.code == "COMPLETED_ATTEMPT_WITHOUT_REPORT" for item in audit.findings)


def test_recovery_cli_renders_invariant_and_reconciliation_results(tmp_path: Path, capsys) -> None:
    from argparse import Namespace
    from types import SimpleNamespace

    from uv_fleet.cli_runtime_recovery import run_recovery_command
    from uv_fleet.core.models.recovery import InvariantAudit, InvariantFinding, InvariantSeverity, RepairAction, RepairPlan
    from uv_fleet.core.models.recovery_status import RecoveryStatus
    from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof
    from uv_fleet.core.vocabulary import RuntimeSafetyStatus

    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    journal = Journal(database)
    repository = _repository(tmp_path)
    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    attempts.mark_unknown(attempt.operation_id, note="process ended")
    direct_recovery = DirectOperationAttemptRecovery(attempts, journal)
    recovered = direct_recovery.reconcile(attempt.operation_id)
    runtime = SimpleNamespace(recovery=SimpleNamespace(reconcile=lambda _operation_id: recovered))
    assert run_recovery_command(runtime, Namespace(command="dev", dev_command="reconcile-attempt", operation_id=attempt.operation_id)) == 0
    assert "CONFIRMED_NOT_APPLIED" in capsys.readouterr().out

    finding = InvariantFinding(
        code="TEST_FINDING", severity=InvariantSeverity.ERROR, message="needs inspection",
        repair_kind="inspect-repository", repair_target="op-test",
    )
    status = RecoveryStatus(
        unresolved_direct_attempts=[],
        invariants=InvariantAudit(durable_revision=0, findings=[finding]),
        repair_plan=RepairPlan(
            findings=[finding],
            actions=[RepairAction(
                action="inspect-repository", target="op-test", destructive=False,
                requires_confirmation=True, explanation="Inspect repository evidence",
            )],
        ),
        runtime_safety=RuntimeSafetyProof(
            status=RuntimeSafetyStatus.DEGRADED, findings=[finding]
        ),
    )
    runtime = SimpleNamespace(recovery=SimpleNamespace(status=lambda: status))
    assert run_recovery_command(runtime, Namespace(command="dev", dev_command="invariants", invariant_action="check")) == 2
    assert "TEST_FINDING" in capsys.readouterr().out
    assert run_recovery_command(runtime, Namespace(command="dev", dev_command="invariants", invariant_action="repair-plan")) == 2
    assert "inspect-repository" in capsys.readouterr().out
