from __future__ import annotations

from uv_fleet.core.identity import stable_id
from uv_fleet.core.models.enums import (
    AuditState,
    CheckState,
    FleetScope,
    InvariantState,
    OperationAction,
    ReadinessCheckState,
    ReadinessState,
    RiskLevel,
    ResolutionState,
    ResultFreshness,
    SafeGitPreparationState,
    ValidationState,
    Verdict,
    WorktreeState,
)
from uv_fleet.core.models.explanation import (
    DependencyEvidence,
    DiagnosticEvidence,
    ExplanationEvidence,
    GitEvidence,
    ReasonCode,
    RepositoryExplanation,
    SystemActionCode,
    ValidationEvidence,
    reason_semantics,
)
from uv_fleet.core.models.attention import AttentionGroup, AttentionRepository, FleetAttention
from uv_fleet.core.models.fleet import FleetRepository, FleetSnapshot, FleetSummary, OperationState
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import FleetSnapshotProvenance, SnapshotOperationSource
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.review import ReviewPreparation
from uv_fleet.core.models.run import FleetRunDetail
from uv_fleet.core.time import utc_now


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


def readiness_from_init(
    report: OperationReport | None,
    freshness: ResultFreshness | None,
) -> ReadinessState:
    """Derive the current update gate from one canonical Init operation."""
    if report is None or freshness is None:
        return ReadinessState.NOT_CHECKED
    if report.action is not OperationAction.INIT:
        raise ValueError("Readiness can only be derived from an Init operation report")
    if freshness is ResultFreshness.STALE:
        return ReadinessState.STALE
    if report.repository_verdict is Verdict.READY:
        return ReadinessState.READY
    if report.repository_verdict is Verdict.MANUAL_ACTION_REQUIRED:
        return ReadinessState.MANUAL_ACTION_REQUIRED
    if report.repository_verdict is Verdict.FAILED:
        return ReadinessState.FAILED
    return ReadinessState.NOT_CHECKED


def build_operation_state(report: OperationReport, freshness: ResultFreshness) -> OperationState:
    return OperationState(
        report=report,
        freshness=freshness,
        explanation=explain_operation(report),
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


def build_fleet_repository(
    entry: RepositoryCatalogEntry,
    init: OperationState | None = None,
    plan: OperationState | None = None,
    update: OperationState | None = None,
    verify: OperationState | None = None,
) -> FleetRepository:
    if entry.scope is FleetScope.EXCLUDED:
        return FleetRepository(
            repository=entry.repository,
            scope=entry.scope,
            exclusion_reason=entry.exclusion_reason,
            excluded_at=entry.excluded_at,
            readiness_state=ReadinessState.NOT_CHECKED,
            guidance=explain_repository_guidance(
                entry.scope,
                ReadinessState.NOT_CHECKED,
                None,
                None,
                None,
                None,
                entry.exclusion_reason,
            ),
        )
    readiness = readiness_from_init(
        init.report if init else None,
        init.freshness if init else None,
    )
    return FleetRepository(
        repository=entry.repository,
        scope=entry.scope,
        exclusion_reason=entry.exclusion_reason,
        excluded_at=entry.excluded_at,
        readiness_state=readiness,
        guidance=explain_repository_guidance(
            entry.scope, readiness, init, plan, update, verify
        ),
        init=init,
        plan=plan,
        update=update,
        verify=verify,
    )


def build_fleet_attention(repositories: list[FleetRepository]) -> FleetAttention:
    """Group current unresolved repository guidance; resolved issues disappear automatically."""
    groups: dict[ReasonCode, list[AttentionRepository]] = {}
    included = [repo for repo in repositories if repo.scope is FleetScope.INCLUDED]
    healthy = 0
    healthy_codes = {ReasonCode.READY, ReasonCode.DEPENDENCIES_UPDATED, ReasonCode.NO_UPDATES, ReasonCode.REVIEW_PREPARED}
    for repo in included:
        explanation = repo.guidance
        if explanation.reason_code in healthy_codes:
            healthy += 1
            continue
        item = AttentionRepository(
            repository=repo.repository,
            reason_code=explanation.reason_code,
            phase=explanation.phase,
            risk=explanation.risk,
            can_auto_fix=explanation.can_auto_fix,
            auto_fix_action=explanation.auto_fix_action,
        )
        groups.setdefault(explanation.reason_code, []).append(item)
    risk_order = {RiskLevel.HIGH: 0, RiskLevel.MEDIUM: 1, RiskLevel.LOW: 2, RiskLevel.NONE: 3}
    projected: list[AttentionGroup] = []
    for reason_code, items in groups.items():
        semantics = reason_semantics(reason_code)
        all_fixable = all(item.can_auto_fix for item in items)
        projected.append(
            AttentionGroup(
                reason_code=reason_code,
                phase=semantics.phase,
                risk=semantics.risk,
                repositories=sorted(items, key=lambda item: item.repository.name.lower()),
                can_auto_fix=all_fixable and semantics.auto_fix_action is not None,
                auto_fix_action=semantics.auto_fix_action if all_fixable else None,
            )
        )
    projected.sort(key=lambda group: (risk_order[group.risk], group.reason_code.value))
    return FleetAttention(healthy=healthy, action_required=sum(len(g.repositories) for g in projected), groups=projected)


def build_review_preparation(
    repositories: list[FleetRepository],
    latest_fleet_runs: list[FleetRunDetail],
) -> ReviewPreparation | None:
    update = _latest_run(latest_fleet_runs, OperationAction.UPDATE)
    if update is None:
        return None
    prepared = _latest_run(latest_fleet_runs, OperationAction.PREPARE_REVIEW)
    prepared_ids: set[str] = set()
    if (
        update.run.finished_at is not None
        and prepared is not None
        and prepared.run.target == update.run.target
        and prepared.run.accepted_at >= update.run.finished_at
    ):
        prepared_ids = {
            report.repository.repository_id
            for report in prepared.operations
            if report.reason_code is ReasonCode.REVIEW_PREPARED
        }
    current_updates = {
        repository.repository.repository_id: repository.update
        for repository in repositories
        if repository.scope is FleetScope.INCLUDED and repository.update is not None
    }
    reviewable = []
    for report in update.operations:
        current = current_updates.get(report.repository.repository_id)
        if (
            report.repository_verdict is Verdict.UPDATED
            and report.repository.repository_id not in prepared_ids
            and current is not None
            and current.freshness is ResultFreshness.CURRENT
            and current.report.provenance.operation_id == report.provenance.operation_id
        ):
            reviewable.append(report.repository)
    if not reviewable:
        return None
    return ReviewPreparation(
        update_fleet_run_id=update.run.fleet_run_id,
        target=update.run.target,
        repositories=reviewable,
    )


def build_fleet_summary(
    repositories: list[FleetRepository],
    latest_fleet_runs: list[FleetRunDetail],
) -> FleetSummary:
    included = [repo for repo in repositories if repo.scope is FleetScope.INCLUDED]
    latest_update_fleet_run = _latest_run(latest_fleet_runs, OperationAction.UPDATE)
    latest_operations = latest_update_fleet_run.operations if latest_update_fleet_run else []
    return FleetSummary(
        discovered=len(repositories),
        included=len(included),
        excluded=len(repositories) - len(included),
        not_checked=sum(repo.readiness_state is ReadinessState.NOT_CHECKED for repo in included),
        ready_for_update=sum(repo.readiness_state is ReadinessState.READY for repo in included),
        stale=sum(repo.readiness_state is ReadinessState.STALE for repo in included),
        needs_attention=sum(_repository_needs_attention(repo) for repo in included),
        updated=sum(report.repository_verdict is Verdict.UPDATED for report in latest_operations),
        unchanged=sum(report.repository_verdict is Verdict.UNCHANGED for report in latest_operations),
        failed=sum(report.repository_verdict is Verdict.FAILED for report in latest_operations),
    )


def snapshot_operation_sources(
    repositories: list[FleetRepository],
    active_fleet_run: FleetRunDetail | None,
    latest_fleet_runs: list[FleetRunDetail],
) -> list[SnapshotOperationSource]:
    reports: dict[str, OperationReport] = {}
    for repository in repositories:
        for _, state in repository.operation_states():
            if state is not None:
                reports[state.report.provenance.operation_id] = state.report
    details = list(latest_fleet_runs)
    if active_fleet_run is not None:
        details.append(active_fleet_run)
    for detail in details:
        for report in detail.operations:
            reports[report.provenance.operation_id] = report
    return sorted(
        (
            SnapshotOperationSource(
                repository_id=report.repository.repository_id,
                action=report.action,
                operation_id=report.provenance.operation_id,
                fleet_run_id=report.provenance.fleet_run_id,
                policy_id=report.provenance.policy_id,
            )
            for report in reports.values()
        ),
        key=lambda item: (item.repository_id, item.action.value, item.operation_id),
    )


def snapshot_payload(
    summary: FleetSummary,
    attention: FleetAttention,
    review_preparation: ReviewPreparation | None,
    repositories: list[FleetRepository],
    state_revision: int,
    journal_revision: int,
    active_fleet_run: FleetRunDetail | None,
    latest_fleet_runs: list[FleetRunDetail],
) -> dict[str, object]:
    return {
        "state_revision": state_revision,
        "journal_revision": journal_revision,
        "summary": summary.model_dump(mode="json"),
        "attention": attention.model_dump(mode="json"),
        "review_preparation": review_preparation.model_dump(mode="json") if review_preparation else None,
        "repositories": [repo.model_dump(mode="json") for repo in repositories],
        "active_fleet_run": active_fleet_run.model_dump(mode="json") if active_fleet_run else None,
        "latest_fleet_runs": [detail.model_dump(mode="json") for detail in latest_fleet_runs],
    }


def build_snapshot_provenance(
    repositories: list[FleetRepository],
    summary: FleetSummary,
    attention: FleetAttention,
    review_preparation: ReviewPreparation | None,
    *,
    state_revision: int,
    journal_revision: int,
    active_fleet_run: FleetRunDetail | None,
    latest_fleet_runs: list[FleetRunDetail],
) -> FleetSnapshotProvenance:
    sources = snapshot_operation_sources(repositories, active_fleet_run, latest_fleet_runs)
    payload = snapshot_payload(
        summary, attention, review_preparation, repositories, state_revision, journal_revision, active_fleet_run, latest_fleet_runs
    )
    return FleetSnapshotProvenance(
        snapshot_id=stable_id("snapshot", payload),
        generated_at=utc_now(),
        state_revision=state_revision,
        journal_revision=journal_revision,
        source_operations=sources,
        active_fleet_run_id=(
            active_fleet_run.run.fleet_run_id if active_fleet_run is not None else None
        ),
        latest_fleet_run_ids={
            detail.run.action: detail.run.fleet_run_id for detail in latest_fleet_runs
        },
        policy_ids=sorted({source.policy_id for source in sources if source.policy_id is not None}),
    )


def build_fleet_snapshot(
    repositories: list[FleetRepository],
    *,
    state_revision: int,
    journal_revision: int,
    active_fleet_run: FleetRunDetail | None,
    latest_fleet_runs: list[FleetRunDetail],
) -> FleetSnapshot:
    summary = build_fleet_summary(repositories, latest_fleet_runs)
    attention = build_fleet_attention(repositories)
    review_preparation = build_review_preparation(repositories, latest_fleet_runs)
    provenance = build_snapshot_provenance(
        repositories,
        summary,
        attention,
        review_preparation,
        state_revision=state_revision,
        journal_revision=journal_revision,
        active_fleet_run=active_fleet_run,
        latest_fleet_runs=latest_fleet_runs,
    )
    return FleetSnapshot(
        provenance=provenance,
        summary=summary,
        attention=attention,
        review_preparation=review_preparation,
        repositories=repositories,
        active_fleet_run=active_fleet_run,
        latest_fleet_runs=latest_fleet_runs,
    )


def _repository_needs_attention(repository: FleetRepository) -> bool:
    if repository.readiness_state.needs_attention:
        return True
    return any(
        state is not None
        and state.freshness is ResultFreshness.CURRENT
        and state.report.repository_verdict.needs_attention
        for action, state in repository.operation_states()
        if action is not OperationAction.INIT
    )


def _latest_run(
    latest_fleet_runs: list[FleetRunDetail],
    action: OperationAction,
) -> FleetRunDetail | None:
    return next(
        (detail for detail in latest_fleet_runs if detail.run.action is action),
        None,
    )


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
