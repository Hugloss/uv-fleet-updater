from __future__ import annotations

from datetime import datetime

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.migration import MigrationResult
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import MigrationTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import (
    ExecutionStatus,
    FleetScope,
    MigrationReadiness,
    MigrationSource,
    OperationAction,
    Verdict,
)


def build_migration_execution(
    *,
    identity: RepositoryIdentity,
    target: MigrationTarget,
    source: MigrationSource,
    operation_id: str,
    fleet_run_id: str | None,
    started_at: datetime,
    verdict: Verdict,
    reason: ReasonCode,
    outputs: list[str],
    changed: list[str],
    validation_steps: tuple[str, ...],
    branch: str | None = None,
    commit: str | None = None,
) -> OperationExecution:
    report = OperationReport(
        action=OperationAction.ADOPT_UV,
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
        execution_status=ExecutionStatus.COMPLETED if verdict.successful else ExecutionStatus.FAILED,
        repository_verdict=verdict,
        reason_code=reason,
        scope=FleetScope.INCLUDED,
        migration=MigrationResult(
            source=source,
            readiness=MigrationReadiness.SAFE_AUTOMATIC,
            created_files=[name for name in changed if name in {"pyproject.toml", "uv.lock"}],
            changed_files=changed,
            validation_steps=list(validation_steps),
            branch=branch,
            commit=commit,
        ),
    )
    output = "\n".join(part for part in outputs if part)
    return OperationExecution(
        returncode=0 if verdict.successful else 1,
        stdout=output,
        stderr="",
        report=report,
    )
