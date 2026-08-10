from __future__ import annotations

import re
import shlex
from collections.abc import Callable
from pathlib import Path

from uv_fleet import __version__
from uv_fleet.core.models.operation import (
    GitResult,
    PythonRuntimeResult,
    ReadinessChecks,
    ToolchainResult,
    ValidationResult,
)
from uv_fleet.core.policy import MIN_UV_VERSION
from uv_fleet.core.vocabulary import (
    AuditState,
    CheckState,
    GitFinalState,
    InvariantState,
    LockPresenceState,
    PythonPinReadiness,
    ReadinessCheckState,
    RemoteState,
    UvCompatibilityState,
    ValidationState,
    WorktreeState,
)
from uv_fleet.engine import git as git_ops
from uv_fleet.engine.command import CommandCancelledError, CommandResult, executable, run_command
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.engine.project import project_python

Cancel = Callable[[], bool] | None


def command(
    repository: Path,
    *argv: str,
    timeout: float = 3600.0,
    cancel_requested: Cancel = None,
) -> CommandResult:
    try:
        return run_command(*argv, cwd=repository, timeout=timeout, cancel_requested=cancel_requested)
    except CommandCancelledError as exc:
        raise OperationCancelledError(str(exc)) from exc


def toolchain(repository: Path, cancel_requested: Cancel = None) -> ToolchainResult:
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


def readiness(repository: Path, policy, cancel_requested: Cancel = None) -> tuple[ReadinessChecks, GitResult, PythonRuntimeResult, ToolchainResult]:
    tools = toolchain(repository, cancel_requested)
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
    default_branch = None
    if upstream and "/" in upstream:
        default_branch = upstream.split("/", 1)[1]
    checks = ReadinessChecks(
        project=ReadinessCheckState.READY if (repository / "pyproject.toml").is_file() else ReadinessCheckState.NOT_READY,
        tools=ReadinessCheckState.READY if tools.uv_status is UvCompatibilityState.COMPATIBLE and executable("git") else ReadinessCheckState.NOT_READY,
        working_tree=worktree,
        branch_state=branch_state,
        branch=branch_name,
        default_branch=default_branch,
        remote_name=remote_name,
        remote_state=remote,
        uv_lock=LockPresenceState.PRESENT if (repository / "uv.lock").is_file() else LockPresenceState.MISSING,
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
        worktree_invariant=InvariantState.PASSED if worktree is WorktreeState.CLEAN else InvariantState.FAILED,
    )
    return checks, git, PythonRuntimeResult(requires=requires, pin=pin, selected=None), tools


def validate_repository(repository: Path, policy, cancel_requested: Cancel = None) -> tuple[ValidationResult, str, str]:
    stdout: list[str] = []
    stderr: list[str] = []

    sync = command(repository, "uv", "sync", "--locked", cancel_requested=cancel_requested)
    _capture(sync, stdout, stderr)
    if sync.returncode != 0:
        return ValidationResult(environment_sync=CheckState.FAILED), "\n".join(stdout), "\n".join(stderr)

    lock = command(repository, "uv", "lock", "--check", cancel_requested=cancel_requested)
    _capture(lock, stdout, stderr)
    if lock.returncode != 0:
        return (
            ValidationResult(environment_sync=CheckState.PASSED, lockfile=ValidationState.INVALID),
            "\n".join(stdout),
            "\n".join(stderr),
        )

    environment = command(repository, "uv", "sync", "--check", cancel_requested=cancel_requested)
    _capture(environment, stdout, stderr)
    environment_state = ValidationState.VALID if environment.returncode == 0 else ValidationState.INVALID

    audit_state = AuditState.SKIPPED
    if policy.values.require_audit:
        audit = command(
            repository,
            "uv",
            "--preview-features",
            "audit-command",
            "audit",
            timeout=float(policy.values.audit_timeout_seconds),
            cancel_requested=cancel_requested,
        )
        _capture(audit, stdout, stderr)
        if audit.returncode == 0:
            audit_state = AuditState.PASSED
        elif "vulnerab" in (audit.stdout + audit.stderr).lower():
            audit_state = AuditState.VULNERABILITIES_FOUND
        else:
            audit_state = AuditState.UNAVAILABLE

    test_argv = shlex.split(policy.values.test_command)
    tests = command(repository, *test_argv, cancel_requested=cancel_requested)
    _capture(tests, stdout, stderr)
    return (
        ValidationResult(
            environment_sync=CheckState.PASSED,
            lockfile=ValidationState.VALID,
            environment=environment_state,
            security_audit=audit_state,
            tests=CheckState.PASSED if tests.returncode == 0 else CheckState.FAILED,
        ),
        "\n".join(part for part in stdout if part),
        "\n".join(part for part in stderr if part),
    )


def _capture(result: CommandResult, stdout: list[str], stderr: list[str]) -> None:
    if result.stdout:
        stdout.append(result.stdout)
    if result.stderr:
        stderr.append(result.stderr)


def _version_output(repository: Path, executable_name: str, cancel_requested: Cancel) -> str | None:
    if executable(executable_name) is None:
        return None
    result = command(repository, executable_name, "--version", timeout=10.0, cancel_requested=cancel_requested)
    return result.stdout or result.stderr or None


def _version_tuple(value: str) -> tuple[int, int, int]:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", value)
    if match is None:
        return (0, 0, 0)
    major, minor, patch = match.groups(default="0")
    return int(major), int(minor), int(patch)
