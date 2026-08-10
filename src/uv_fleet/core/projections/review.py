from __future__ import annotations

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.review import ReviewPreparation
from uv_fleet.core.projections.fleet_context import FleetProjectionContext
from uv_fleet.core.vocabulary import OperationAction, ResultFreshness, Verdict


def build_review_preparation(context: FleetProjectionContext) -> ReviewPreparation | None:
    update = context.latest_run(OperationAction.UPDATE)
    if update is None:
        return None
    prepared = context.latest_run(OperationAction.PREPARE_REVIEW)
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
    reviewable = []
    for report in update.operations:
        current = context.current_updates_by_repository.get(report.repository.repository_id)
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
