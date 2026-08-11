from __future__ import annotations

from uv_fleet.core.models.operation import DependencyResult, GitResult, OperationReport
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import (
    ExecutionStatus,
    FileState,
    FleetScope,
    GitFinalState,
    InvariantState,
    LockDriftState,
    SnapshotState,
)
from uv_fleet.engine.context import OperationContext
from uv_fleet.engine.git import changed_files, fingerprint, head
from uv_fleet.engine.operations.command_execution import run_operation_command
from uv_fleet.engine.operations.update_outcome import UpdateEvidence, classify_update_outcome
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

    resolved = run_operation_command(
        context.repository,
        *_update_argv(context),
        timeout=context.timeout_seconds,
        cancel_requested=context.cancel_requested,
    )

    validation = None
    validation_out = ""
    validation_err = ""
    validation_attempted = False
    if resolved.returncode == 0:
        unexpected = [
            name
            for name in changed_files(context.repository, context.cancel_requested)
            if name != "uv.lock"
        ]
        if not unexpected:
            validation_attempted = True
            validation, validation_out, validation_err = validate_repository(
                context.repository, policy, context.cancel_requested
            )

    return _finish(
        context=context,
        started=started,
        before=before,
        policy=policy,
        old_lock=old_lock,
        before_head=before_head,
        command_returncode=resolved.returncode,
        stdout="\n".join(part for part in (resolved.stdout, validation_out) if part),
        stderr="\n".join(part for part in (resolved.stderr, validation_err) if part),
        validation=validation,
        validation_attempted=validation_attempted,
    )


def _update_argv(context: OperationContext) -> list[str]:
    if isinstance(context.target, DependencyTarget):
        return ["uv", "lock", "--upgrade-package", context.target.package]
    return ["uv", "lock", "--upgrade"]


def _finish(
    *,
    context: OperationContext,
    started,
    before,
    policy,
    old_lock: bytes | None,
    before_head: str | None,
    command_returncode: int,
    stdout: str,
    stderr: str,
    validation,
    validation_attempted: bool,
):
    lock_path = context.repository / "uv.lock"
    changed = old_lock != (lock_path.read_bytes() if lock_path.is_file() else None)
    after = fingerprint(context.repository, context.cancel_requested)
    after_head = head(context.repository, context.cancel_requested)
    visible = changed_files(context.repository, context.cancel_requested)
    unexpected = [name for name in visible if name != "uv.lock"]
    git = _git_result(before, before_head, after, after_head, changed, unexpected)
    outcome = classify_update_outcome(
        UpdateEvidence(
            command_returncode=command_returncode,
            changed=changed,
            validation=validation,
            validation_attempted=validation_attempted,
            policy=policy,
            head_invariant=git.head_invariant,
            worktree_invariant=git.worktree_invariant,
        )
    )
    report = OperationReport(
        action=context.action,
        target=context.target,
        provenance=provenance(context, started, before, after, policy),
        repository=context.identity,
        execution_status=(
            ExecutionStatus.COMPLETED if outcome.verdict.successful else ExecutionStatus.FAILED
        ),
        repository_verdict=outcome.verdict,
        reason_code=outcome.reason,
        scope=FleetScope.INCLUDED,
        policy=policy,
        git=git,
        dependencies=DependencyResult(
            resolution=outcome.resolution,
            pyproject_toml=FileState.UNCHANGED,
            uv_lock=FileState.CHANGED if changed else FileState.UNCHANGED,
            lock_drift=LockDriftState.NONE,
            standard_snapshot=SnapshotState.NOT_RUN,
        ),
        validation=validation,
    )
    return execution(outcome.returncode, stdout, stderr, report)


def _git_result(before, before_head, after, after_head, changed: bool, unexpected: list[str]) -> GitResult:
    return GitResult(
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
