from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.models.enums import (
    ExecutionStatus,
    FleetScope,
    OperationAction,
    OperationDiagnosticCode,
    Verdict,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationDiagnostic, OperationExecution, OperationReport
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.core.ports.operation_runner import OperationCancelledError
from uv_fleet.core.policy import DEFAULT_ENGINE_ENV
from uv_fleet.core.time import utc_now
from uv_fleet.integrations.commands import CommandCancelledError, CommandResult, run_command

ENGINE_SCRIPT = Path(__file__).resolve().parents[1] / "engine" / "uv-fleet-updater.sh"
DEFAULT_OPERATION_TIMEOUT_SECONDS = 3600.0


class EngineRunner:
    """Adapter that turns the deterministic shell engine into one canonical result model."""

    def __init__(self, timeout_seconds: float = DEFAULT_OPERATION_TIMEOUT_SECONDS) -> None:
        self._timeout_seconds = timeout_seconds

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        target: DependencyTarget | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        resolved = repository.expanduser().resolve()
        operation_id = new_operation_id()
        started_at = utc_now()
        with tempfile.TemporaryDirectory(prefix="uv-fleet-operation-") as temporary:
            report_dir = Path(temporary)
            environment = self._environment(
                resolved,
                report_dir,
                operation_id=operation_id,
                fleet_run_id=fleet_run_id,
                started_at=started_at.isoformat(),
                action=action,
                target=target,
            )
            try:
                completed = run_command(
                    "bash",
                    str(ENGINE_SCRIPT),
                    action.value,
                    cwd=resolved,
                    env=environment,
                    timeout=self._timeout_seconds,
                    cancel_requested=cancel_requested,
                )
            except CommandCancelledError as exc:
                raise OperationCancelledError(str(exc)) from exc
            report = self._read_report(
                report_dir,
                resolved,
                action,
                completed,
                operation_id=operation_id,
                fleet_run_id=fleet_run_id,
                started_at=started_at,
                target=target,
            )
        return OperationExecution(
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            report=report,
        )

    @staticmethod
    def _environment(
        repository: Path,
        report_dir: Path,
        *,
        operation_id: str,
        fleet_run_id: str | None,
        started_at: str,
        action: OperationAction,
        target: DependencyTarget | None,
    ) -> dict[str, str]:
        environment = os.environ.copy()
        for key, value in DEFAULT_ENGINE_ENV.items():
            environment.setdefault(key, value)
        environment["UV_FLEET_WORKSPACE_ROOT"] = str(repository.parent)
        environment["UV_FLEET_REPORTS"] = "true"
        environment["UV_FLEET_REPORT_HISTORY"] = "false"
        environment["UV_FLEET_REPORT_DIR"] = str(report_dir)
        environment["UV_FLEET_OPERATION_ID"] = operation_id
        environment["UV_FLEET_OPERATION_STARTED_AT"] = started_at
        environment["UV_FLEET_FLEET_RUN_ID"] = fleet_run_id or ""
        environment["UV_FLEET_PACKAGE"] = target.package if target is not None else ""
        if action is OperationAction.PREPARE_REVIEW:
            suffix = (fleet_run_id or operation_id).split("-")[-1][:8]
            label = target.package if target is not None else "dependencies"
            environment["UV_FLEET_REVIEW_BRANCH"] = f"chore/uv-fleet/{label}-{suffix}"
            environment["UV_FLEET_REVIEW_MESSAGE"] = (
                f"chore(deps): update {target.package}"
                if target is not None
                else "chore(deps): update dependencies"
            )
        return environment

    @staticmethod
    def _read_report(
        report_dir: Path,
        repository: Path,
        action: OperationAction,
        completed: CommandResult,
        *,
        operation_id: str,
        fleet_run_id: str | None,
        started_at: datetime,
        target: DependencyTarget | None,
    ) -> OperationReport:
        candidates = sorted((report_dir / "latest" / action.value).glob("*.json"))
        contract_error: str | None = None
        if candidates:
            try:
                payload = json.loads(candidates[-1].read_text(encoding="utf-8"))
                return OperationReport.model_validate(payload)
            except (OSError, json.JSONDecodeError, ValidationError) as exc:
                contract_error = str(exc)
        identity = RepositoryIdentity(name=repository.name, path=repository)
        provenance = OperationProvenance(
            operation_id=operation_id,
            fleet_run_id=fleet_run_id,
            started_at=started_at,
            finished_at=utc_now(),
            repository_id=identity.repository_id,
            before=None,
            after=None,
        )
        if contract_error is not None:
            return OperationReport(
                action=action,
                target=target,
                provenance=provenance,
                repository=identity,
                execution_status=ExecutionStatus.FAILED,
                repository_verdict=Verdict.FAILED,
                scope=FleetScope.INCLUDED,
                reason_code=ReasonCode.ENGINE_CONTRACT_INVALID,
                diagnostic=OperationDiagnostic(
                    code=OperationDiagnosticCode.ENGINE_CONTRACT_INVALID,
                    detail=contract_error,
                ),
            )
        verdict = Verdict.UNKNOWN if completed.returncode == 0 else Verdict.FAILED
        status = ExecutionStatus.COMPLETED if completed.returncode == 0 else ExecutionStatus.FAILED
        return OperationReport(
            action=action,
            target=target,
            provenance=provenance,
            repository=identity,
            execution_status=status,
            repository_verdict=verdict,
            scope=FleetScope.INCLUDED,
            reason_code=ReasonCode.ENGINE_REPORT_MISSING,
            diagnostic=OperationDiagnostic(
                code=OperationDiagnosticCode.ENGINE_REPORT_MISSING,
                detail=completed.stderr or completed.stdout or "Engine did not produce a structured report",
            ),
        )
