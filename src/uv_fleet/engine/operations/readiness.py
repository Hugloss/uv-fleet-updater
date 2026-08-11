from __future__ import annotations

import re
from pathlib import Path

from uv_fleet import __version__
from uv_fleet.core.models.operation import GitResult, PythonRuntimeResult, ReadinessChecks, ToolchainResult
from uv_fleet.core.models.policy import PolicySnapshot
from uv_fleet.core.policy import MIN_UV_VERSION
from uv_fleet.core.vocabulary import (
    GitFinalState,
    InvariantState,
    LockPresenceState,
    PythonPinReadiness,
    ReadinessCheckState,
    UvCompatibilityState,
    WorktreeState,
)
from uv_fleet.engine import git as git_ops
from uv_fleet.engine.command import executable
from uv_fleet.engine.operations.command_execution import Cancel, run_operation_command
from uv_fleet.engine.project import project_python


def readiness(repository: Path, policy: PolicySnapshot, cancel_requested: Cancel = None) -> tuple[
    ReadinessChecks,
    GitResult,
    PythonRuntimeResult,
    ToolchainResult,
]:
    tools = _toolchain(repository, cancel_requested)
    branch_state, branch_name = git_ops.branch(repository, cancel_requested)
    worktree = git_ops.worktree_state(repository, cancel_requested)
    requires, pin = project_python(repository)
    pin_state = (
        PythonPinReadiness.PRESENT
        if pin
        else PythonPinReadiness.REQUIRED_MISSING
        if policy.values.require_python_pin
        else PythonPinReadiness.OPTIONAL
    )
    remote_name, upstream, remote = git_ops.remote_state(
        repository,
        require_remote=policy.values.require_remote,
        cancel_requested=cancel_requested,
    )
    default_branch = upstream.split("/", 1)[1] if upstream and "/" in upstream else None
    checks = ReadinessChecks(
        project=(
            ReadinessCheckState.READY
            if (repository / "pyproject.toml").is_file()
            else ReadinessCheckState.NOT_READY
        ),
        tools=(
            ReadinessCheckState.READY
            if tools.uv_status is UvCompatibilityState.COMPATIBLE and executable("git")
            else ReadinessCheckState.NOT_READY
        ),
        working_tree=worktree,
        branch_state=branch_state,
        branch=branch_name,
        default_branch=default_branch,
        remote_name=remote_name,
        remote_state=remote,
        uv_lock=(
            LockPresenceState.PRESENT
            if (repository / "uv.lock").is_file()
            else LockPresenceState.MISSING
        ),
        python_pin=pin_state,
    )
    git = GitResult(
        branch_state=branch_state,
        branch=branch_name,
        initial_state=worktree,
        remote_name=remote_name,
        default_branch=default_branch,
        remote_state=remote,
        final_state=(
            GitFinalState.NOT_GIT
            if worktree is WorktreeState.NOT_GIT
            else GitFinalState.CLEAN
            if worktree is WorktreeState.CLEAN
            else GitFinalState.DIRTY
        ),
        head_before=git_ops.head(repository, cancel_requested),
        head_after=git_ops.head(repository, cancel_requested),
        head_invariant=InvariantState.NOT_RUN,
        worktree_invariant=(
            InvariantState.PASSED if worktree is WorktreeState.CLEAN else InvariantState.FAILED
        ),
    )
    return checks, git, PythonRuntimeResult(requires=requires, pin=pin, selected=None), tools


def _toolchain(repository: Path, cancel_requested: Cancel) -> ToolchainResult:
    uv_version = _version_output(repository, "uv", cancel_requested)
    git_version = _version_output(repository, "git", cancel_requested)
    python_version = _version_output(repository, "python3", cancel_requested)
    if executable("uv") is None:
        uv_status = UvCompatibilityState.MISSING
    elif uv_version is None:
        uv_status = UvCompatibilityState.UNKNOWN
    else:
        uv_status = (
            UvCompatibilityState.COMPATIBLE
            if _version_tuple(uv_version) >= _version_tuple(MIN_UV_VERSION)
            else UvCompatibilityState.TOO_OLD
        )
    return ToolchainResult(
        uv_fleet_updater=__version__,
        uv=uv_version,
        uv_status=uv_status,
        git=git_version,
        python=python_version,
    )


def _version_output(repository: Path, executable_name: str, cancel_requested: Cancel) -> str | None:
    if executable(executable_name) is None:
        return None
    result = run_operation_command(
        repository,
        executable_name,
        "--version",
        timeout=10.0,
        cancel_requested=cancel_requested,
    )
    return result.stdout or result.stderr or None


def _version_tuple(value: str) -> tuple[int, int, int]:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", value)
    if match is None:
        return (0, 0, 0)
    major, minor, patch = match.groups(default="0")
    return int(major), int(minor), int(patch)
