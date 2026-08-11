from __future__ import annotations

from uv_fleet.core.identity import stable_id
from uv_fleet.core.models.attention import FleetAttention
from uv_fleet.core.models.fleet import FleetSummary
from uv_fleet.core.models.provenance import FleetSnapshotProvenance
from uv_fleet.core.models.review import ReviewPreparation
from uv_fleet.core.projections.fleet_context import FleetProjectionContext
from uv_fleet.core.time import utc_now


def snapshot_payload(
    context: FleetProjectionContext,
    summary: FleetSummary,
    attention: FleetAttention,
    review_preparation: ReviewPreparation | None,
    *,
    durable_revision: int,
    journal_revision: int,
) -> dict[str, object]:
    return {
        "durable_revision": durable_revision,
        "journal_revision": journal_revision,
        "summary": summary.model_dump(mode="json"),
        "attention": attention.model_dump(mode="json"),
        "review_preparation": review_preparation.model_dump(mode="json") if review_preparation else None,
        "repositories": [repo.model_dump(mode="json") for repo in context.repositories],
        "active_fleet_run": context.active_fleet_run.model_dump(mode="json") if context.active_fleet_run else None,
        "latest_fleet_runs": [detail.model_dump(mode="json") for detail in context.latest_fleet_runs],
    }


def build_snapshot_provenance(
    context: FleetProjectionContext,
    summary: FleetSummary,
    attention: FleetAttention,
    review_preparation: ReviewPreparation | None,
    *,
    durable_revision: int,
    journal_revision: int,
) -> FleetSnapshotProvenance:
    payload = snapshot_payload(
        context,
        summary,
        attention,
        review_preparation,
        durable_revision=durable_revision,
        journal_revision=journal_revision,
    )
    return FleetSnapshotProvenance(
        snapshot_id=stable_id("snapshot", payload),
        generated_at=utc_now(),
        durable_revision=durable_revision,
        journal_revision=journal_revision,
        source_operations=list(context.source_operations),
        active_fleet_run_id=(
            context.active_fleet_run.run.fleet_run_id
            if context.active_fleet_run is not None
            else None
        ),
        latest_fleet_run_ids={
            action: detail.run.fleet_run_id
            for action, detail in context.latest_runs_by_action.items()
        },
        policy_ids=sorted(
            {source.policy_id for source in context.source_operations if source.policy_id is not None}
        ),
    )
