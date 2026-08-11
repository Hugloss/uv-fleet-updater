from __future__ import annotations

import shlex
from pathlib import Path

from uv_fleet.core.models.operation import ValidationResult
from uv_fleet.core.models.policy import PolicySnapshot
from uv_fleet.core.vocabulary import AuditState, CheckState, ValidationState
from uv_fleet.engine.command import CommandResult
from uv_fleet.engine.operations.command_execution import Cancel, run_operation_command


def validate_repository(
    repository: Path,
    policy: PolicySnapshot,
    cancel_requested: Cancel = None,
) -> tuple[ValidationResult, str, str]:
    output = _ValidationOutput()

    sync = run_operation_command(
        repository, "uv", "sync", "--locked", cancel_requested=cancel_requested
    )
    output.capture(sync)
    if sync.returncode != 0:
        return ValidationResult(environment_sync=CheckState.FAILED), output.stdout(), output.stderr()

    lock = run_operation_command(
        repository, "uv", "lock", "--check", cancel_requested=cancel_requested
    )
    output.capture(lock)
    if lock.returncode != 0:
        return (
            ValidationResult(environment_sync=CheckState.PASSED, lockfile=ValidationState.INVALID),
            output.stdout(),
            output.stderr(),
        )

    environment = run_operation_command(
        repository, "uv", "sync", "--check", cancel_requested=cancel_requested
    )
    output.capture(environment)
    environment_state = (
        ValidationState.VALID if environment.returncode == 0 else ValidationState.INVALID
    )

    audit_state = AuditState.SKIPPED
    if policy.values.require_audit:
        audit = run_operation_command(
            repository,
            "uv",
            "--preview-features",
            "audit-command",
            "audit",
            timeout=float(policy.values.audit_timeout_seconds),
            cancel_requested=cancel_requested,
        )
        output.capture(audit)
        if audit.returncode == 0:
            audit_state = AuditState.PASSED
        elif "vulnerab" in (audit.stdout + audit.stderr).lower():
            audit_state = AuditState.VULNERABILITIES_FOUND
        else:
            audit_state = AuditState.UNAVAILABLE

    tests = run_operation_command(
        repository,
        *shlex.split(policy.values.test_command),
        cancel_requested=cancel_requested,
    )
    output.capture(tests)
    return (
        ValidationResult(
            environment_sync=CheckState.PASSED,
            lockfile=ValidationState.VALID,
            environment=environment_state,
            security_audit=audit_state,
            tests=CheckState.PASSED if tests.returncode == 0 else CheckState.FAILED,
        ),
        output.stdout(),
        output.stderr(),
    )


class _ValidationOutput:
    def __init__(self) -> None:
        self._stdout: list[str] = []
        self._stderr: list[str] = []

    def capture(self, result: CommandResult) -> None:
        if result.stdout:
            self._stdout.append(result.stdout)
        if result.stderr:
            self._stderr.append(result.stderr)

    def stdout(self) -> str:
        return "\n".join(part for part in self._stdout if part)

    def stderr(self) -> str:
        return "\n".join(part for part in self._stderr if part)
