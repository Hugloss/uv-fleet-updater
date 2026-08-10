from __future__ import annotations

from uv_fleet.core.vocabulary import FleetScope, OperationAction, ReadinessState, ResultFreshness, Verdict
from uv_fleet.core.models.fleet import FleetRepository, OperationState
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.projections.explanation import explain_operation, explain_repository_guidance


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
