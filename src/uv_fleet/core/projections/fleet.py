from __future__ import annotations

from uv_fleet.core.models.fleet import FleetRepository, FleetSnapshot, FleetSummary
from uv_fleet.core.models.run import FleetRunDetail
from uv_fleet.core.projections.attention import build_fleet_attention
from uv_fleet.core.projections.fleet_context import FleetProjectionContext
from uv_fleet.core.projections.provenance import build_snapshot_provenance
from uv_fleet.core.projections.review import build_review_preparation
from uv_fleet.core.vocabulary import OperationAction, ReadinessState, ResultFreshness, Verdict


def build_fleet_summary(context: FleetProjectionContext) -> FleetSummary:
    latest_update_fleet_run = context.latest_run(OperationAction.UPDATE)
    latest_operations = latest_update_fleet_run.operations if latest_update_fleet_run else []
    return FleetSummary(
        discovered=len(context.repositories),
        included=len(context.included),
        excluded=len(context.repositories) - len(context.included),
        not_checked=sum(repo.readiness_state is ReadinessState.NOT_CHECKED for repo in context.included),
        ready_for_update=sum(repo.readiness_state is ReadinessState.READY for repo in context.included),
        stale=sum(repo.readiness_state is ReadinessState.STALE for repo in context.included),
        needs_attention=sum(_repository_needs_attention(repo) for repo in context.included),
        updated=sum(report.repository_verdict is Verdict.UPDATED for report in latest_operations),
        unchanged=sum(report.repository_verdict is Verdict.UNCHANGED for report in latest_operations),
        failed=sum(report.repository_verdict is Verdict.FAILED for report in latest_operations),
    )


def build_fleet_snapshot(
    repositories: list[FleetRepository],
    *,
    durable_revision: int,
    journal_revision: int,
    active_fleet_run: FleetRunDetail | None,
    latest_fleet_runs: list[FleetRunDetail],
) -> FleetSnapshot:
    context = FleetProjectionContext.build(repositories, active_fleet_run, latest_fleet_runs)
    summary = build_fleet_summary(context)
    attention = build_fleet_attention(context)
    review_preparation = build_review_preparation(context)
    provenance = build_snapshot_provenance(
        context,
        summary,
        attention,
        review_preparation,
        durable_revision=durable_revision,
        journal_revision=journal_revision,
    )
    return FleetSnapshot(
        provenance=provenance,
        summary=summary,
        attention=attention,
        review_preparation=review_preparation,
        repositories=list(context.repositories),
        active_fleet_run=context.active_fleet_run,
        latest_fleet_runs=list(context.latest_fleet_runs),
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
