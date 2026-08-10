from __future__ import annotations

from uv_fleet.core.vocabulary import FleetScope, OperationAction, ResultFreshness, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.fleet import FleetRepository
from uv_fleet.core.models.review import ReviewPreparation
from uv_fleet.core.models.run import FleetRunDetail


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


def _latest_run(
    latest_fleet_runs: list[FleetRunDetail],
    action: OperationAction,
) -> FleetRunDetail | None:
    return next(
        (detail for detail in latest_fleet_runs if detail.run.action is action),
        None,
    )
