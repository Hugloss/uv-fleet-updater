from __future__ import annotations

from datetime import datetime
from typing import Any

from uv_fleet.core.capability_model import CapabilityDefinition
from uv_fleet.core.errors import CapabilityUnavailable
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.models.recipe import SecurityFinding, UvRecipeResult
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import UvRecipeTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import ExecutionStatus, FleetScope, OperationAction, Verdict
from uv_fleet.engine.command import CommandResult

MAX_PERSISTED_RECIPE_OUTPUT = 80_000


def build_recipe_execution(
    *,
    identity: RepositoryIdentity,
    operation_id: str,
    fleet_run_id: str | None,
    started_at: datetime,
    target: UvRecipeTarget,
    capability: CapabilityDefinition,
    argv: list[str],
    result: CommandResult,
    payload: dict[str, Any] | list[Any] | None,
    findings: list[SecurityFinding],
) -> OperationExecution:
    reason, verdict = recipe_semantics(capability, result.returncode, findings)
    assert capability.safety is not None
    component_count = (
        len(payload.get("components", []))
        if capability.produces_sbom and isinstance(payload, dict)
        else None
    )
    recipe_result = UvRecipeResult(
        recipe=target.recipe,
        safety=capability.safety,
        argv=argv,
        exit_code=result.returncode,
        output=(result.stdout or result.stderr)[:MAX_PERSISTED_RECIPE_OUTPUT],
        findings=findings,
        structured_output=payload,
        sbom_component_count=component_count,
    )
    report = OperationReport(
        action=OperationAction.RECIPE,
        target=target,
        provenance=OperationProvenance(
            operation_id=operation_id,
            fleet_run_id=fleet_run_id,
            started_at=started_at,
            finished_at=utc_now(),
            repository_id=identity.repository_id,
            before=None,
            after=None,
        ),
        repository=identity,
        execution_status=(
            ExecutionStatus.COMPLETED
            if result.returncode == 0 or findings
            else ExecutionStatus.FAILED
        ),
        repository_verdict=verdict,
        reason_code=reason,
        scope=FleetScope.INCLUDED,
        recipe=recipe_result,
    )
    return OperationExecution(
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
        report=report,
    )


def recipe_semantics(
    capability: CapabilityDefinition,
    returncode: int,
    findings: list[SecurityFinding],
) -> tuple[ReasonCode, Verdict]:
    execution = capability.recipe_execution
    if execution is None:
        raise CapabilityUnavailable(f"Recipe capability has no execution policy: {capability.capability_id}")
    if execution.audit_findings and findings:
        return ReasonCode.VULNERABILITIES_FOUND, Verdict.MANUAL_ACTION_REQUIRED
    if returncode == 0:
        return ReasonCode.READY, Verdict.READY
    return execution.failure_reason, execution.failure_verdict
