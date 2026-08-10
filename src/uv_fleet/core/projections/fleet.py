from __future__ import annotations

from uv_fleet.core.vocabulary import FleetScope, OperationAction, ReadinessState, ResultFreshness, Verdict
from uv_fleet.core.models.fleet import FleetRepository, FleetSnapshot, FleetSummary
from uv_fleet.core.models.run import FleetRunDetail
from uv_fleet.core.projections.attention import build_fleet_attention
from uv_fleet.core.projections.provenance import build_snapshot_provenance
from uv_fleet.core.projections.review import build_review_preparation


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
