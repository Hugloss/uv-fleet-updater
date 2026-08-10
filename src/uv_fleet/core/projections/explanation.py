from __future__ import annotations

from uv_fleet.core.vocabulary import (
    AuditState, CheckState, FleetScope, InvariantState, ReadinessCheckState,
    ReadinessState, ResultFreshness, ResolutionState, SafeGitPreparationState,
    ValidationState, WorktreeState,
)
from uv_fleet.core.models.explanation import (
    DependencyEvidence, DiagnosticEvidence, ExplanationEvidence, GitEvidence,
    ReasonCode, RepositoryExplanation, SystemActionCode, ValidationEvidence, reason_semantics,
)
from uv_fleet.core.models.fleet import OperationState
from uv_fleet.core.models.operation import OperationReport


def explain_guidance(
    scope: FleetScope,
    readiness: ReadinessState,
    init_report: OperationReport | None,
    exclusion_reason: str | None = None,
) -> RepositoryExplanation:
    """Project current guidance from canonical scope/readiness facts."""
    if scope is FleetScope.EXCLUDED:
        return _from_code(
            ReasonCode.EXCLUDED,
            evidence=ExplanationEvidence(exclusion_reason=exclusion_reason),
        )
    if readiness is ReadinessState.STALE:
        return _from_code(ReasonCode.READINESS_STALE)
    if readiness is ReadinessState.NOT_CHECKED or init_report is None:
        return _from_code(ReasonCode.NOT_CHECKED)
    return explain_operation(init_report)


def explain_operation(report: OperationReport) -> RepositoryExplanation:
    """Project one immutable historical operation explanation from its report."""
    return _from_code(
        report.reason_code,
        evidence=_evidence(report),
        actions=_actions(report),
    )


def explain_repository_guidance(
    scope: FleetScope,
    readiness: ReadinessState,
    init: OperationState | None,
    plan: OperationState | None,
    update: OperationState | None,
    verify: OperationState | None,
    exclusion_reason: str | None = None,
) -> RepositoryExplanation:
    """Project the most relevant current user guidance from canonical operation state."""
    if scope is FleetScope.EXCLUDED:
        return explain_guidance(scope, readiness, None, exclusion_reason)
    attention = [
        state
        for state in (plan, update, verify)
        if state is not None
        and state.freshness is ResultFreshness.CURRENT
        and state.report.repository_verdict.needs_attention
    ]
    if attention:
        latest = max(attention, key=lambda state: state.report.provenance.finished_at)
        return latest.explanation
    if (
        update is not None
        and update.freshness is ResultFreshness.CURRENT
        and update.report.repository_verdict.dependency_update_successful
    ):
        return update.explanation
    return explain_guidance(scope, readiness, init.report if init else None, exclusion_reason)


def _from_code(
    reason_code: ReasonCode,
    *,
    evidence: ExplanationEvidence | None = None,
    actions: list[SystemActionCode] | None = None,
) -> RepositoryExplanation:
    semantics = reason_semantics(reason_code)
    return RepositoryExplanation(
        phase=semantics.phase,
        reason_code=reason_code,
        risk=semantics.risk,
        can_auto_fix=semantics.auto_fix_action is not None,
        auto_fix_action=semantics.auto_fix_action,
        evidence=evidence or ExplanationEvidence(),
        system_actions=actions or [],
    )


def _evidence(report: OperationReport) -> ExplanationEvidence:
    return ExplanationEvidence(
        exclusion_reason=report.exclusion_reason,
        git=_git_evidence(report),
        dependencies=_dependency_evidence(report),
        validation=_validation_evidence(report),
        diagnostic=_diagnostic_evidence(report),
    )


def _git_evidence(report: OperationReport) -> GitEvidence | None:
    git = report.git
    readiness = report.readiness
    if git is None and readiness is None:
        return None
    return GitEvidence(
        branch_state=git.branch_state if git else readiness.branch_state,
        branch=git.branch if git else readiness.branch,
        default_branch=git.default_branch if git else readiness.default_branch,
        remote_state=git.remote_state if git else readiness.remote_state,
        unexpected_files=git.unexpected_files if git else [],
    )


def _dependency_evidence(report: OperationReport) -> DependencyEvidence | None:
    dependencies = report.dependencies
    if dependencies is None:
        return None
    return DependencyEvidence(
        packages_changed=dependencies.packages_changed,
        direct_changed=dependencies.direct_changed,
        transitive_changed=dependencies.transitive_changed,
    )


def _validation_evidence(report: OperationReport) -> ValidationEvidence | None:
    validation = report.validation
    if validation is None:
        return None
    return ValidationEvidence(
        environment_sync=validation.environment_sync,
        lockfile=validation.lockfile,
        environment=validation.environment,
        security_audit=validation.security_audit,
        tests=validation.tests,
    )


def _diagnostic_evidence(report: OperationReport) -> DiagnosticEvidence | None:
    diagnostic = report.diagnostic
    if diagnostic is None:
        return None
    return DiagnosticEvidence(code=diagnostic.code, detail=diagnostic.detail)


def _actions(report: OperationReport) -> list[SystemActionCode]:
    actions: list[SystemActionCode] = []
    _append_readiness_actions(actions, report)
    _append_dependency_actions(actions, report)
    _append_validation_actions(actions, report)
    git = report.git
    if git is not None and (
        git.head_invariant is not InvariantState.NOT_RUN
        or git.worktree_invariant is not InvariantState.NOT_RUN
    ):
        actions.append(SystemActionCode.CHECKED_INVARIANTS)
    return actions


def _append_readiness_actions(actions: list[SystemActionCode], report: OperationReport) -> None:
    readiness = report.readiness
    if readiness is None:
        return
    if readiness.project is not ReadinessCheckState.NOT_CHECKED:
        actions.append(SystemActionCode.CHECKED_PROJECT)
    if readiness.tools is not ReadinessCheckState.NOT_CHECKED:
        actions.append(SystemActionCode.CHECKED_TOOLS)
    if readiness.working_tree is not WorktreeState.NOT_CHECKED:
        actions.append(SystemActionCode.CHECKED_GIT)
    if readiness.safe_git_preparation is not SafeGitPreparationState.NONE:
        actions.append(SystemActionCode.PREPARED_GIT)


def _append_dependency_actions(actions: list[SystemActionCode], report: OperationReport) -> None:
    dependencies = report.dependencies
    if dependencies is not None and dependencies.resolution is not ResolutionState.NOT_RUN:
        actions.append(SystemActionCode.RESOLVED_DEPENDENCIES)


def _append_validation_actions(actions: list[SystemActionCode], report: OperationReport) -> None:
    validation = report.validation
    if validation is None:
        return
    performed = (
        (validation.environment_sync is not CheckState.NOT_RUN, SystemActionCode.SYNCED_ENVIRONMENT),
        (validation.lockfile is not ValidationState.NOT_RUN, SystemActionCode.VALIDATED_LOCK),
        (validation.environment is not ValidationState.NOT_RUN, SystemActionCode.VALIDATED_ENVIRONMENT),
        (validation.security_audit is not AuditState.NOT_RUN, SystemActionCode.RAN_SECURITY_AUDIT),
        (validation.tests is not CheckState.NOT_RUN, SystemActionCode.RAN_TESTS),
    )
    actions.extend(action for did_run, action in performed if did_run)
