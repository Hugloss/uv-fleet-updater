from __future__ import annotations

from datetime import datetime

from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.policy import PolicySnapshot
from uv_fleet.core.models.provenance import OperationProvenance, RepositoryStateFingerprint
from uv_fleet.core.time import utc_now
from uv_fleet.engine.context import OperationContext


def provenance(
    context: OperationContext,
    started_at: datetime,
    before: RepositoryStateFingerprint | None,
    after: RepositoryStateFingerprint | None,
    policy: PolicySnapshot | None,
) -> OperationProvenance:
    return OperationProvenance(
        operation_id=context.operation_id,
        fleet_run_id=context.fleet_run_id,
        started_at=started_at,
        finished_at=utc_now(),
        repository_id=context.identity.repository_id,
        policy_id=policy.policy_id if policy is not None else None,
        before=before,
        after=after,
    )


def execution(returncode: int, stdout: str, stderr: str, report: OperationReport) -> OperationExecution:
    return OperationExecution(returncode=returncode, stdout=stdout, stderr=stderr, report=report)
