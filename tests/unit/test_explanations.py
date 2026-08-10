from pathlib import Path

from uv_fleet.core.models.enums import FleetScope, ReadinessState, RiskLevel, Verdict
from uv_fleet.core.models.explanation import AutoFixAction, OperationPhase, ReasonCode, reason_semantics
from uv_fleet.core.models.operation import (
    DependencyResult,
    GitResult,
    OperationAction,
    OperationReport,
    ReadinessChecks,
    ValidationResult,
)
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.projections import explain_guidance, explain_operation

REPOSITORY = RepositoryIdentity(name="repo", path=Path("/tmp/repo"))


def report(action: OperationAction, verdict: Verdict, reason_code: ReasonCode) -> OperationReport:
    return OperationReport(
        action=action,
        provenance=create_operation_provenance(REPOSITORY, fleet_run_id="fleet-test"),
        repository=REPOSITORY,
        repository_verdict=verdict,
        reason_code=reason_code,
    )


def test_guidance_marks_stale_readiness_as_auto_fixable() -> None:
    explanation = explain_guidance(FleetScope.INCLUDED, ReadinessState.STALE, None)

    assert explanation.reason_code is ReasonCode.READINESS_STALE
    assert explanation.can_auto_fix is True


def test_guidance_uses_current_init_reason_code() -> None:
    value = report(OperationAction.INIT, Verdict.MANUAL_ACTION_REQUIRED, ReasonCode.DIRTY_WORKTREE)
    value.readiness = ReadinessChecks(working_tree="DIRTY")

    explanation = explain_guidance(
        FleetScope.INCLUDED,
        ReadinessState.MANUAL_ACTION_REQUIRED,
        value,
    )

    assert explanation.reason_code is ReasonCode.DIRTY_WORKTREE
    assert explanation.evidence.git is not None
    assert explanation.evidence.git.branch is None
    assert explanation.evidence.git.branch_state.value == "NOT_CHECKED"


def test_current_guidance_does_not_substitute_historical_update_failure() -> None:
    value = report(OperationAction.UPDATE, Verdict.FAILED, ReasonCode.TESTS_FAILED)
    value.validation = ValidationResult(tests="FAILED")

    current = explain_guidance(FleetScope.INCLUDED, ReadinessState.STALE, None)
    historical = explain_operation(value)

    assert current.reason_code is ReasonCode.READINESS_STALE
    assert historical.reason_code is ReasonCode.TESTS_FAILED
    assert historical.evidence.validation is not None
    assert historical.evidence.validation.tests == "FAILED"


def test_operation_explanation_uses_typed_dependency_evidence() -> None:
    value = report(OperationAction.UPDATE, Verdict.UPDATED, ReasonCode.DEPENDENCIES_UPDATED)
    value.dependencies = DependencyResult(packages_changed=4, direct_changed=1, transitive_changed=3)
    value.git = GitResult(branch="main", default_branch="main", remote_state="UP_TO_DATE")

    explanation = explain_operation(value)

    assert explanation.reason_code is ReasonCode.DEPENDENCIES_UPDATED
    assert explanation.evidence.dependencies is not None
    assert explanation.evidence.dependencies.packages_changed == 4


def test_reason_code_semantics_are_canonical_domain_data() -> None:
    stale = reason_semantics(ReasonCode.READINESS_STALE)
    assert ReasonCode.READINESS_STALE.phase is OperationPhase.READY
    assert ReasonCode.READINESS_STALE.risk is RiskLevel.LOW
    assert ReasonCode.READINESS_STALE.auto_fix_action is AutoFixAction.INITIALIZE
    assert ReasonCode.READINESS_STALE.can_auto_fix is True
    assert stale.phase is ReasonCode.READINESS_STALE.phase

    failed = reason_semantics(ReasonCode.TESTS_FAILED)
    assert failed.phase is OperationPhase.TESTS
    assert failed.risk is RiskLevel.MEDIUM
    assert failed.auto_fix_action is None
