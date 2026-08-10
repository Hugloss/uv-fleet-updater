from pathlib import Path

from uv_fleet.core.models.enums import ExecutionStatus, OperationAction, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity


def make_operation_report(
    repository: Path | RepositoryIdentity,
    action: OperationAction,
    verdict: Verdict = Verdict.READY,
    reason_code: ReasonCode = ReasonCode.READY,
    *,
    fleet_run_id: str | None = "fleet-test",
    execution_status: ExecutionStatus = ExecutionStatus.COMPLETED,
) -> OperationReport:
    identity = (
        repository
        if isinstance(repository, RepositoryIdentity)
        else RepositoryIdentity(name=repository.name, path=repository)
    )
    return OperationReport(
        action=action,
        provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
        repository=identity,
        execution_status=execution_status,
        repository_verdict=verdict,
        reason_code=reason_code,
    )
