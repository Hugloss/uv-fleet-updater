from __future__ import annotations

import os
import re
import shlex
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.models.enums import (
    CheckState,
    ExecutionStatus,
    FleetScope,
    OperationAction,
    PythonCampaignMode,
    ResolutionState,
    ValidationState,
    Verdict,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import (
    DependencyResult,
    OperationExecution,
    OperationReport,
    PythonRuntimeResult,
    ValidationResult,
)
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyGroupTarget, OperationTarget, PythonTarget
from uv_fleet.core.ports.operation_runner import OperationCancelledError
from uv_fleet.core.time import utc_now
from uv_fleet.integrations.commands import CommandCancelledError, CommandResult, run_command

_REQUIRES_SIMPLE = re.compile(r'(?m)^(\s*requires-python\s*=\s*["\'])>=\s*([^,"\']+)([^"\']*)(["\']\s*)$')


class CampaignRunner:
    """Typed Python/group campaign adapter used by the capability kernel."""

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None,
        target: OperationTarget | None,
        cancel_requested: Callable[[], bool] | None,
    ) -> OperationExecution:
        if not isinstance(target, (PythonTarget, DependencyGroupTarget)):
            raise RuntimeError("Campaign runner requires a Python or dependency-group target")
        if action is OperationAction.PREPARE_REVIEW:
            return self._prepare_review(repository, target, fleet_run_id=fleet_run_id)
        if action is not OperationAction.PLAN and action is not OperationAction.UPDATE:
            raise RuntimeError(f"Unsupported campaign action: {action.value}")
        return self._campaign(
            repository,
            action,
            target,
            fleet_run_id=fleet_run_id,
            cancel_requested=cancel_requested,
        )

    def _campaign(
        self,
        repository: Path,
        action: OperationAction,
        target: PythonTarget | DependencyGroupTarget,
        *,
        fleet_run_id: str | None,
        cancel_requested: Callable[[], bool] | None,
    ) -> OperationExecution:
        identity = RepositoryIdentity(name=repository.name, path=repository)
        operation_id = new_operation_id()
        started_at = utc_now()
        before = _campaign_files(repository, target)
        try:
            result = self._execute(repository, action, target, cancel_requested)
        except CommandCancelledError as exc:
            raise OperationCancelledError(str(exc)) from exc
        after = _campaign_files(repository, target)
        changed = before != after
        success = result.returncode == 0
        if success and action is OperationAction.UPDATE:
            validation = _validate(repository, target, cancel_requested)
            success = validation.lockfile is ValidationState.VALID and validation.tests is CheckState.PASSED
        else:
            validation = ValidationResult()
        if success:
            verdict = Verdict.UPDATED if action is OperationAction.UPDATE and changed else Verdict.READY
            if action is OperationAction.UPDATE and not changed:
                verdict = Verdict.UNCHANGED
            reason = ReasonCode.DEPENDENCIES_UPDATED if changed else ReasonCode.NO_UPDATES
            if action is OperationAction.PLAN:
                reason = ReasonCode.READY
        else:
            verdict = Verdict.FAILED
            reason = ReasonCode.TESTS_FAILED if validation.tests is CheckState.FAILED else ReasonCode.OPERATION_FAILED
        dependencies = DependencyResult(
            resolution=(
                ResolutionState.PLAN_COMPLETED
                if success and action is OperationAction.PLAN
                else ResolutionState.UPDATED
                if success and action is OperationAction.UPDATE and changed
                else ResolutionState.NO_UPDATES
                if success
                else ResolutionState.PLAN_FAILED
                if action is OperationAction.PLAN
                else ResolutionState.FAILED
            ),
        )
        report = _campaign_report(
            identity=identity,
            operation_id=operation_id,
            fleet_run_id=fleet_run_id,
            started_at=started_at,
            action=action,
            target=target,
            success=success,
            verdict=verdict,
            reason=reason,
            dependencies=dependencies,
            validation=validation,
        )
        return OperationExecution(
            returncode=0 if success else (result.returncode or 1),
            stdout=result.stdout,
            stderr=result.stderr,
            report=report,
        )

    def _execute(
        self,
        repository: Path,
        action: OperationAction,
        target: PythonTarget | DependencyGroupTarget,
        cancel_requested: Callable[[], bool] | None,
    ) -> CommandResult:
        if isinstance(target, DependencyGroupTarget):
            argv = ["uv", "lock", "--upgrade-group", target.group]
            if action is OperationAction.PLAN:
                argv.append("--dry-run")
            return run_command(*argv, cwd=repository, timeout=3600, cancel_requested=cancel_requested)
        if action is OperationAction.PLAN:
            return self._plan_python(repository, target, cancel_requested)
        if target.mode is PythonCampaignMode.DEVELOPMENT:
            pin = run_command("uv", "python", "pin", target.version, cwd=repository, timeout=120, cancel_requested=cancel_requested)
            if pin.returncode != 0:
                return pin
        else:
            try:
                _update_requires_python(repository / "pyproject.toml", target.version)
            except ValueError as exc:
                return CommandResult(2, "", str(exc))
        return run_command("uv", "lock", "--python", target.version, cwd=repository, timeout=3600, cancel_requested=cancel_requested)

    @staticmethod
    def _plan_python(
        repository: Path,
        target: PythonTarget,
        cancel_requested: Callable[[], bool] | None,
    ) -> CommandResult:
        if target.mode is PythonCampaignMode.DEVELOPMENT:
            return run_command(
                "uv", "sync", "--dry-run", "--python", target.version,
                cwd=repository, timeout=3600, cancel_requested=cancel_requested,
            )
        with tempfile.TemporaryDirectory(prefix="uv-fleet-python-plan-") as temporary:
            candidate = Path(temporary) / repository.name
            shutil.copytree(repository, candidate, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__"))
            try:
                _update_requires_python(candidate / "pyproject.toml", target.version)
            except ValueError as exc:
                return CommandResult(2, "", str(exc))
            return run_command(
                "uv", "lock", "--python", target.version, "--dry-run",
                cwd=candidate, timeout=3600, cancel_requested=cancel_requested,
            )

    @staticmethod
    def _prepare_review(
        repository: Path,
        target: PythonTarget | DependencyGroupTarget,
        *,
        fleet_run_id: str | None,
    ) -> OperationExecution:
        identity = RepositoryIdentity(name=repository.name, path=repository)
        operation_id = new_operation_id()
        started_at = utc_now()
        expected = {"uv.lock"}
        if isinstance(target, PythonTarget):
            expected.add(".python-version" if target.mode is PythonCampaignMode.DEVELOPMENT else "pyproject.toml")
            label = f"python-{target.version.replace('.', '-') }"
            message = f"chore(python): target Python {target.version}"
        else:
            label = f"group-{target.group}"
            message = f"chore(deps): update {target.group} dependency group"
        status = run_command("git", "status", "--porcelain", cwd=repository)
        changed = {_status_path(line) for line in status.stdout.splitlines() if line.strip()}
        unexpected = changed - expected
        success = status.returncode == 0 and bool(changed) and not unexpected
        stdout = status.stdout
        stderr = ""
        if success:
            suffix = (fleet_run_id or operation_id).split("-")[-1][:8]
            branch = f"chore/uv-fleet/{label}-{suffix}"
            for argv in (
                ("git", "switch", "-c", branch),
                ("git", "add", *sorted(changed)),
                ("git", "diff", "--cached", "--check"),
                ("git", "commit", "-m", message),
            ):
                result = run_command(*argv, cwd=repository, timeout=120)
                stdout = result.stdout
                stderr = result.stderr
                if result.returncode != 0:
                    success = False
                    break
        report = OperationReport(
            action=OperationAction.PREPARE_REVIEW,
            target=target,
            provenance=OperationProvenance(
                operation_id=operation_id,
                fleet_run_id=fleet_run_id,
                started_at=started_at,
                finished_at=utc_now(),
                repository_id=identity.repository_id,
                before=None,
                after=None,
            ),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED if success else ExecutionStatus.FAILED,
            repository_verdict=Verdict.READY if success else Verdict.FAILED,
            reason_code=ReasonCode.REVIEW_PREPARED if success else ReasonCode.UNEXPECTED_FILE_CHANGES,
            scope=FleetScope.INCLUDED,
        )
        return OperationExecution(returncode=0 if success else 1, stdout=stdout, stderr=stderr, report=report)


def _campaign_report(
    *,
    identity: RepositoryIdentity,
    operation_id: str,
    fleet_run_id: str | None,
    started_at,
    action: OperationAction,
    target: PythonTarget | DependencyGroupTarget,
    success: bool,
    verdict: Verdict,
    reason: ReasonCode,
    dependencies: DependencyResult,
    validation: ValidationResult,
) -> OperationReport:
    return OperationReport(
        action=action,
        target=target,
        provenance=OperationProvenance(
            operation_id=operation_id,
            fleet_run_id=fleet_run_id,
            started_at=started_at,
            finished_at=utc_now(),
            repository_id=identity.repository_id,
            before=None,
            after=None,
        ),
        repository=identity,
        execution_status=ExecutionStatus.COMPLETED if success else ExecutionStatus.FAILED,
        repository_verdict=verdict,
        reason_code=reason,
        scope=FleetScope.INCLUDED,
        python=_python_result(identity.path, target) if isinstance(target, PythonTarget) else None,
        dependencies=dependencies,
        validation=validation,
    )


def _validate(
    repository: Path,
    target: PythonTarget | DependencyGroupTarget,
    cancel_requested: Callable[[], bool] | None,
) -> ValidationResult:
    lock = run_command("uv", "lock", "--check", cwd=repository, timeout=600, cancel_requested=cancel_requested)
    if lock.returncode != 0:
        return ValidationResult(lockfile=ValidationState.INVALID, tests=CheckState.NOT_RUN)
    test_argv = shlex.split(os.environ.get("UV_FLEET_TEST_COMMAND", "uv run --locked pytest"))
    if isinstance(target, PythonTarget):
        # Ensure the verification process uses the requested interpreter.
        if test_argv[:2] == ["uv", "run"]:
            test_argv[2:2] = ["--python", target.version]
    tests = run_command(*test_argv, cwd=repository, timeout=3600, cancel_requested=cancel_requested)
    return ValidationResult(
        lockfile=ValidationState.VALID,
        tests=CheckState.PASSED if tests.returncode == 0 else CheckState.FAILED,
    )


def _update_requires_python(path: Path, version: str) -> None:
    text = path.read_text(encoding="utf-8")
    match = _REQUIRES_SIMPLE.search(text)
    if match is None:
        raise ValueError("requires-python must be a simple >= lower bound (optionally with an upper bound) for automatic migration")
    suffix = match.group(3)
    replacement = f"{match.group(1)}>={version}{suffix}{match.group(4)}"
    path.write_text(text[: match.start()] + replacement + text[match.end() :], encoding="utf-8")


def _campaign_files(repository: Path, target: PythonTarget | DependencyGroupTarget) -> tuple[bytes | None, ...]:
    names = ["uv.lock"]
    if isinstance(target, PythonTarget):
        names.append(".python-version" if target.mode is PythonCampaignMode.DEVELOPMENT else "pyproject.toml")
    return tuple((repository / name).read_bytes() if (repository / name).is_file() else None for name in names)


def _python_result(repository: Path, target: PythonTarget) -> PythonRuntimeResult:
    pyproject = (repository / "pyproject.toml").read_text(encoding="utf-8") if (repository / "pyproject.toml").is_file() else ""
    match = _REQUIRES_SIMPLE.search(pyproject)
    requires = f">={match.group(2)}{match.group(3)}" if match else None
    pin_path = repository / ".python-version"
    pin = pin_path.read_text(encoding="utf-8").strip() if pin_path.is_file() else None
    return PythonRuntimeResult(requires=requires, pin=pin, selected=target.version)


def _status_path(line: str) -> str:
    value = line[3:].strip()
    if " -> " in value:
        value = value.split(" -> ", 1)[1]
    return value.strip('"')
