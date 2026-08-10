from __future__ import annotations

from uv_fleet.core.identity import stable_id
from uv_fleet.core.models.attention import FleetAttention
from uv_fleet.core.models.fleet import FleetRepository, FleetSummary
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import FleetSnapshotProvenance, SnapshotOperationSource
from uv_fleet.core.models.review import ReviewPreparation
from uv_fleet.core.models.run import FleetRunDetail
from uv_fleet.core.time import utc_now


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
