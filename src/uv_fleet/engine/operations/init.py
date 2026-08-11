from __future__ import annotations

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import (
    ExecutionStatus,
    FleetScope,
    LockPresenceState,
    PythonPinReadiness,
    ReadinessCheckState,
    RemoteState,
    UvCompatibilityState,
    Verdict,
    WorktreeState,
)
from uv_fleet.engine.context import OperationContext
from uv_fleet.engine.git import fingerprint, root
from uv_fleet.engine.operations.readiness import readiness
from uv_fleet.engine.project import policy_snapshot
from uv_fleet.engine.reporting import execution, provenance


def run(context: OperationContext):
    started = utc_now()
    before = fingerprint(context.repository, context.cancel_requested)
    policy = policy_snapshot(context.repository)
    checks, git, python, tools = readiness(context.repository, policy, context.cancel_requested)
    reason = ReasonCode.READY
    verdict = Verdict.READY
    status = ExecutionStatus.COMPLETED

    if checks.project is not ReadinessCheckState.READY or checks.tools is not ReadinessCheckState.READY or tools.uv_status is not UvCompatibilityState.COMPATIBLE:
        reason, verdict, status = ReasonCode.TOOLING_REQUIRED, Verdict.MANUAL_ACTION_REQUIRED, ExecutionStatus.BLOCKED
    elif checks.working_tree is WorktreeState.NOT_GIT or root(context.repository, context.cancel_requested) != context.repository:
        reason, verdict, status = ReasonCode.MANUAL_ACTION_REQUIRED, Verdict.MANUAL_ACTION_REQUIRED, ExecutionStatus.BLOCKED
    elif checks.working_tree is WorktreeState.DIRTY:
        reason, verdict, status = ReasonCode.DIRTY_WORKTREE, Verdict.MANUAL_ACTION_REQUIRED, ExecutionStatus.BLOCKED
    elif checks.uv_lock is LockPresenceState.MISSING:
        reason, verdict, status = ReasonCode.UV_LOCK_MISSING, Verdict.MANUAL_ACTION_REQUIRED, ExecutionStatus.BLOCKED
    elif checks.python_pin is PythonPinReadiness.REQUIRED_MISSING:
        reason, verdict, status = ReasonCode.MANUAL_ACTION_REQUIRED, Verdict.MANUAL_ACTION_REQUIRED, ExecutionStatus.BLOCKED
    elif policy.values.require_remote and checks.remote_state in {
        RemoteState.LOCAL_ONLY,
        RemoteState.NO_REMOTE,
        RemoteState.NO_UPSTREAM,
        RemoteState.UNAVAILABLE,
        RemoteState.BEHIND,
        RemoteState.AHEAD,
        RemoteState.DIVERGED,
    }:
        reason = ReasonCode.REMOTE_DIVERGED if checks.remote_state is RemoteState.DIVERGED else ReasonCode.REMOTE_AHEAD if checks.remote_state is RemoteState.AHEAD else ReasonCode.REMOTE_UNAVAILABLE
        verdict, status = Verdict.MANUAL_ACTION_REQUIRED, ExecutionStatus.BLOCKED

    after = fingerprint(context.repository, context.cancel_requested)
    report = OperationReport(
        action=context.action,
        target=context.target,
        provenance=provenance(context, started, before, after, policy),
        repository=context.identity,
        execution_status=status,
        repository_verdict=verdict,
        reason_code=reason,
        scope=FleetScope.INCLUDED,
        readiness=checks,
        tools=tools,
        python=python,
        policy=policy,
        git=git,
    )
    return execution(0, "", "", report)
