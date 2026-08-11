from __future__ import annotations

import os
import shlex
from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.models.operation import ValidationResult
from uv_fleet.core.models.target import DependencyGroupTarget, PythonTarget
from uv_fleet.core.vocabulary import CheckState, ValidationState
from uv_fleet.engine.command import run_command


def validate_campaign(
    repository: Path,
    target: PythonTarget | DependencyGroupTarget,
    cancel_requested: Callable[[], bool] | None,
) -> ValidationResult:
    lock = run_command(
        "uv", "lock", "--check", cwd=repository, timeout=600, cancel_requested=cancel_requested
    )
    if lock.returncode != 0:
        return ValidationResult(lockfile=ValidationState.INVALID, tests=CheckState.NOT_RUN)
    test_argv = shlex.split(os.environ.get("UV_FLEET_TEST_COMMAND", "uv run --locked pytest"))
    if isinstance(target, PythonTarget) and test_argv[:2] == ["uv", "run"]:
        test_argv[2:2] = ["--python", target.version]
    tests = run_command(
        *test_argv, cwd=repository, timeout=3600, cancel_requested=cancel_requested
    )
    return ValidationResult(
        lockfile=ValidationState.VALID,
        tests=CheckState.PASSED if tests.returncode == 0 else CheckState.FAILED,
    )
