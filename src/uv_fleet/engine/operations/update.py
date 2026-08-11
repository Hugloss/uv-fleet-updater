from __future__ import annotations

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import DependencyResult, GitResult, OperationReport
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import (
    AuditState,
    CheckState,
    ExecutionStatus,
    FileState,
    FleetScope,
    GitFinalState,
    InvariantState,
    LockDriftState,
    ResolutionState,
    SnapshotState,
    ValidationState,
    Verdict,
)
from uv_fleet.engine.context import OperationContext
from uv_fleet.engine.git import changed_files, fingerprint, head
from uv_fleet.engine.operations.command_execution import run_operation_command
from uv_fleet.engine.operations.validation import validate_repository
from uv_fleet.engine.project import policy_snapshot
from uv_fleet.engine.reporting import execution, provenance


def run(context: OperationContext):
    started = utc_now()
    before = fingerprint(context.repository, context.cancel_requested)
    policy = policy_snapshot(context.repository)
    lock_path = context.repository / "uv.lock"
    old_lock = lock_path.read_bytes() if lock_path.is_file() else None
    before_head = head(context.repository, context.cancel_requested)
    argv = _update_argv(context)
    resolved = run_operation_command(
        context.repository, *argv, timeout=context.timeout_seconds, cancel_requested=context.cancel_requested
    )
    if resolved.returncode != 0:
        return _finish(
            context, started, before, policy, old_lock, before_head, resolved.returncode,
            resolved.stdout, resolved.stderr, ReasonCode.OPERATION_FAILED, Verdict.FAILED,
            ResolutionState.FAILED, None,
        )
    unexpected = [name for name in changed_files(context.repository, context.cancel_requested) if name != "uv.lock"]
    if unexpected:
        return _finish(
            context, started, before, policy, old_lock, before_head, 1, resolved.stdout,
            "Unexpected files changed: " + ", ".join(unexpected), ReasonCode.UNEXPECTED_FILE_CHANGES,
            Verdict.FAILED, ResolutionState.FAILED, None,
        )
    validation, validation_out, validation_err = validate_repository(
        context.repository, policy, context.cancel_requested
    )
    changed = old_lock != (lock_path.read_bytes() if lock_path.is_file() else None)
    reason, verdict = _validation_outcome(validation, policy, changed)
    return _finish(
        context, started, before, policy, old_lock, before_head, 0 if verdict.successful else 1,
        "\n".join(part for part in (resolved.stdout, validation_out) if part),
        "\n".join(part for part in (resolved.stderr, validation_err) if part),
        reason, verdict, ResolutionState.UPDATED if changed else ResolutionState.NO_UPDATES, validation,
    )


def _update_argv(context: OperationContext) -> list[str]:
    if isinstance(context.target, DependencyTarget):
        return ["uv", "lock", "--upgrade-package", context.target.package]
    return ["uv", "lock", "--upgrade"]


def _validation_outcome(validation, policy, changed: bool):
    if validation.tests is CheckState.FAILED:
        return ReasonCode.TESTS_FAILED, Verdict.FAILED
    if validation.security_audit is AuditState.VULNERABILITIES_FOUND and policy.values.fail_on_audit:
        return ReasonCode.VULNERABILITIES_FOUND, Verdict.FAILED
    if validation.security_audit is AuditState.UNAVAILABLE and policy.values.require_audit:
        return ReasonCode.AUDIT_UNAVAILABLE, Verdict.FAILED
    if (
        validation.environment_sync is CheckState.FAILED
        or validation.lockfile is ValidationState.INVALID
        or validation.environment is ValidationState.INVALID
    ):
        return ReasonCode.VERIFICATION_FAILED, Verdict.FAILED
    if changed:
        return ReasonCode.DEPENDENCIES_UPDATED, Verdict.UPDATED
    return ReasonCode.NO_UPDATES, Verdict.UNCHANGED

def _finish(
    context,
    started,
    before,
    policy,
    old_lock,
    before_head,
    returncode,
    stdout,
    stderr,
    reason,
    verdict,
    resolution,
    validation,
):
    lock_path = context.repository / "uv.lock"
    changed = old_lock != (lock_path.read_bytes() if lock_path.is_file() else None)
    after = fingerprint(context.repository, context.cancel_requested)
    after_head = head(context.repository, context.cancel_requested)
    visible = changed_files(context.repository, context.cancel_requested)
    unexpected = [name for name in visible if name != "uv.lock"]
    git = GitResult(
        branch_state=after.branch_state,
        branch=after.branch,
        initial_state=before.worktree_state,
        final_state=(
            GitFinalState.UNEXPECTED_CHANGES
            if unexpected
            else GitFinalState.CHANGED_BY_UPDATE
            if changed
            else GitFinalState.CLEAN
        ),
        head_before=before_head,
        head_after=after_head,
        head_invariant=InvariantState.PASSED if before_head == after_head else InvariantState.FAILED,
        worktree_invariant=InvariantState.PASSED if not unexpected else InvariantState.FAILED,
        unexpected_files=unexpected,
    )
    if git.head_invariant is InvariantState.FAILED:
        reason, verdict, returncode = ReasonCode.GIT_POSITION_CHANGED, Verdict.FAILED, 1
    elif git.worktree_invariant is InvariantState.FAILED:
        reason, verdict, returncode = ReasonCode.UNEXPECTED_FILE_CHANGES, Verdict.FAILED, 1
    report = OperationReport(
        action=context.action,
        target=context.target,
        provenance=provenance(context, started, before, after, policy),
        repository=context.identity,
        execution_status=ExecutionStatus.COMPLETED if verdict.successful else ExecutionStatus.FAILED,
        repository_verdict=verdict,
        reason_code=reason,
        scope=FleetScope.INCLUDED,
        policy=policy,
        git=git,
        dependencies=DependencyResult(
            resolution=resolution,
            pyproject_toml=FileState.UNCHANGED,
            uv_lock=FileState.CHANGED if changed else FileState.UNCHANGED,
            lock_drift=LockDriftState.NONE,
            standard_snapshot=SnapshotState.NOT_RUN,
        ),
        validation=validation,
    )
    return execution(returncode, stdout, stderr, report)
