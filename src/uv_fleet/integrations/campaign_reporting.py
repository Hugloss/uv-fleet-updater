from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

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
from uv_fleet.core.models.target import DependencyGroupTarget, PythonTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import (
    CheckState,
    ExecutionStatus,
    FleetScope,
    OperationAction,
    ResolutionState,
    ValidationState,
    Verdict,
)
from uv_fleet.engine.command import CommandResult

_REQUIRES_SIMPLE = re.compile(r'(?m)^(\s*requires-python\s*=\s*["\'])>=\s*([^,"\']+)([^"\']*)(["\']\s*)$')


def build_campaign_execution(
    *,
    identity: RepositoryIdentity,
    operation_id: str,
    fleet_run_id: str | None,
    started_at: datetime,
    action: OperationAction,
    target: PythonTarget | DependencyGroupTarget,
    result: CommandResult,
    changed: bool,
    validation: ValidationResult,
) -> OperationExecution:
    success = result.returncode == 0
    if action is OperationAction.UPDATE:
        success = success and validation.lockfile is ValidationState.VALID and validation.tests is CheckState.PASSED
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
    report = OperationReport(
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
        python=python_runtime_result(identity.path, target) if isinstance(target, PythonTarget) else None,
        dependencies=dependencies,
        validation=validation,
    )
    return OperationExecution(
        returncode=0 if success else (result.returncode or 1),
        stdout=result.stdout,
        stderr=result.stderr,
        report=report,
    )


def python_runtime_result(repository: Path, target: PythonTarget) -> PythonRuntimeResult:
    pyproject_path = repository / "pyproject.toml"
    pyproject = pyproject_path.read_text(encoding="utf-8") if pyproject_path.is_file() else ""
    match = _REQUIRES_SIMPLE.search(pyproject)
    requires = f">={match.group(2)}{match.group(3)}" if match else None
    pin_path = repository / ".python-version"
    pin = pin_path.read_text(encoding="utf-8").strip() if pin_path.is_file() else None
    return PythonRuntimeResult(requires=requires, pin=pin, selected=target.version)
