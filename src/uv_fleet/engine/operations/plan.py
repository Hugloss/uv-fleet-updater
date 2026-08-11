from __future__ import annotations

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import DependencyResult, OperationReport
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import (
    ExecutionStatus,
    FileState,
    FleetScope,
    LockDriftState,
    ResolutionState,
    SnapshotState,
    Verdict,
    WorktreeState,
)
from uv_fleet.engine.context import OperationContext
from uv_fleet.engine.git import fingerprint, worktree_state
from uv_fleet.engine.operations.command_execution import run_operation_command
from uv_fleet.engine.project import policy_snapshot
from uv_fleet.engine.reporting import execution, provenance


def run(context: OperationContext):
    started = utc_now()
    before = fingerprint(context.repository, context.cancel_requested)
    policy = policy_snapshot(context.repository)
    argv = ["uv", "lock", "--upgrade"]
    if isinstance(context.target, DependencyTarget):
        argv = ["uv", "lock", "--upgrade-package", context.target.package]
    argv.append("--dry-run")
    result = run_operation_command(
        context.repository,
        *argv,
        timeout=context.timeout_seconds,
        cancel_requested=context.cancel_requested,
    )
    clean = worktree_state(context.repository, context.cancel_requested) is WorktreeState.CLEAN
    success = result.returncode == 0 and clean
    reason = ReasonCode.READY if success else ReasonCode.UNEXPECTED_FILE_CHANGES if not clean else ReasonCode.OPERATION_FAILED
    verdict = Verdict.READY if success else Verdict.FAILED
    report = OperationReport(
        action=context.action,
        target=context.target,
        provenance=provenance(
            context,
            started,
            before,
            fingerprint(context.repository, context.cancel_requested),
            policy,
        ),
        repository=context.identity,
        execution_status=ExecutionStatus.COMPLETED if success else ExecutionStatus.FAILED,
        repository_verdict=verdict,
        reason_code=reason,
        scope=FleetScope.INCLUDED,
        policy=policy,
        dependencies=DependencyResult(
            resolution=ResolutionState.PLAN_COMPLETED if success else ResolutionState.PLAN_FAILED,
            pyproject_toml=FileState.UNCHANGED,
            uv_lock=FileState.UNCHANGED,
            lock_drift=LockDriftState.NONE,
            standard_snapshot=SnapshotState.UNCHANGED,
        ),
    )
    return execution(result.returncode if result.returncode != 0 else (0 if clean else 1), result.stdout, result.stderr, report)
