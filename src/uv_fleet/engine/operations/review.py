from __future__ import annotations

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import GitResult, OperationReport
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import ExecutionStatus, FleetScope, GitFinalState, InvariantState, Verdict
from uv_fleet.engine.context import OperationContext
from uv_fleet.engine.git import branch, changed_files, fingerprint, head, worktree_state
from uv_fleet.engine.operations.command_execution import run_operation_command
from uv_fleet.engine.project import policy_snapshot
from uv_fleet.engine.reporting import execution, provenance


def run(context: OperationContext):
    started = utc_now()
    before = fingerprint(context.repository, context.cancel_requested)
    policy = policy_snapshot(context.repository)
    if changed_files(context.repository, context.cancel_requested) != ["uv.lock"]:
        return _report(
            context, started, before, policy, 1, "",
            "Prepare review requires uv.lock to be the only changed file",
            ReasonCode.UNEXPECTED_FILE_CHANGES, Verdict.FAILED, None, None,
        )
    diff_check = run_operation_command(
        context.repository, "git", "diff", "--check", "--", "uv.lock",
        timeout=30.0, cancel_requested=context.cancel_requested,
    )
    if diff_check.returncode != 0:
        return _report(
            context, started, before, policy, diff_check.returncode, diff_check.stdout, diff_check.stderr,
            ReasonCode.VERIFICATION_FAILED, Verdict.FAILED, None, None,
        )
    review_branch, message = _review_identity(context)
    result = _create_review_commit(context, review_branch, message)
    if result[0] != 0:
        return _report(
            context, started, before, policy, result[0], result[1], result[2],
            ReasonCode.OPERATION_FAILED, Verdict.FAILED, review_branch, None,
        )
    return _report(
        context, started, before, policy, 0, result[1], "", ReasonCode.REVIEW_PREPARED,
        Verdict.UPDATED, review_branch, head(context.repository, context.cancel_requested),
    )


def _review_identity(context: OperationContext) -> tuple[str, str]:
    suffix = (context.fleet_run_id or context.operation_id).split("-")[-1][:8]
    label = context.target.package if isinstance(context.target, DependencyTarget) else "dependencies"
    branch_name = f"chore/uv-fleet/{label}-{suffix}"
    message = (
        f"chore(deps): update {context.target.package}"
        if isinstance(context.target, DependencyTarget)
        else "chore(deps): update dependencies"
    )
    return branch_name, message


def _create_review_commit(context: OperationContext, review_branch: str, message: str) -> tuple[int, str, str]:
    outputs: list[str] = []
    for argv in (
        ("git", "switch", "-c", review_branch),
        ("git", "add", "uv.lock"),
        ("git", "diff", "--cached", "--check"),
        ("git", "commit", "-m", message),
    ):
        result = run_operation_command(
            context.repository, *argv, timeout=120.0, cancel_requested=context.cancel_requested
        )
        if result.stdout or result.stderr:
            outputs.append(result.stdout or result.stderr)
        if result.returncode != 0:
            return result.returncode, "\n".join(outputs), result.stderr
    return 0, "\n".join(outputs), ""

def _report(
    context,
    started,
    before,
    policy,
    returncode,
    stdout,
    stderr,
    reason,
    verdict,
    review_branch,
    commit,
):
    after = fingerprint(context.repository, context.cancel_requested)
    current_branch = branch(context.repository, context.cancel_requested)[1]
    git = GitResult(
        branch_state=after.branch_state,
        branch=current_branch or review_branch,
        initial_state=before.worktree_state,
        final_state=(
            GitFinalState.CLEAN
            if not changed_files(context.repository, context.cancel_requested)
            else GitFinalState.UNEXPECTED_CHANGES
        ),
        head_before=before.head_sha,
        head_after=commit or after.head_sha,
        head_invariant=InvariantState.PASSED,
        worktree_invariant=(
            InvariantState.PASSED
            if not changed_files(context.repository, context.cancel_requested)
            else InvariantState.FAILED
        ),
    )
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
    )
    return execution(returncode, stdout, stderr, report)
